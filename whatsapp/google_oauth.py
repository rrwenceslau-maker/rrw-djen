"""OAuth2 do Google via httpx puro (sem google-api-python-client).

Motivo: o repositório já centraliza TLS em `http_session.make_client`
(truststore), o que evita erros de certificado em Windows com antivírus/proxy.
As bibliotecas oficiais usam httplib2 e ignoram esse contexto.

Fluxo: guardamos apenas o *refresh token* (obtido uma única vez com
`python -m whatsapp.autorizar_google`) e trocamos por access tokens de 1h.
"""

from __future__ import annotations

import threading
import time

from http_session import make_client

from .config import Settings

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"

# `drive.file` da acesso apenas aos arquivos que o proprio app cria — e cobre
# tambem a Sheets API para essas planilhas. Como criamos a pasta raiz e a
# planilha do CRM, nao precisamos do escopo amplo de Drive nem do de
# Spreadsheets, e `drive.file` nao e um escopo restrito pelo Google.
ESCOPO_GMAIL = "https://www.googleapis.com/auth/gmail.modify"
ESCOPO_DRIVE = "https://www.googleapis.com/auth/drive.file"
ESCOPOS = f"{ESCOPO_GMAIL} {ESCOPO_DRIVE}"

_lock = threading.Lock()


class GoogleAuthError(RuntimeError):
    pass


class TokenProvider:
    """Cache de access token com renovação automática."""

    def __init__(self, settings: Settings) -> None:
        self._client_id = settings.google_client_id
        self._client_secret = settings.google_client_secret
        self._refresh_token = settings.google_refresh_token
        self._access_token: str | None = None
        self._expira_em: float = 0.0

    def access_token(self) -> str:
        with _lock:
            # 60s de folga para não usar um token que expira no meio da chamada.
            if self._access_token and time.time() < self._expira_em - 60:
                return self._access_token
            self._renovar()
            assert self._access_token is not None
            return self._access_token

    def _renovar(self) -> None:
        if not (self._client_id and self._client_secret and self._refresh_token):
            raise GoogleAuthError(
                "Credenciais do Google ausentes. Defina GOOGLE_CLIENT_ID, "
                "GOOGLE_CLIENT_SECRET e GOOGLE_REFRESH_TOKEN "
                "(rode: python -m whatsapp.autorizar_google)."
            )
        dados = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "refresh_token": self._refresh_token,
            "grant_type": "refresh_token",
        }
        with make_client(timeout=30.0) as client:
            r = client.post(TOKEN_URL, data=dados)
        if r.status_code >= 400:
            raise GoogleAuthError(
                f"Google recusou o refresh token ({r.status_code}): {r.text[:300]}"
            )
        payload = r.json()
        self._access_token = payload["access_token"]
        self._expira_em = time.time() + float(payload.get("expires_in", 3600))

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token()}"}
