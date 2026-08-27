"""Obtém o refresh token do Google — rode uma única vez, na sua máquina.

    python -m whatsapp.autorizar_google --client-secrets client_secret.json

Abre o navegador, você aprova o acesso na sua própria conta Google, e o script
imprime o `GOOGLE_REFRESH_TOKEN` para colar no `.env`. Nenhuma senha passa por
aqui: o consentimento acontece inteiramente no site do Google.

Pré-requisito no Google Cloud Console (console.cloud.google.com):
  1. Crie um projeto e ative a *Gmail API* e a *Google Drive API*
  2. Tela de consentimento OAuth: tipo "Externo"
  3. PUBLIQUE o app (status "Em produção"). Em modo "Teste" o Google invalida
     o refresh token a cada 7 dias e o serviço para até você reautorizar.
  4. Credenciais > Criar credenciais > ID do cliente OAuth > *App para computador*
  5. Baixe o JSON (client_secret_....json)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from http_session import make_client

from .google_oauth import AUTH_URL, ESCOPOS, TOKEN_URL

PAGINA_OK = """<!doctype html><meta charset="utf-8">
<title>Autorizado</title>
<body style="font-family:system-ui;text-align:center;padding:4rem">
<h1>Pronto</h1><p>Pode fechar esta aba e voltar ao terminal.</p></body>"""

PAGINA_ERRO = """<!doctype html><meta charset="utf-8">
<title>Falhou</title>
<body style="font-family:system-ui;text-align:center;padding:4rem">
<h1>Autorizacao negada</h1><p>Volte ao terminal e tente de novo.</p></body>"""


class _Callback(BaseHTTPRequestHandler):
    codigo: str | None = None
    erro: str | None = None
    estado_esperado: str = ""

    def do_GET(self) -> None:  # noqa: N802 - assinatura da stdlib
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        if (params.get("state") or [""])[0] != _Callback.estado_esperado:
            _Callback.erro = "state divergente (possivel CSRF)"
        else:
            _Callback.codigo = (params.get("code") or [None])[0]
            _Callback.erro = (params.get("error") or [None])[0]
        corpo = (PAGINA_OK if _Callback.codigo else PAGINA_ERRO).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args: object) -> None:
        pass  # silencia o log padrão do HTTPServer


def _carregar_credenciais(caminho: Path | None) -> tuple[str, str]:
    if caminho:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        bloco = dados.get("installed") or dados.get("web") or dados
        return bloco["client_id"], bloco["client_secret"]

    from .config import get_settings

    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        sys.exit(
            "Faltam credenciais. Use --client-secrets caminho.json ou defina\n"
            "GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET no .env."
        )
    return s.google_client_id, s.google_client_secret


def main() -> None:
    parser = argparse.ArgumentParser(description="Autoriza o acesso ao Gmail.")
    parser.add_argument(
        "--client-secrets",
        type=Path,
        help="JSON baixado do Google Cloud Console (tipo 'App para computador').",
    )
    parser.add_argument("--porta", type=int, default=8765, help="porta do callback local")
    args = parser.parse_args()

    client_id, client_secret = _carregar_credenciais(args.client_secrets)
    redirect_uri = f"http://localhost:{args.porta}"

    # PKCE: protege a troca do código mesmo com client_secret embutido.
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).decode().rstrip("=")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    estado = secrets.token_urlsafe(16)

    url = AUTH_URL + "?" + urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": ESCOPOS,
            "access_type": "offline",
            "prompt": "consent",
            "state": estado,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )

    _Callback.estado_esperado = estado
    servidor = HTTPServer(("127.0.0.1", args.porta), _Callback)
    threading.Thread(target=servidor.handle_request, daemon=True).start()

    print("Abrindo o navegador para autorizar o acesso ao Gmail...")
    print(f"Se nao abrir sozinho, acesse:\n{url}\n")
    webbrowser.open(url)

    for _ in range(600):  # ~5 min de espera pelo consentimento
        if _Callback.codigo or _Callback.erro:
            break
        time.sleep(0.5)
    servidor.server_close()

    if _Callback.erro or not _Callback.codigo:
        sys.exit(f"Autorizacao nao concluida: {_Callback.erro or 'sem codigo'}")

    with make_client(timeout=30.0) as client:
        r = client.post(
            TOKEN_URL,
            data={
                "code": _Callback.codigo,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            },
        )
    if r.status_code >= 400:
        sys.exit(f"Google recusou a troca do codigo ({r.status_code}): {r.text[:400]}")

    tokens = r.json()
    refresh = tokens.get("refresh_token")
    if not refresh:
        sys.exit(
            "O Google nao devolveu refresh_token. Remova o acesso do app em\n"
            "https://myaccount.google.com/permissions e rode de novo."
        )

    print("\n" + "=" * 60)
    print("Cole estas linhas no seu .env:\n")
    print(f"GOOGLE_CLIENT_ID={client_id}")
    print(f"GOOGLE_CLIENT_SECRET={client_secret}")
    print(f"GOOGLE_REFRESH_TOKEN={refresh}")
    print("=" * 60)


if __name__ == "__main__":
    main()
