# Moodle Tracker

Scripts em Python que conversam com a API web do Moodle para duas coisas:

1. Baixar os PDFs novos das disciplinas em que você está matriculado.
2. Avisar pelo WhatsApp quando uma tarefa está perto do prazo.

As mensagens de WhatsApp são enviadas pelo [CallMeBot](https://www.callmebot.com/), que é gratuito e não precisa de conta de desenvolvedor.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `setup.py` | Configuração interativa. Pede URL, usuário e senha do Moodle, gera o token e salva tudo em `config.json`. |
| `moodle_sync.py` | Script principal. Baixa PDFs novos, verifica prazos e manda as mensagens. |
| `debug.py` | Diagnóstico. Mostra o que a API retorna: usuário, disciplinas, PDFs encontrados, estado salvo e um teste de download. |

Arquivos gerados na pasta do projeto durante o uso:

- `config.json`: configuração e token do Moodle.
- `state.json`: lista de PDFs já baixados e de tarefas já avisadas, para não repetir.
- `sync.log`: log de cada execução.
- `moodle_pdfs/`: pasta padrão dos PDFs, com uma subpasta por disciplina.

## Requisitos

- Python 3.9 ou mais novo
- Biblioteca `requests`

```sh
pip install requests
```

O Moodle da sua instituição precisa ter o serviço do app móvel (`moodle_mobile_app`) habilitado. É ele que o `setup.py` usa para gerar o token.

## Configuração

Antes de rodar o setup, libere o CallMeBot no seu WhatsApp:

1. Adicione o número +34 644 59 78 39 aos contatos.
2. Mande para ele a mensagem `I allow callmebot to send me messages`.
3. Você recebe uma apikey de volta pelo WhatsApp.

Depois rode:

```sh
python setup.py
```

O script pergunta:

- URL do Moodle (ex.: `https://moodle.suainstituicao.edu.br`)
- usuário e senha do Moodle (a senha só é usada para pedir o token e não é salva)
- telefone com DDI (ex.: `5551999990000`)
- apikey do CallMeBot
- pasta de download (padrão `./moodle_pdfs`)
- quantos dias antes do prazo avisar (padrão 3)

No final ele oferece mandar uma mensagem de teste no WhatsApp.

O `config.json` fica assim:

```json
{
  "moodle_url": "https://moodle.suainstituicao.edu.br",
  "token": "SEU_TOKEN_DO_MOODLE",
  "whatsapp_phone": "5551999990000",
  "callmebot_apikey": "SUA_APIKEY",
  "download_dir": "/caminho/para/moodle_pdfs",
  "alert_days_before": 3,
  "semester": "2026/1"
}
```

O campo `semester` não é criado pelo setup. Se quiser filtrar por semestre, adicione à mão. Veja a seção de limitações.

`config.json` tem o token do Moodle e a apikey do CallMeBot. Não faça commit dele. Vale criar um `.gitignore` com `config.json`, `state.json`, `sync.log` e `moodle_pdfs/`.

## Uso

```sh
python moodle_sync.py
```

Em cada execução o script:

1. Busca suas disciplinas com `core_enrol_get_users_courses`.
2. Percorre o conteúdo de cada uma com `core_course_get_contents` e baixa os arquivos `.pdf` que ainda não estão em `state.json`.
3. Se baixou algo, manda uma mensagem com a lista de PDFs novos.
4. Consulta as tarefas com `mod_assign_get_assignments`. Para cada tarefa que vence dentro de `alert_days_before` dias e ainda não foi avisada, manda uma mensagem.
5. Salva o estado em `state.json`.

Se algo não funcionar, rode o diagnóstico e leia a saída:

```sh
python debug.py
```

Para baixar tudo de novo, apague o `state.json`.

### Rodar todo dia

O script roda uma vez e termina, então dá para agendar. Exemplo com cron, todo dia às 8h:

```cron
0 8 * * * cd /caminho/para/Moodle-Tracker && /usr/bin/python3 moodle_sync.py
```

No Windows, use o Agendador de Tarefas apontando para o mesmo comando.

## Limitações

- Só baixa PDFs que aparecem como arquivo no conteúdo da disciplina. Links externos, páginas e outros formatos são ignorados.
- Os alertas cobrem apenas tarefas do tipo Tarefa (`mod_assign`) com data de entrega. Questionários e fóruns não entram.
- Cada tarefa é avisada uma vez só. Se o prazo mudar depois do aviso, não há novo alerta.
- O filtro de semestre procura o texto do semestre (ex.: `2026` e `/1`, `-1`, `_1`, `.1`) no nome, shortname ou idnumber da disciplina. Disciplinas com outro padrão de nome são descartadas. Não há fallback por data de início, apesar do comentário no código.
- Em `moodle_sync.py`, o download de PDFs só aplica o filtro quando `semester` é `2026/1` (que também é o padrão quando o campo falta). Os alertas aplicam o filtro só quando `semester` está preenchido. Na prática, sem `semester` no config, os PDFs são filtrados por 2026/1 e os alertas não.
- O token gerado pelo Moodle pode expirar ou ser revogado. Se o `debug.py` disser que o token é inválido, rode o `setup.py` de novo.
- O CallMeBot é um serviço de terceiros e tem limite de mensagens. Se ele cair, o sync continua, mas o aviso não chega.
