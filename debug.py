"""
Debug do Moodle Bot - Mostra exatamente o que a API retorna.
Rode: python debug.py
"""

import json
import requests
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "config.json"
STATE_FILE  = Path(__file__).parent / "state.json"

def moodle_api(base_url, token, function, **params):
    url = f"{base_url}/webservice/rest/server.php"
    payload = {"wstoken": token, "moodlewsrestformat": "json", "wsfunction": function, **params}
    r = requests.get(url, params=payload, timeout=30)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "exception" in data:
        raise RuntimeError(f"API erro [{function}]: {data.get('message', data)}")
    return data

def sep(title=""):
    print("\n" + "─" * 55)
    if title:
        print(f"  {title}")
        print("─" * 55)

# ── Carregar config ────────────────────────────────────────
if not CONFIG_FILE.exists():
    print("❌ config.json não encontrado. Rode setup.py primeiro.")
    exit(1)

with open(CONFIG_FILE, encoding="utf-8") as f:
    cfg = json.load(f)

base_url = cfg["moodle_url"].rstrip("/")
token    = cfg["token"]

sep("1. VERIFICANDO TOKEN E USUÁRIO")
try:
    info = moodle_api(base_url, token, "core_webservice_get_site_info")
    print(f"  ✅ Token válido!")
    print(f"  👤 Usuário : {info.get('fullname', '?')} (id={info.get('userid')})")
    print(f"  🌐 Site    : {info.get('sitename', '?')}")
    user_id = info["userid"]
except Exception as e:
    print(f"  ❌ Erro: {e}")
    print("  → Token inválido ou expirado. Rode setup.py novamente.")
    exit(1)

sep("2. CADEIRAS MATRICULADAS")
try:
    courses = moodle_api(base_url, token, "core_enrol_get_users_courses", userid=user_id)
    if not courses:
        print("  ⚠️ Nenhuma cadeira encontrada!")
        print("  → Verifique se está matriculado e se já acessou as cadeiras pelo app/site.")
    else:
        print(f"  ✅ {len(courses)} cadeira(s) encontrada(s):")
        for c in courses:
            print(f"     [{c['id']}] {c.get('shortname','?')} — {c.get('fullname','?')}")
except Exception as e:
    print(f"  ❌ Erro: {e}")
    courses = []

sep("3. CONTEÚDO DAS CADEIRAS (buscando arquivos)")
total_modules = 0
total_contents = 0
found_pdfs = []
other_types = {}

for course in courses:
    cname = course.get("shortname") or course.get("fullname", "?")
    print(f"\n  📚 {cname} (id={course['id']})")

    try:
        sections = moodle_api(base_url, token, "core_course_get_contents", courseid=course["id"])
    except Exception as e:
        print(f"     ❌ Erro ao buscar conteúdo: {e}")
        continue

    course_pdfs = 0
    for section in sections:
        for module in section.get("modules", []):
            total_modules += 1
            mod_type = module.get("modname", "?")
            contents = module.get("contents", [])

            for content in contents:
                total_contents += 1
                fname = content.get("filename", "")
                ftype = content.get("type", "?")
                mimetype = content.get("mimetype", "")

                if fname.lower().endswith(".pdf") or "pdf" in mimetype:
                    found_pdfs.append({
                        "course": cname,
                        "module": module.get("name", "?"),
                        "file": fname,
                        "url": content.get("fileurl", "")
                    })
                    course_pdfs += 1
                else:
                    key = f"{mod_type}/{ftype}"
                    other_types[key] = other_types.get(key, 0) + 1

            # Módulos sem contents mas com URL (ex: URL externa, página)
            if not contents and mod_type not in ("label", "forum"):
                other_types[f"{mod_type}/sem-contents"] = other_types.get(f"{mod_type}/sem-contents", 0) + 1

    status = f"✅ {course_pdfs} PDF(s)" if course_pdfs else "⚠️  nenhum PDF direto"
    print(f"     → {status}")

sep("4. RESUMO")
print(f"  Módulos analisados : {total_modules}")
print(f"  Conteúdos totais   : {total_contents}")
print(f"  PDFs encontrados   : {len(found_pdfs)}")

if found_pdfs:
    print("\n  📄 PDFs disponíveis:")
    for p in found_pdfs:
        print(f"     {p['course']} › {p['module']} › {p['file']}")
else:
    print("\n  ⚠️  Nenhum PDF encontrado via API!")
    print("\n  Tipos de conteúdo que existem nas cadeiras:")
    for k, v in sorted(other_types.items(), key=lambda x: -x[1]):
        print(f"     {k}: {v} item(s)")

sep("5. VERIFICANDO STATE.JSON")
if STATE_FILE.exists():
    with open(STATE_FILE, encoding="utf-8") as f:
        state = json.load(f)
    downloaded = state.get("downloaded_files", [])
    print(f"  Arquivos já marcados como baixados: {len(downloaded)}")
    if downloaded:
        print("  → Se o PDF estava aqui, o script pulou ele por já ter sido 'baixado'.")
        print("  → Para forçar redownload, delete o state.json e rode novamente.")
        for d in downloaded[:10]:
            print(f"     {d}")
        if len(downloaded) > 10:
            print(f"     ... e mais {len(downloaded)-10}")
else:
    print("  ℹ️  state.json não existe ainda (primeira execução)")

sep("6. TESTANDO DOWNLOAD DE UM PDF")
if found_pdfs:
    p = found_pdfs[0]
    url = f"{p['url']}&token={token}" if "?" in p['url'] else f"{p['url']}?token={token}"
    print(f"  Tentando baixar: {p['file']}")
    try:
        r = requests.get(url, timeout=30, stream=True)
        ct = r.headers.get("Content-Type", "")
        print(f"  Status HTTP : {r.status_code}")
        print(f"  Content-Type: {ct}")
        if r.status_code == 200 and "pdf" in ct:
            print("  ✅ Download funcionaria corretamente!")
        elif r.status_code == 200:
            print(f"  ⚠️  Retornou 200 mas Content-Type é '{ct}' (pode ser página de login)")
            print(f"  Primeiros bytes: {r.content[:200]}")
        else:
            print(f"  ❌ Falhou com status {r.status_code}")
    except Exception as e:
        print(f"  ❌ Erro: {e}")
else:
    print("  ⏭️  Pulado (nenhum PDF encontrado para testar)")

sep()
print("  Debug concluído. Cole o resultado aqui para análise.")
sep()