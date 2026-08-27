"""Cliente da Evolution API (v2, com fallback para o formato v1).

A Evolution mudou o corpo de `sendText` entre v1 (`{"textMessage": {...}}`) e
v2 (`{"text": "..."}`). Enviamos v2 e, se a instância responder 400, repetimos
no formato v1 — assim o mesmo código serve para as duas.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from http_session import make_client

from .config import Settings, normalizar_numero

log = logging.getLogger(__name__)


class EvolutionError(RuntimeError):
    pass


class EvolutionClient:
    def __init__(self, settings: Settings, timeout: float = 30.0) -> None:
        self.base = settings.evolution_url
        self.instance = settings.evolution_instance
        self.headers = {
            "apikey": settings.evolution_api_key,
            "Content-Type": "application/json",
        }
        self.timeout = timeout
        self.max_chars = settings.max_chars_mensagem

    # --- transporte ---

    def _request(self, metodo: str, caminho: str, **kwargs: Any) -> dict[str, Any]:
        url = f"{self.base}{caminho}"
        with make_client(timeout=self.timeout) as client:
            try:
                r = client.request(metodo, url, headers=self.headers, **kwargs)
            except httpx.HTTPError as exc:
                raise EvolutionError(f"falha de rede em {caminho}: {exc}") from exc
            if r.status_code >= 400:
                raise EvolutionError(f"{r.status_code} em {caminho}: {r.text[:400]}")
            if not r.content:
                return {}
            try:
                return r.json()
            except ValueError:
                return {"raw": r.text}

    # --- envio ---

    def enviar_texto(self, numero: str, texto: str) -> dict[str, Any]:
        """Envia texto, quebrando automaticamente mensagens muito longas."""
        destino = normalizar_numero(numero)
        resposta: dict[str, Any] = {}
        for parte in _fatiar(texto, self.max_chars):
            corpo: dict[str, Any] = {"number": destino, "text": parte}
            try:
                resposta = self._request(
                    "POST", f"/message/sendText/{self.instance}", json=corpo
                )
            except EvolutionError as exc:
                if "400" not in str(exc):
                    raise
                log.info("sendText v2 recusado, tentando formato v1")
                resposta = self._request(
                    "POST",
                    f"/message/sendText/{self.instance}",
                    json={"number": destino, "textMessage": {"text": parte}},
                )
        return resposta

    def enviar_documento(
        self,
        numero: str,
        base64_conteudo: str,
        nome_arquivo: str,
        mimetype: str,
        legenda: str = "",
    ) -> dict[str, Any]:
        corpo = {
            "number": normalizar_numero(numero),
            "mediatype": "document",
            "mimetype": mimetype,
            "media": base64_conteudo,
            "fileName": nome_arquivo,
            "caption": legenda,
        }
        return self._request("POST", f"/message/sendMedia/{self.instance}", json=corpo)

    def marcar_lida(self, remote_jid: str, message_id: str, from_me: bool = False) -> None:
        """Best-effort: marcar como lida nunca deve derrubar o fluxo."""
        try:
            self._request(
                "POST",
                f"/chat/markMessageAsRead/{self.instance}",
                json={
                    "readMessages": [
                        {"remoteJid": remote_jid, "fromMe": from_me, "id": message_id}
                    ]
                },
            )
        except EvolutionError as exc:
            log.debug("markMessageAsRead falhou: %s", exc)

    def digitando(self, numero: str, ms: int = 1200) -> None:
        try:
            self._request(
                "POST",
                f"/chat/sendPresence/{self.instance}",
                json={
                    "number": normalizar_numero(numero),
                    "presence": "composing",
                    "delay": ms,
                },
            )
        except EvolutionError as exc:
            log.debug("sendPresence falhou: %s", exc)

    # --- recepção de mídia ---

    def baixar_midia(self, message: dict[str, Any]) -> dict[str, Any]:
        """Obtém o base64 de uma mídia recebida.

        `message` é o objeto `data` do webhook (precisa conter `key` e `message`).
        """
        return self._request(
            "POST",
            f"/chat/getBase64FromMediaMessage/{self.instance}",
            json={"message": message, "convertToMp4": False},
        )

    # --- administração ---

    def estado_conexao(self) -> dict[str, Any]:
        return self._request("GET", f"/instance/connectionState/{self.instance}")

    def configurar_webhook(self, url: str, eventos: list[str] | None = None) -> dict[str, Any]:
        corpo = {
            "webhook": {
                "enabled": True,
                "url": url,
                "webhookByEvents": False,
                "webhookBase64": False,
                "events": eventos or ["MESSAGES_UPSERT"],
            }
        }
        return self._request("POST", f"/webhook/set/{self.instance}", json=corpo)


def _fatiar(texto: str, limite: int) -> list[str]:
    """Quebra texto em pedaços <= limite, preferindo cortar em quebra de linha."""
    texto = texto or "(vazio)"
    if len(texto) <= limite:
        return [texto]
    partes: list[str] = []
    restante = texto
    while len(restante) > limite:
        corte = restante.rfind("\n", 0, limite)
        if corte < limite // 2:
            corte = limite
        partes.append(restante[:corte].rstrip())
        restante = restante[corte:].lstrip("\n")
    if restante:
        partes.append(restante)
    return partes
