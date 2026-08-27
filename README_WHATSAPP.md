# WhatsApp (Evolution API) ↔ Gmail

Serviço FastAPI que recebe as mensagens da sua instância da Evolution API e
opera o Gmail a partir delas: ler, buscar, responder, encaminhar, enviar com
anexo e arquivar — tudo pelo WhatsApp. No sentido inverso, avisa no WhatsApp
quando chega e-mail novo.

Roda **separado** do app Streamlit (DJEN/DataJud), compartilhando apenas o
[`http_session.py`](http_session.py) — a sessão HTTP que usa a cadeia de
certificados do sistema (evita erro de TLS no Windows com antivírus/proxy).

```
WhatsApp ──▶ Evolution API ──webhook──▶ FastAPI ──▶ Gmail API
   ▲                                       │
   └──────────── notificações ─────────────┘
```

## Comandos no WhatsApp

| Comando | O que faz |
|---|---|
| `/ajuda` | lista os comandos |
| `/status` | estado da instância e conta Gmail conectada |
| `/emails [n]` | últimos não lidos (padrão 5) |
| `/buscar <consulta>` | busca com a sintaxe nativa do Gmail |
| `/ler <n>` | abre o e-mail *n* da última listagem |
| `/anexos <n>` | manda os anexos do e-mail *n* como documento no WhatsApp |
| `/responder <n> <texto>` | responde na mesma thread |
| `/enviar destino@x.com \| Assunto \| Corpo` | novo e-mail |
| `/encaminhar <n> destino@x.com \| comentário` | encaminha com os anexos |
| `/lida <n>` | marca como lida |
| `/arquivar <n>` | tira da caixa de entrada |

O `<n>` é a posição na última listagem **daquela conversa** — rode `/emails` ou
`/buscar` antes.

**Anexos**: mande um documento no WhatsApp com a legenda `/enviar ...` ou
`/responder <n> ...` e o arquivo vai como anexo do e-mail.

## Instalação

### 1. Credenciais do Google

No [Google Cloud Console](https://console.cloud.google.com):

1. Crie um projeto e ative a **Gmail API**
2. Tela de consentimento OAuth → tipo **Externo**
3. **Publique o app** (botão *Publicar aplicativo*, status *Em produção*).
   Isso é importante: enquanto o app fica em *Teste*, o Google **invalida o
   refresh token a cada 7 dias** e o serviço para até você reautorizar.
   Publicado, o token vale até você revogar em
   [myaccount.google.com/permissions](https://myaccount.google.com/permissions).
   Como o app não passou pela verificação do Google, na primeira autorização
   aparece a tela *"O Google não verificou este app"* — em **Avançado → Acessar
   (não seguro)** você segue. É esperado para um app de uso próprio; só a sua
   conta terá acesso.
4. **Credenciais → Criar credenciais → ID do cliente OAuth → App para computador**
5. Baixe o JSON

Depois, na sua máquina:

```bash
python -m whatsapp.autorizar_gmail --client-secrets client_secret.json
```

O navegador abre, você aprova o acesso na sua própria conta, e o script imprime
o `GOOGLE_REFRESH_TOKEN` para colar no `.env`. Nenhuma senha passa pelo
serviço — o consentimento acontece inteiramente no site do Google.

O escopo pedido é `gmail.modify`: permite ler, enviar, responder e arquivar,
mas **não** permite apagar mensagens em definitivo.

### 2. Configuração

```bash
cp .env.example .env
```

Preencha, no mínimo:

| Variável | Observação |
|---|---|
| `EVOLUTION_URL`, `EVOLUTION_API_KEY`, `EVOLUTION_INSTANCE` | sua instância |
| `WEBHOOK_TOKEN` | segredo do webhook — `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `WHATSAPP_ALLOWED_NUMBERS` | **obrigatório**, veja Segurança abaixo |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN` | do passo 1 |

### 3. Subir

Windows:

```bash
run_whatsapp.bat
```

Ou manualmente:

```bash
pip install -r requirements-whatsapp.txt
uvicorn whatsapp.webhook:app --host 0.0.0.0 --port 8000
```

Confira em `http://localhost:8000/health`. A documentação interativa fica em
`/docs`.

### 4. Apontar a Evolution para o serviço

O webhook precisa de uma URL pública. Em desenvolvimento, exponha a porta com
um túnel (`cloudflared tunnel --url http://localhost:8000`, `ngrok http 8000`).

```bash
curl -X POST http://localhost:8000/admin/registrar-webhook -H "x-webhook-token: SEU_WEBHOOK_TOKEN" -H "Content-Type: application/json" -d '{"url":"https://SEU-DOMINIO/webhook/evolution?token=SEU_WEBHOOK_TOKEN"}'
```

Ou direto na Evolution:

```bash
curl -X POST "$EVOLUTION_URL/webhook/set/$EVOLUTION_INSTANCE" -H "apikey: $EVOLUTION_API_KEY" -H "Content-Type: application/json" -d '{"webhook":{"enabled":true,"url":"https://SEU-DOMINIO/webhook/evolution?token=SEU_WEBHOOK_TOKEN","events":["MESSAGES_UPSERT"]}}'
```

Mande `/ajuda` de um número autorizado para confirmar.

## Aviso de e-mail novo

Defina `GMAIL_POLL_SECONDS=300` (5 min) para o serviço checar a caixa e avisar
no WhatsApp. A consulta é configurável em `GMAIL_POLL_QUERY`; o destino é
`WHATSAPP_NOTIFY_NUMBER` (ou o primeiro da whitelist).

A **primeira** rodada apenas registra o que já existia, sem notificar — evita
uma enxurrada de mensagens ao subir o serviço.

No plano free do Render, o polling só roda enquanto o serviço está acordado —
ou seja, dentro da janela do keep-alive. E-mails que chegam de madrugada são
avisados na primeira rodada da manhã, não na hora.

Para testar na hora:

```bash
curl -X POST http://localhost:8000/admin/verificar-gmail -H "x-webhook-token: SEU_WEBHOOK_TOKEN"
```

## Segurança

Quem consegue mandar mensagem para o número da instância consegue,
potencialmente, mexer na caixa de e-mail. Por isso:

- **`WHATSAPP_ALLOWED_NUMBERS` é obrigatório.** Vazio, o serviço ignora *todas*
  as mensagens (fail-closed). Números fora da lista recebem silêncio — nenhuma
  resposta que confirme a existência do serviço.
- **`WEBHOOK_TOKEN`** é conferido com comparação em tempo constante, via header
  `x-webhook-token` ou `?token=`. Sem ele, qualquer um que descubra a URL pode
  forjar eventos.
- Mensagens de **grupo** e as enviadas pelo próprio número são ignoradas.
- Só o `.env` guarda segredos; ele está no `.gitignore`, assim como o
  `client_secret*.json` e o arquivo de estado.
- Sigilo profissional: o conteúdo dos e-mails trafega pelo servidor da Evolution
  API. Se ela for de terceiros, considere hospedar a sua.

## Deploy

O [`render.yaml`](render.yaml) já traz o serviço `rrw-whatsapp-gmail` usando
[`Dockerfile.whatsapp`](Dockerfile.whatsapp). Os segredos estão marcados com
`sync: false` — preencha no painel do Render, nunca no arquivo.

### Rodando no plano gratuito

Dois limites do free e o que fazer com cada um:

**Hibernação após 15 min sem tráfego.** Acordar leva ~30-60s, e nesse intervalo
uma mensagem do WhatsApp pode se perder. A solução é um ping externo em
`/health` — o endpoint não exige token justamente para isso.

Não o deixe ligado 24 horas: a conta tem **750 horas/mês** somadas entre todos
os serviços free. Acordado o tempo todo, só este serviço consumiria ~730h e não
sobraria nada para o app DJEN. Uma janela comercial (seg-sex, 7h-20h) usa ~286h
e deixa folga para os dois.

*Opção A — [cron-job.org](https://cron-job.org)* (gratuito, 2 minutos, é o que
recomendo): crie um job apontando para
`https://SEU-SERVICO.onrender.com/health`, a cada 10 minutos, e em *Advanced*
restrinja os dias para segunda a sexta e as horas para 7-20. Pronto.

*Opção B — GitHub Actions*: o repositório traz
[`.github/workflows/keepalive.yml`](.github/workflows/keepalive.yml) com o mesmo
efeito, versionado junto do código. Para ligar, crie o secret `KEEPALIVE_URL`
com a URL do `/health` em *Settings → Secrets and variables → Actions*. Sem o
secret, o workflow sai sem fazer nada. Duas ressalvas: o GitHub suspende crons
em repositórios sem commits por 60 dias, e o agendamento costuma atrasar alguns
minutos em horários de pico.

Fora da janela o serviço hiberna: a primeira mensagem demora, e se a Evolution
desistir antes, basta mandar de novo. Se um dia isso incomodar, o plano Starter
(US$7/mês) elimina a hibernação e o limite de horas.

**Sem disco persistente.** O estado (última listagem e ids já notificados) fica
em `/tmp` e se perde a cada deploy — na prática, rodar `/emails` de novo depois.

## Testes

```bash
python -m pytest tests/test_whatsapp.py -q
```

31 testes, todos offline (a Evolution e o Gmail são substituídos por dublês) —
cobrem parsing do webhook, whitelist, montagem MIME e cada comando.

## Estrutura

| Arquivo | Responsabilidade |
|---|---|
| [`whatsapp/config.py`](whatsapp/config.py) | variáveis de ambiente e whitelist |
| [`whatsapp/evolution.py`](whatsapp/evolution.py) | cliente da Evolution (v2 com fallback v1) |
| [`whatsapp/google_oauth.py`](whatsapp/google_oauth.py) | refresh token → access token |
| [`whatsapp/gmail.py`](whatsapp/gmail.py) | Gmail API v1 e parsing MIME |
| [`whatsapp/handlers.py`](whatsapp/handlers.py) | comandos do WhatsApp → ações no Gmail |
| [`whatsapp/notifier.py`](whatsapp/notifier.py) | polling do Gmail → aviso no WhatsApp |
| [`whatsapp/webhook.py`](whatsapp/webhook.py) | app FastAPI |
| [`whatsapp/autorizar_gmail.py`](whatsapp/autorizar_gmail.py) | OAuth, rodado uma vez |
