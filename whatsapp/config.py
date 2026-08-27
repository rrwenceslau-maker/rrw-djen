"""Configuração do serviço WhatsApp/Gmail — tudo vem de variáveis de ambiente.

Veja `.env.example` na raiz do projeto para a lista completa.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

RAIZ = Path(__file__).resolve().parent.parent


def _env(nome: str, padrao: str = "") -> str:
    return (os.getenv(nome) or padrao).strip()


def _env_int(nome: str, padrao: int) -> int:
    try:
        return int(_env(nome) or padrao)
    except ValueError:
        return padrao


def normalizar_numero(valor: str) -> str:
    """Reduz um JID ou telefone formatado a apenas dígitos.

    "5511988887777@s.whatsapp.net" -> "5511988887777"
    "+55 (11) 98888-7777"          -> "5511988887777"
    """
    return re.sub(r"\D", "", (valor or "").split("@")[0])


@dataclass(frozen=True)
class Settings:
    # --- Evolution API ---
    evolution_url: str
    evolution_api_key: str
    evolution_instance: str

    # --- Segurança do webhook ---
    webhook_token: str
    numeros_autorizados: tuple[str, ...]

    # --- Google OAuth / Gmail ---
    google_client_id: str
    google_client_secret: str
    google_refresh_token: str

    # --- Notificação de e-mails novos ---
    gmail_poll_segundos: int
    gmail_poll_query: str
    numero_notificacao: str

    # --- CRM (planilha + pastas no Drive) ---
    crm_planilha_id: str
    crm_pasta_raiz_id: str
    crm_salvar_midia: bool

    # --- Operação ---
    state_file: Path
    max_chars_mensagem: int

    @property
    def crm_configurado(self) -> bool:
        return bool(self.crm_planilha_id and self.crm_pasta_raiz_id and self.gmail_configurado)

    @property
    def gmail_configurado(self) -> bool:
        return bool(
            self.google_client_id
            and self.google_client_secret
            and self.google_refresh_token
        )

    @property
    def evolution_configurado(self) -> bool:
        return bool(self.evolution_url and self.evolution_api_key and self.evolution_instance)

    def autorizado(self, jid_ou_numero: str) -> bool:
        """Whitelist obrigatória: sem números configurados, nada é aceito.

        A caixa de e-mail fica exposta a quem consegue mandar mensagem para o
        número da instância — por isso o padrão é negar (fail-closed).
        """
        numero = normalizar_numero(jid_ou_numero)
        if not numero or not self.numeros_autorizados:
            return False
        return numero in self.numeros_autorizados


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    autorizados = tuple(
        n for n in (normalizar_numero(x) for x in _env("WHATSAPP_ALLOWED_NUMBERS").split(",")) if n
    )
    return Settings(
        evolution_url=_env("EVOLUTION_URL").rstrip("/"),
        evolution_api_key=_env("EVOLUTION_API_KEY"),
        evolution_instance=_env("EVOLUTION_INSTANCE"),
        webhook_token=_env("WEBHOOK_TOKEN"),
        numeros_autorizados=autorizados,
        google_client_id=_env("GOOGLE_CLIENT_ID"),
        google_client_secret=_env("GOOGLE_CLIENT_SECRET"),
        google_refresh_token=_env("GOOGLE_REFRESH_TOKEN"),
        gmail_poll_segundos=_env_int("GMAIL_POLL_SECONDS", 0),
        gmail_poll_query=_env("GMAIL_POLL_QUERY", "is:unread in:inbox"),
        numero_notificacao=normalizar_numero(
            _env("WHATSAPP_NOTIFY_NUMBER") or (autorizados[0] if autorizados else "")
        ),
        crm_planilha_id=_env("CRM_PLANILHA_ID"),
        crm_pasta_raiz_id=_env("CRM_PASTA_RAIZ_ID"),
        crm_salvar_midia=_env("CRM_SALVAR_MIDIA", "true").lower()
        not in {"0", "false", "nao", "não", "off"},
        state_file=Path(_env("WHATSAPP_STATE_FILE") or (RAIZ / ".whatsapp_state.json")),
        max_chars_mensagem=_env_int("WHATSAPP_MAX_CHARS", 3500),
    )
