"""Sentido inverso: avisa no WhatsApp quando chega e-mail novo no Gmail.

Usa polling simples (a Gmail API tem push via Pub/Sub, mas exige projeto GCP
com tópico configurado — polling de 1-5 min resolve o caso de uso sem isso).
"""

from __future__ import annotations

import logging
from typing import Any

from .config import Settings
from .evolution import EvolutionClient, EvolutionError
from .gmail import GmailClient, GmailError
from .google_oauth import GoogleAuthError
from .state import Store

log = logging.getLogger(__name__)

CHAVE_VISTOS = "gmail_notificados"


class Notificador:
    def __init__(
        self,
        settings: Settings,
        evolution: EvolutionClient,
        gmail: GmailClient,
        store: Store,
    ) -> None:
        self.settings = settings
        self.evolution = evolution
        self.gmail = gmail
        self.store = store

    def verificar(self) -> int:
        """Uma rodada de verificação. Devolve quantos e-mails foram avisados."""
        destino = self.settings.numero_notificacao
        if not destino:
            log.warning("sem WHATSAPP_NOTIFY_NUMBER — notificação desligada")
            return 0

        try:
            recentes = self.gmail.listar(query=self.settings.gmail_poll_query, limite=10)
        except (GmailError, GoogleAuthError) as exc:
            log.error("polling do Gmail falhou: %s", exc)
            return 0

        primeira_rodada = self.store.get(CHAVE_VISTOS) is None
        novos = [m for m in recentes if not self.store.ja_notificado(m["id"])]
        if not novos:
            if primeira_rodada:
                self.store.set(CHAVE_VISTOS, [])
            return 0

        # Na primeira rodada só registramos o que já existia, para não disparar
        # dezenas de mensagens de uma vez ao subir o serviço.
        if primeira_rodada:
            self.store.marcar_notificados([m["id"] for m in novos])
            log.info("primeira rodada: %d e-mails marcados sem notificar", len(novos))
            return 0

        for email in reversed(novos):
            try:
                self.evolution.enviar_texto(destino, _formatar(email))
            except EvolutionError as exc:
                log.error("falha ao notificar sobre %s: %s", email["id"], exc)
                return 0
        self.store.marcar_notificados([m["id"] for m in novos])
        log.info("notificados %d e-mail(s) novos", len(novos))
        return len(novos)


def _formatar(email: dict[str, Any]) -> str:
    return (
        "📬 *Novo e-mail*\n"
        f"*De:* {email['de']}\n"
        f"*Assunto:* {email['assunto']}\n"
        f"*Data:* {email['data']}\n\n"
        f"{email['resumo'][:300]}\n\n"
        "_Rode `/emails` para abrir e responder._"
    )
