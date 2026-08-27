"""Serviço FastAPI que recebe o webhook da Evolution API e fala com o Gmail.

Suba com:  uvicorn whatsapp.webhook:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from .config import get_settings
from .crm import CRM
from .drive import DriveClient
from .evolution import EvolutionClient, EvolutionError
from .gmail import GmailClient
from .google_oauth import TokenProvider
from .handlers import Roteador
from .notifier import Notificador
from .sheets import SheetsClient
from .state import Store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("whatsapp.webhook")

settings = get_settings()
store = Store(settings.state_file)
tokens = TokenProvider(settings)
evolution = EvolutionClient(settings)
gmail = GmailClient(tokens)

crm: CRM | None = None
if settings.crm_configurado:
    crm = CRM(
        sheets=SheetsClient(tokens),
        drive=DriveClient(tokens),
        planilha_id=settings.crm_planilha_id,
        pasta_raiz_id=settings.crm_pasta_raiz_id,
    )

roteador = Roteador(settings, evolution, gmail, store, crm=crm)
notificador = Notificador(settings, evolution, gmail, store)


async def _loop_notificacao() -> None:
    intervalo = settings.gmail_poll_segundos
    log.info("polling do Gmail ativo a cada %ds", intervalo)
    while True:
        await asyncio.sleep(intervalo)
        try:
            await asyncio.to_thread(notificador.verificar)
        except Exception:  # noqa: BLE001 - o loop não pode morrer
            log.exception("erro no ciclo de notificação")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.evolution_configurado:
        log.warning("EVOLUTION_URL/API_KEY/INSTANCE incompletos — envio desativado")
    if not settings.gmail_configurado:
        log.warning("credenciais do Google ausentes — rode: python -m whatsapp.autorizar_google")
    if not settings.numeros_autorizados:
        log.warning(
            "WHATSAPP_ALLOWED_NUMBERS vazio — TODA mensagem será ignorada (fail-closed)"
        )
    if not settings.webhook_token:
        log.warning("WEBHOOK_TOKEN vazio — o endpoint aceita qualquer origem")
    if crm is None:
        log.warning(
            "CRM desativado — defina CRM_PLANILHA_ID e CRM_PASTA_RAIZ_ID "
            "(rode: python -m whatsapp.criar_crm)"
        )

    tarefa: asyncio.Task[None] | None = None
    if settings.gmail_poll_segundos > 0:
        tarefa = asyncio.create_task(_loop_notificacao())
    try:
        yield
    finally:
        if tarefa is not None:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa


app = FastAPI(
    title="WhatsApp ↔ Gmail",
    description="Ponte entre a Evolution API e o Gmail.",
    version="1.0.0",
    lifespan=lifespan,
)


def _token_ok(recebido: str | None) -> bool:
    if not settings.webhook_token:
        return True
    return bool(recebido) and hmac.compare_digest(recebido, settings.webhook_token)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "evolution": settings.evolution_configurado,
        "gmail": settings.gmail_configurado,
        "numeros_autorizados": len(settings.numeros_autorizados),
        "polling_segundos": settings.gmail_poll_segundos,
        "crm": crm is not None,
    }


@app.post("/webhook/evolution")
async def webhook_evolution(
    request: Request,
    tarefas: BackgroundTasks,
    x_webhook_token: str | None = Header(default=None),
) -> dict[str, str]:
    """Recebe `messages.upsert`. Responde 200 imediatamente e trabalha em background.

    A Evolution reenvia o evento se demorarmos; processar de forma síncrona
    causaria mensagens duplicadas.
    """
    if not _token_ok(x_webhook_token or request.query_params.get("token")):
        raise HTTPException(status_code=401, detail="token inválido")

    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="corpo não é JSON") from None

    tarefas.add_task(roteador.processar_evento, payload)
    return {"status": "recebido"}


class RegistroWebhook(BaseModel):
    url: str  # URL pública deste serviço, ex.: https://dominio/webhook/evolution?token=...


@app.post("/admin/registrar-webhook")
def registrar_webhook(
    corpo: RegistroWebhook,
    x_webhook_token: str | None = Header(default=None),
) -> dict[str, Any]:
    """Aponta a instância da Evolution para este serviço (evita curl na mão)."""
    if not _token_ok(x_webhook_token):
        raise HTTPException(status_code=401, detail="token inválido")
    try:
        return evolution.configurar_webhook(corpo.url)
    except EvolutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/admin/verificar-gmail")
def verificar_gmail(x_webhook_token: str | None = Header(default=None)) -> dict[str, int]:
    """Dispara uma rodada de polling na hora (útil para testar sem esperar)."""
    if not _token_ok(x_webhook_token):
        raise HTTPException(status_code=401, detail="token inválido")
    return {"notificados": notificador.verificar()}
