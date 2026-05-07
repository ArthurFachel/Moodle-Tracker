"""
Moodle Sync - Download PDFs e alertas de tarefas via WhatsApp
Filtro de semestre: apenas cadeiras do semestre configurado
Configuração: edite o arquivo config.json antes de rodar
"""

import requests
import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

# ─── Configuração ─────────────────────────────────────────────────────────────

CONFIG_FILE = Path(__file__).parent / "config.json"
STATE_FILE  = Path(__file__).parent / "state.json"
LOG_FILE    = Path(__file__).parent / "sync.log"

# ─── Logging ──────────────────────────────────────────────────────────────────

def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ─── Estado persistente ───────────────────────────────────────────────────────

def load_state() -> dict:
    if STATE_FILE.exists():
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"downloaded_files": [], "alerted_assignments": []}

def save_state(state: dict):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

# ─── Config ───────────────────────────────────────────────────────────────────

def load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"Arquivo de configuração não encontrado: {CONFIG_FILE}\n"
            "Execute primeiro: python setup.py"
        )
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)

# ─── Moodle API ───────────────────────────────────────────────────────────────

def moodle_api(base_url: str, token: str, function: str, **params) -> dict:
    url = f"{base_url}/webservice/rest/server.php"
    payload = {
        "wstoken": token,
        "moodlewsrestformat": "json",
        "wsfunction": function,
        **params
    }
    r = requests.get(url, params=payload, timeout=30)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "exception" in data:
        raise RuntimeError(f"Erro Moodle API [{function}]: {data.get('message', data)}")
    return data

def get_token(base_url: str, username: str, password: str) -> str:
    url = f"{base_url}/login/token.php"
    r = requests.get(url, params={
        "username": username,
        "password": password,
        "service": "moodle_mobile_app"
    }, timeout=30)
    r.raise_for_status()
    data = r.json()
    if "token" not in data:
        raise RuntimeError(f"Login falhou: {data.get('error', 'Credenciais inválidas')}")
    return data["token"]

# ─── WhatsApp (CallMeBot) ─────────────────────────────────────────────────────

def send_whatsapp(phone: str, apikey: str, message: str):
    """Envia mensagem via CallMeBot (gratuito)."""
    encoded = urllib.parse.quote(message)
    url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded}&apikey={apikey}"
    try:
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            log(f"✅ WhatsApp enviado: {message[:60]}...")
        else:
            log(f"⚠️ WhatsApp erro {r.status_code}: {r.text[:100]}")
    except Exception as e:
        log(f"❌ Falha ao enviar WhatsApp: {e}")

# ─── Filtro de Semestre ───────────────────────────────────────────────────────

def is_current_semester(course: dict, semester: str) -> bool:
    """
    Filtra cadeiras pelo semestre (ex: '2026/1').
    Estratégia 1: busca o ano+semestre no nome/shortname da cadeira.
    Estratégia 2: fallback por startdate do curso (timestamp Unix).
    """
    year, half = semester.split("/")

    # Estratégia 1 — nome ou shortname contém o semestre
    for field in ("fullname", "shortname", "idnumber"):
        val = str(course.get(field, "")).lower()
        if year in val and (
            f"/{half}" in val or
            f"-{half}"  in val or
            f"_{half}"  in val or
            f".{half}"  in val or
            val.endswith(year + half)
        ):
            return True
        
# ─── Download de PDFs ─────────────────────────────────────────────────────────

def sync_pdfs(cfg: dict, state: dict) -> list[str]:
    base_url = cfg["moodle_url"].rstrip("/")
    token    = cfg["token"]
    dl_dir   = Path(cfg["download_dir"])
    semester = cfg.get("semester", "2026/1")
    print(semester)
    new_files = []

    user_info = moodle_api(base_url, token, "core_webservice_get_site_info")
    user_id   = user_info["userid"]
    courses   = moodle_api(base_url, token, "core_enrol_get_users_courses", userid=user_id)

    if semester == "2026/1":
        all_count = len(courses)
        courses = [c for c in courses if is_current_semester(c, semester)]
        log(f"📚 {len(courses)}/{all_count} cadeira(s) do semestre {semester}")

    for course in courses:
        course_name = course.get("shortname") or course.get("fullname", f"curso_{course['id']}")
        safe_name = "".join(c for c in course_name if c.isalnum() or c in " _-").strip()
        folder = dl_dir / course_name
        folder.mkdir(parents=True, exist_ok=True)

        try:
            sections = moodle_api(base_url, token, "core_course_get_contents", courseid=course["id"])
        except Exception as e:
            log(f"⚠️ Erro ao buscar conteúdo de '{course_name}': {e}")
            continue

        for section in sections:
            for module in section.get("modules", []):
                for content in module.get("contents", []):
                    filename = content.get("filename", "")
                    if not filename.lower().endswith(".pdf"):
                        continue

                    file_url  = content["fileurl"]
                    file_path = folder / filename
                    file_key  = f"{course['id']}::{filename}"

                    if file_key in state["downloaded_files"]:
                        continue

                    try:
                        download_url = f"{file_url}&token={token}"
                        resp = requests.get(download_url, timeout=60)
                        resp.raise_for_status()
                        with open(file_path, "wb") as f:
                            f.write(resp.content)
                        state["downloaded_files"].append(file_key)
                        new_files.append(f"📄 {course_name} › {filename}")
                        log(f"⬇️  Baixado: {course_name}/{filename}")
                    except Exception as e:
                        log(f"❌ Erro ao baixar {filename}: {e}")

    return new_files

# ─── Alertas de Tarefas ───────────────────────────────────────────────────────

def check_assignments(cfg: dict, state: dict) -> list[str]:
    base_url   = cfg["moodle_url"].rstrip("/")
    token      = cfg["token"]
    alert_days = cfg.get("alert_days_before", 3)
    semester   = cfg.get("semester", "")
    alerts     = []
    now        = datetime.now(timezone.utc)

    user_info = moodle_api(base_url, token, "core_webservice_get_site_info")
    user_id   = user_info["userid"]
    courses   = moodle_api(base_url, token, "core_enrol_get_users_courses", userid=user_id)

    if semester:
        courses = [c for c in courses if is_current_semester(c, semester)]

    for course in courses:
        course_name = course.get("shortname") or course.get("fullname", "?")
        try:
            result = moodle_api(
                base_url, token,
                "mod_assign_get_assignments",
                courseids=[course["id"]]
            )
        except Exception as e:
            log(f"⚠️ Erro tarefas de '{course_name}': {e}")
            continue

        for c in result.get("courses", []):
            for assign in c.get("assignments", []):
                due = assign.get("duedate", 0)
                if due == 0:
                    continue

                due_dt     = datetime.fromtimestamp(due, tz=timezone.utc)
                diff       = (due_dt - now).total_seconds()
                diff_days  = diff / 86400
                assign_key = str(assign["id"])

                if assign_key in state["alerted_assignments"]:
                    continue

                if 0 < diff_days <= alert_days:
                    name     = assign.get("name", "Tarefa")
                    due_str  = due_dt.strftime("%d/%m %H:%M")
                    dias_str = f"{diff_days:.1f} dias" if diff_days >= 1 else f"{diff/3600:.1f} horas"
                    msg = f"⏰ PRAZO PRÓXIMO\n{course_name}\n{name}\nVence em: {due_str} ({dias_str})"
                    alerts.append(msg)
                    state["alerted_assignments"].append(assign_key)
                    log(f"⏰ Alerta: {course_name} - {name} ({dias_str})")

    return alerts

# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    log("=" * 50)
    log("🚀 Iniciando Moodle Sync")

    cfg   = load_config()
    state = load_state()

    phone  = cfg["whatsapp_phone"]
    apikey = cfg["callmebot_apikey"]

    # 1. Sincronizar PDFs
    log("📥 Verificando novos PDFs...")
    new_files = sync_pdfs(cfg, state)

    if new_files:
        msg = "📚 *Novos PDFs no Moodle!*\n\n" + "\n".join(new_files)
        send_whatsapp(phone, apikey, msg)
    else:
        log("✅ Nenhum PDF novo encontrado")

    # 2. Verificar tarefas/demandas
    log("📋 Verificando tarefas com prazo próximo...")
    assignment_alerts = check_assignments(cfg, state)

    for alert in assignment_alerts:
        send_whatsapp(phone, apikey, alert)

    if not assignment_alerts:
        log("✅ Nenhuma tarefa com prazo próximo")

    # 3. Salvar estado
    save_state(state)
    log("💾 Estado salvo")
    log("✅ Sync concluído")

if __name__ == "__main__":
    main()