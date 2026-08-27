"""Cliente da Google Drive API v3 (REST direto, via httpx/truststore).

Usa o escopo `drive.file`, que só enxerga o que o próprio app criou — a pasta
raiz do CRM, as pastas de atendimento e os arquivos enviados. Nada mais do seu
Drive fica acessível.
"""

from __future__ import annotations

import json
import mimetypes
import re
import secrets
from typing import Any

import httpx

from http_session import make_client

from .google_oauth import TokenProvider

API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
MIME_PASTA = "application/vnd.google-apps.folder"
MIME_PLANILHA = "application/vnd.google-apps.spreadsheet"


class DriveError(RuntimeError):
    pass


def nome_seguro(texto: str, limite: int = 100) -> str:
    """Remove o que o Drive trata mal em nomes de arquivo/pasta."""
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", (texto or "").strip())
    limpo = re.sub(r"\s{2,}", " ", limpo).strip(" .-")
    return (limpo or "sem-nome")[:limite]


class DriveClient:
    def __init__(self, tokens: TokenProvider, timeout: float = 120.0) -> None:
        self.tokens = tokens
        self.timeout = timeout

    def _request(self, metodo: str, url: str, **kwargs: Any) -> dict[str, Any]:
        headers = {**self.tokens.headers(), **kwargs.pop("headers", {})}
        with make_client(timeout=self.timeout) as client:
            try:
                r = client.request(metodo, url, headers=headers, **kwargs)
            except httpx.HTTPError as exc:
                raise DriveError(f"falha de rede na Drive API: {exc}") from exc
        if r.status_code >= 400:
            raise DriveError(f"Drive API {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else {}

    # --- pastas ---

    def criar_pasta(self, nome: str, pai: str | None = None) -> dict[str, Any]:
        corpo: dict[str, Any] = {"name": nome_seguro(nome), "mimeType": MIME_PASTA}
        if pai:
            corpo["parents"] = [pai]
        return self._request(
            "POST", f"{API}/files", json=corpo, params={"fields": "id,name,webViewLink"}
        )

    def buscar(self, nome: str, pai: str | None = None, mimetype: str | None = None) -> dict | None:
        """Procura um item pelo nome exato. Só encontra o que este app criou."""
        clausulas = [f"name = '{nome_seguro(nome)}'", "trashed = false"]
        if pai:
            clausulas.append(f"'{pai}' in parents")
        if mimetype:
            clausulas.append(f"mimeType = '{mimetype}'")
        resposta = self._request(
            "GET",
            f"{API}/files",
            params={
                "q": " and ".join(clausulas),
                "fields": "files(id,name,webViewLink)",
                "pageSize": 1,
            },
        )
        arquivos = resposta.get("files") or []
        return arquivos[0] if arquivos else None

    def garantir_pasta(self, nome: str, pai: str | None = None) -> dict[str, Any]:
        """Devolve a pasta com esse nome, criando se ainda não existir."""
        return self.buscar(nome, pai=pai, mimetype=MIME_PASTA) or self.criar_pasta(nome, pai)

    # --- arquivos ---

    def enviar_arquivo(
        self,
        conteudo: bytes,
        nome: str,
        pasta_id: str,
        mimetype: str = "",
    ) -> dict[str, Any]:
        """Upload multipart: metadados e bytes numa única requisição."""
        nome = nome_seguro(nome)
        mimetype = mimetype or mimetypes.guess_type(nome)[0] or "application/octet-stream"
        fronteira = f"----claude{secrets.token_hex(16)}"
        metadados = json.dumps({"name": nome, "parents": [pasta_id]}).encode("utf-8")

        corpo = b"".join(
            [
                f"--{fronteira}\r\n".encode(),
                b"Content-Type: application/json; charset=UTF-8\r\n\r\n",
                metadados,
                f"\r\n--{fronteira}\r\n".encode(),
                f"Content-Type: {mimetype}\r\n\r\n".encode(),
                conteudo,
                f"\r\n--{fronteira}--\r\n".encode(),
            ]
        )
        return self._request(
            "POST",
            UPLOAD,
            params={"uploadType": "multipart", "fields": "id,name,webViewLink"},
            headers={"Content-Type": f"multipart/related; boundary={fronteira}"},
            content=corpo,
        )

    def mover(self, arquivo_id: str, pasta_id: str) -> dict[str, Any]:
        atual = self._request("GET", f"{API}/files/{arquivo_id}", params={"fields": "parents"})
        anteriores = ",".join(atual.get("parents") or [])
        return self._request(
            "PATCH",
            f"{API}/files/{arquivo_id}",
            params={
                "addParents": pasta_id,
                "removeParents": anteriores,
                "fields": "id,name,webViewLink",
            },
        )

    def link(self, arquivo_id: str) -> str:
        dados = self._request(
            "GET", f"{API}/files/{arquivo_id}", params={"fields": "webViewLink"}
        )
        return dados.get("webViewLink", "")
