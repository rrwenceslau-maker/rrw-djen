"""CRM: cada número do WhatsApp vira uma pasta de atendimento no Drive e uma
linha na planilha; cada mensagem vira uma interação registrada.

Estrutura criada no seu Drive:

    CRM WhatsApp/                        <- pasta raiz
      CRM WhatsApp (planilha)            <- Contatos + Interações
      5511999998888 - João Silva/        <- uma pasta por número
        2026-08-27 14-30 procuracao.pdf
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .drive import DriveClient
from .sheets import SheetsClient, SheetsError

log = logging.getLogger(__name__)

FUSO = ZoneInfo("America/Sao_Paulo")

ABA_CONTATOS = "Contatos"
ABA_INTERACOES = "Interacoes"

CABECALHO_CONTATOS = [
    "Numero",
    "Nome",
    "Primeiro contato",
    "Ultimo contato",
    "Mensagens",
    "Pasta no Drive",
    "Status",
    "Observacoes",
]
CABECALHO_INTERACOES = [
    "Data/hora",
    "Numero",
    "Nome",
    "Direcao",
    "Tipo",
    "Mensagem",
    "Arquivo",
]

# Colunas da aba Contatos (1-based, para montar intervalos A1).
COL_NOME = "B"
COL_ULTIMO = "D"
COL_MENSAGENS = "E"


class CRMError(RuntimeError):
    pass


def agora() -> datetime:
    return datetime.now(FUSO)


def _formatar(momento: datetime) -> str:
    return momento.strftime("%d/%m/%Y %H:%M:%S")


def _id_da_url(url: str) -> str:
    achado = re.search(r"/folders/([A-Za-z0-9_-]+)", url or "")
    return achado.group(1) if achado else ""


class CRM:
    """Orquestra planilha + Drive. Todo método é tolerante a falha parcial:
    registrar a interação nunca deve impedir o atendimento de continuar."""

    def __init__(
        self,
        sheets: SheetsClient,
        drive: DriveClient,
        planilha_id: str,
        pasta_raiz_id: str,
    ) -> None:
        self.sheets = sheets
        self.drive = drive
        self.planilha_id = planilha_id
        self.pasta_raiz_id = pasta_raiz_id
        # numero -> {"linha": int, "pasta_id": str, "pasta_url": str, "nome": str}
        self._cache: dict[str, dict[str, Any]] | None = None

    # --- índice de contatos ---

    def _indice(self) -> dict[str, dict[str, Any]]:
        """Lê a aba Contatos uma vez e mantém o mapa em memória."""
        if self._cache is None:
            self._cache = {}
            try:
                linhas = self.sheets.ler(self.planilha_id, f"{ABA_CONTATOS}!A2:F")
            except SheetsError as exc:
                log.error("nao consegui ler a aba de contatos: %s", exc)
                return self._cache
            for deslocamento, linha in enumerate(linhas):
                numero = (linha[0] if linha else "").strip()
                if not numero:
                    continue
                url = linha[5] if len(linha) > 5 else ""
                self._cache[numero] = {
                    "linha": deslocamento + 2,  # +2: cabeçalho e base 1
                    "nome": linha[1] if len(linha) > 1 else "",
                    "pasta_url": url,
                    "pasta_id": _id_da_url(url),
                }
        return self._cache

    def contato(self, numero: str) -> dict[str, Any] | None:
        return self._indice().get(numero)

    # --- contatos ---

    def garantir_contato(self, numero: str, nome: str = "") -> dict[str, Any]:
        """Devolve o contato, criando pasta no Drive e linha na planilha se novo."""
        indice = self._indice()
        existente = indice.get(numero)
        if existente:
            if not existente.get("pasta_id"):
                self._vincular_pasta(numero, existente, nome)
            return existente

        rotulo = f"{numero} - {nome}".strip(" -") if nome else numero
        pasta = self.drive.garantir_pasta(rotulo, pai=self.pasta_raiz_id)
        pasta_url = pasta.get("webViewLink") or (
            f"https://drive.google.com/drive/folders/{pasta['id']}"
        )
        momento = _formatar(agora())
        self.sheets.acrescentar(
            self.planilha_id,
            ABA_CONTATOS,
            [[numero, nome, momento, momento, 0, pasta_url, "Novo", ""]],
        )
        # A linha exata só é conhecida relendo; invalidar o cache é mais barato
        # e mais seguro do que adivinhar em caso de escrita concorrente.
        self._cache = None
        registro = self._indice().get(numero) or {
            "linha": 0,
            "nome": nome,
            "pasta_url": pasta_url,
            "pasta_id": pasta["id"],
        }
        log.info("contato novo: %s (%s)", numero, nome or "sem nome")
        return registro

    def _vincular_pasta(self, numero: str, registro: dict[str, Any], nome: str) -> None:
        """Recria a pasta de um contato que ficou sem link (linha editada à mão)."""
        rotulo = f"{numero} - {nome}".strip(" -") if nome else numero
        pasta = self.drive.garantir_pasta(rotulo, pai=self.pasta_raiz_id)
        url = pasta.get("webViewLink") or f"https://drive.google.com/drive/folders/{pasta['id']}"
        registro["pasta_id"] = pasta["id"]
        registro["pasta_url"] = url
        if registro.get("linha"):
            self.sheets.atualizar(
                self.planilha_id, f"{ABA_CONTATOS}!F{registro['linha']}", [[url]]
            )

    # --- interações ---

    def registrar(
        self,
        numero: str,
        nome: str,
        direcao: str,
        tipo: str,
        texto: str,
        arquivo_url: str = "",
    ) -> dict[str, Any]:
        """Registra uma mensagem e atualiza o resumo do contato."""
        registro = self.garantir_contato(numero, nome)
        self.sheets.acrescentar(
            self.planilha_id,
            ABA_INTERACOES,
            [
                [
                    _formatar(agora()),
                    numero,
                    nome or registro.get("nome", ""),
                    direcao,
                    tipo,
                    (texto or "")[:2000],
                    arquivo_url,
                ]
            ],
        )
        self._atualizar_resumo(numero, nome, registro)
        return registro

    def _atualizar_resumo(self, numero: str, nome: str, registro: dict[str, Any]) -> None:
        linha = registro.get("linha")
        if not linha:
            return
        try:
            atual = self.sheets.ler(
                self.planilha_id, f"{ABA_CONTATOS}!{COL_MENSAGENS}{linha}"
            )
            contagem = int((atual[0][0] if atual and atual[0] else 0) or 0) + 1
        except (SheetsError, ValueError, IndexError):
            contagem = 1

        self.sheets.atualizar(
            self.planilha_id,
            f"{ABA_CONTATOS}!{COL_ULTIMO}{linha}:{COL_MENSAGENS}{linha}",
            [[_formatar(agora()), contagem]],
        )
        # O WhatsApp só revela o nome do perfil em algumas mensagens; grava na
        # primeira vez que ele aparecer.
        if nome and not registro.get("nome"):
            self.sheets.atualizar(
                self.planilha_id, f"{ABA_CONTATOS}!{COL_NOME}{linha}", [[nome]]
            )
            registro["nome"] = nome

    # --- arquivos ---

    def salvar_arquivo(
        self,
        numero: str,
        nome_contato: str,
        nome_arquivo: str,
        conteudo: bytes,
        mimetype: str = "",
    ) -> str:
        """Sobe um arquivo recebido para a pasta de atendimento do número."""
        registro = self.garantir_contato(numero, nome_contato)
        pasta_id = registro.get("pasta_id")
        if not pasta_id:
            raise CRMError(f"contato {numero} está sem pasta no Drive")
        carimbo = agora().strftime("%Y-%m-%d %H-%M")
        arquivo = self.drive.enviar_arquivo(
            conteudo, f"{carimbo} {nome_arquivo}", pasta_id, mimetype
        )
        return arquivo.get("webViewLink") or ""

    # --- consulta ---

    def historico(self, numero: str, limite: int = 10) -> list[list[str]]:
        """Últimas interações de um número, da mais recente para a mais antiga."""
        try:
            linhas = self.sheets.ler(self.planilha_id, f"{ABA_INTERACOES}!A2:G")
        except SheetsError as exc:
            raise CRMError(f"não consegui ler as interações: {exc}") from exc
        do_contato = [linha for linha in linhas if len(linha) > 1 and linha[1] == numero]
        return list(reversed(do_contato[-limite:]))

    def resumo_contato(self, numero: str) -> dict[str, Any] | None:
        """Linha da aba Contatos como dicionário, ou None se não existir."""
        registro = self.contato(numero)
        if not registro or not registro.get("linha"):
            return None
        linhas = self.sheets.ler(
            self.planilha_id, f"{ABA_CONTATOS}!A{registro['linha']}:H{registro['linha']}"
        )
        if not linhas:
            return None
        valores = linhas[0] + [""] * (len(CABECALHO_CONTATOS) - len(linhas[0]))
        return dict(zip(CABECALHO_CONTATOS, valores))

    def total_contatos(self) -> int:
        return len(self._indice())

    def link_planilha(self) -> str:
        return f"https://docs.google.com/spreadsheets/d/{self.planilha_id}"

    def buscar_por_nome(self, termo: str, limite: int = 5) -> list[dict[str, Any]]:
        """Busca contatos cujo nome ou número contenha o termo."""
        termo = (termo or "").strip().lower()
        if not termo:
            return []
        achados = []
        for numero, registro in self._indice().items():
            alvo = f"{numero} {registro.get('nome', '')}".lower()
            if termo in alvo:
                achados.append({"numero": numero, **registro})
            if len(achados) >= limite:
                break
        return achados


def preparar_planilha(sheets: SheetsClient, planilha_id: str) -> None:
    """Escreve os cabeçalhos das duas abas. Idempotente."""
    sheets.atualizar(planilha_id, f"{ABA_CONTATOS}!A1", [CABECALHO_CONTATOS])
    sheets.atualizar(planilha_id, f"{ABA_INTERACOES}!A1", [CABECALHO_INTERACOES])
    sheets.congelar_cabecalho(planilha_id)
