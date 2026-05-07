"""
Setup interativo para o Moodle Bot.
Execute uma vez antes de usar o moodle_sync.py
"""

import json
import requests
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "config.json"

def get_token(base_url: str, username: str, password: str) -> str:
    url = f"{base_url}/login/token.php"
    r = requests.get(url, params={
        "username": username,
        "password": password,
        "service": "moodle_mobile_app"
    }, timeout=30)
    data = r.json()
    if "token" not in data:
        raise RuntimeError(data.get("error", "Login falhou"))
    return data["token"]

def main():
    print("=" * 55)
    print("  🎓 Moodle Bot — Configuração Inicial")
    print("=" * 55)

    print("\n📡 MOODLE")
    moodle_url = input("  URL do Moodle da faculdade (ex: https://moodle.minha.edu.br): ").strip().rstrip("/")
    username   = input("  Seu usuário do Moodle: ").strip()
    password   = input("  Sua senha do Moodle: ").strip()

    print("\n  🔐 Obtendo token...")
    try:
        token = get_token(moodle_url, username, password)
        print(f"  ✅ Login OK! Token: {token[:10]}...")
    except Exception as e:
        print(f"  ❌ Erro: {e}")
        print("  Verifique a URL e as credenciais e tente novamente.")
        return

    # WhatsApp (CallMeBot)
    print("\n📱 WHATSAPP (CallMeBot)")
    print("  Passo 1: Adicione o número +34 644 59 78 39 aos seus contatos")
    print("  Passo 2: Envie a mensagem: I allow callmebot to send me messages")
    print("  Passo 3: Você receberá um apikey por WhatsApp")
    print()
    phone  = input("  Seu número com DDI (ex: 5551999990000): ").strip()
    apikey = input("  Seu apikey do CallMeBot: ").strip()
    
    # Download
    print("\n📁 PASTA DE DOWNLOAD")
    dl_dir = input("  Onde salvar os PDFs? (Enter para ./moodle_pdfs): ").strip()
    if not dl_dir:
        dl_dir = str(Path(__file__).parent / "moodle_pdfs")
    Path(dl_dir).mkdir(parents=True, exist_ok=True)

    # Alertas
    print("\n⏰ ALERTAS DE PRAZO")
    days_str = input("  Alertar quantos dias antes do prazo? (Enter para 3): ").strip()
    alert_days = int(days_str) if days_str.isdigit() else 3

    # Salvar config
    cfg = {
        "moodle_url": moodle_url,
        "token": token,
        "whatsapp_phone": phone,
        "callmebot_apikey": apikey,
        "download_dir": dl_dir,
        "alert_days_before": alert_days
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

    print(f"\n✅ Configuração salva em {CONFIG_FILE}")

    # Teste WhatsApp
    test = input("\n📤 Enviar mensagem de teste no WhatsApp? (s/n): ").strip().lower()
    if test == "s":
        import urllib.parse
        msg = urllib.parse.quote("✅ Moodle Bot configurado com sucesso! Você vai receber alertas aqui.")
        url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={msg}&apikey={apikey}"
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            print("  ✅ Mensagem enviada! Verifique seu WhatsApp.")
        else:
            print(f"  ⚠️ Problema ao enviar: {r.text[:100]}")

    print("\n🎉 Tudo pronto! Agora execute:")
    print("   python moodle_sync.py")
    print("\nPara automatizar diariamente, siga as instruções no README.md\n")

if __name__ == "__main__":
    main()