"""Cliente da Gmail API v1 (REST direto, via httpx/truststore).

Cobre o que a ponte com o WhatsApp precisa: listar, ler, responder, encaminhar,
enviar com anexo, arquivar e baixar anexos.
"""

from __future__ import annotations

import base64
import re
from datetime import timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any

import httpx

from http_session import make_client

from .google_oauth import TokenProvider

API = "https://www.googleapis.com/gmail/v1/users/me"


class GmailError(RuntimeError):
    pass


def _b64url_decode(dado: str) -> bytes:
    if not dado:
        return b""
    faltando = (-len(dado)) % 4
    return base64.urlsafe_b64decode(dado + "=" * faltando)


def _b64url_encode(dado: bytes) -> str:
    return base64.urlsafe_b64encode(dado).decode("ascii")


_ENTIDADES = {
    "&nbsp;": " ",
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
}


def _html_para_texto(html: str) -> str:
    texto = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    texto = re.sub(r"(?i)<br\s*/?>", "\n", texto)
    texto = re.sub(r"(?i)</p>", "\n\n", texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    for entidade, char in _ENTIDADES.items():
        texto = texto.replace(entidade, char)
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


class GmailClient:
    def __init__(self, tokens: TokenProvider, timeout: float = 60.0) -> None:
        self.tokens = tokens
        self.timeout = timeout

    # --- transporte ---

    def _request(self, metodo: str, url: str, **kwargs: Any) -> dict[str, Any]:
        headers = {**self.tokens.headers(), **kwargs.pop("headers", {})}
        with make_client(timeout=self.timeout) as client:
            try:
                r = client.request(metodo, url, headers=headers, **kwargs)
            except httpx.HTTPError as exc:
                raise GmailError(f"falha de rede na Gmail API: {exc}") from exc
        if r.status_code >= 400:
            raise GmailError(f"Gmail API {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else {}

    # --- leitura ---

    def listar(self, query: str = "is:unread in:inbox", limite: int = 5) -> list[dict[str, Any]]:
        """Busca mensagens usando a sintaxe nativa do Gmail e devolve resumos."""
        resposta = self._request(
            "GET",
            f"{API}/messages",
            params={"q": query, "maxResults": max(1, min(limite, 25))},
        )
        return [self.resumo(m["id"]) for m in resposta.get("messages", [])]

    def resumo(self, msg_id: str) -> dict[str, Any]:
        """Metadados de uma mensagem, sem baixar o corpo inteiro."""
        msg = self._request(
            "GET",
            f"{API}/messages/{msg_id}",
            params={
                "format": "metadata",
                "metadataHeaders": ["From", "To", "Subject", "Date"],
            },
        )
        cabecalhos = _headers(msg)
        return {
            "id": msg.get("id"),
            "thread_id": msg.get("threadId"),
            "de": cabecalhos.get("from", ""),
            "para": cabecalhos.get("to", ""),
            "assunto": cabecalhos.get("subject", "(sem assunto)"),
            "data": _formatar_data(cabecalhos.get("date", "")),
            "resumo": (msg.get("snippet") or "").strip(),
            "nao_lida": "UNREAD" in (msg.get("labelIds") or []),
            "labels": msg.get("labelIds") or [],
        }

    def ler(self, msg_id: str) -> dict[str, Any]:
        """Mensagem completa: cabeçalhos, corpo em texto e lista de anexos."""
        msg = self._request("GET", f"{API}/messages/{msg_id}", params={"format": "full"})
        cabecalhos = _headers(msg)
        corpo, anexos = _extrair_corpo_e_anexos(msg.get("payload") or {})
        return {
            "id": msg.get("id"),
            "thread_id": msg.get("threadId"),
            "de": cabecalhos.get("from", ""),
            "para": cabecalhos.get("to", ""),
            "cc": cabecalhos.get("cc", ""),
            "assunto": cabecalhos.get("subject", "(sem assunto)"),
            "data": _formatar_data(cabecalhos.get("date", "")),
            "message_id": cabecalhos.get("message-id", ""),
            "references": cabecalhos.get("references", ""),
            "corpo": corpo,
            "anexos": anexos,
        }

    def baixar_anexo(self, msg_id: str, attachment_id: str) -> bytes:
        dados = self._request("GET", f"{API}/messages/{msg_id}/attachments/{attachment_id}")
        return _b64url_decode(dados.get("data", ""))

    # --- escrita ---

    def enviar(
        self,
        para: str,
        assunto: str,
        corpo: str,
        anexos: list[tuple[str, str, bytes]] | None = None,
        thread_id: str | None = None,
        in_reply_to: str = "",
        references: str = "",
        cc: str = "",
    ) -> dict[str, Any]:
        """Envia um e-mail. `anexos` = lista de (nome, mimetype, conteúdo)."""
        mensagem = EmailMessage()
        mensagem["To"] = para
        mensagem["Subject"] = assunto
        if cc:
            mensagem["Cc"] = cc
        if in_reply_to:
            mensagem["In-Reply-To"] = in_reply_to
            mensagem["References"] = (references + " " + in_reply_to).strip()
        mensagem.set_content(corpo)

        for nome, mimetype, conteudo in anexos or []:
            maintype, _, subtype = (mimetype or "application/octet-stream").partition("/")
            mensagem.add_attachment(
                conteudo,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=nome,
            )

        corpo_json: dict[str, Any] = {"raw": _b64url_encode(mensagem.as_bytes())}
        if thread_id:
            corpo_json["threadId"] = thread_id
        return self._request("POST", f"{API}/messages/send", json=corpo_json)

    def responder(
        self,
        msg_id: str,
        texto: str,
        anexos: list[tuple[str, str, bytes]] | None = None,
    ) -> dict[str, Any]:
        """Responde ao remetente mantendo a thread original."""
        original = self.ler(msg_id)
        remetente = parseaddr(original["de"])[1] or original["de"]
        assunto = original["assunto"]
        if not assunto.lower().startswith("re:"):
            assunto = f"Re: {assunto}"
        return self.enviar(
            para=remetente,
            assunto=assunto,
            corpo=texto,
            anexos=anexos,
            thread_id=original["thread_id"],
            in_reply_to=original["message_id"],
            references=original["references"],
        )

    def encaminhar(self, msg_id: str, para: str, comentario: str = "") -> dict[str, Any]:
        """Encaminha texto e anexos da mensagem original."""
        original = self.ler(msg_id)
        assunto = original["assunto"]
        if not assunto.lower().startswith(("fwd:", "enc:")):
            assunto = f"Fwd: {assunto}"
        prefacio = f"{comentario}\n\n" if comentario else ""
        cabecalho = (
            "---------- Mensagem encaminhada ----------\n"
            f"De: {original['de']}\n"
            f"Data: {original['data']}\n"
            f"Assunto: {original['assunto']}\n"
            f"Para: {original['para']}\n\n"
        )
        anexos = [
            (a["nome"], a["mimetype"], self.baixar_anexo(msg_id, a["attachment_id"]))
            for a in original["anexos"]
            if a.get("attachment_id")
        ]
        return self.enviar(para, assunto, prefacio + cabecalho + original["corpo"], anexos=anexos)

    # --- labels ---

    def _modificar(
        self, msg_id: str, remover: list[str], adicionar: list[str] | None = None
    ) -> None:
        self._request(
            "POST",
            f"{API}/messages/{msg_id}/modify",
            json={"removeLabelIds": remover, "addLabelIds": adicionar or []},
        )

    def marcar_lida(self, msg_id: str) -> None:
        self._modificar(msg_id, remover=["UNREAD"])

    def arquivar(self, msg_id: str) -> None:
        self._modificar(msg_id, remover=["INBOX", "UNREAD"])

    def perfil(self) -> dict[str, Any]:
        return self._request("GET", f"{API}/profile")


# --- parsing do payload MIME devolvido pela API ---


def _headers(msg: dict[str, Any]) -> dict[str, str]:
    payload = msg.get("payload") or {}
    return {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers", [])}


def _formatar_data(bruta: str) -> str:
    if not bruta:
        return ""
    try:
        dt = parsedate_to_datetime(bruta)
    except (TypeError, ValueError):
        return bruta
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().strftime("%d/%m/%Y %H:%M")


def _extrair_corpo_e_anexos(payload: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Percorre a árvore MIME juntando o melhor corpo textual e os anexos."""
    textos: list[str] = []
    htmls: list[str] = []
    anexos: list[dict[str, Any]] = []

    def visitar(parte: dict[str, Any]) -> None:
        mimetype = parte.get("mimeType", "")
        corpo = parte.get("body") or {}
        nome = parte.get("filename") or ""

        if nome and corpo.get("attachmentId"):
            anexos.append(
                {
                    "nome": nome,
                    "mimetype": mimetype or "application/octet-stream",
                    "tamanho": corpo.get("size", 0),
                    "attachment_id": corpo["attachmentId"],
                }
            )
        elif mimetype == "text/plain" and corpo.get("data"):
            textos.append(_b64url_decode(corpo["data"]).decode("utf-8", "replace"))
        elif mimetype == "text/html" and corpo.get("data"):
            htmls.append(_b64url_decode(corpo["data"]).decode("utf-8", "replace"))

        for filha in parte.get("parts") or []:
            visitar(filha)

    visitar(payload)

    if textos:
        corpo = "\n".join(textos).strip()
    elif htmls:
        corpo = _html_para_texto("\n".join(htmls))
    else:
        corpo = "(sem corpo textual)"
    return corpo, anexos
