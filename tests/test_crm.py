"""Testes do CRM: pasta por número no Drive + planilha de contatos/interações.

Sheets e Drive são substituídos por dublês que guardam o estado em memória,
então nada aqui toca a rede.
"""

from __future__ import annotations

import base64
import dataclasses
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_whatsapp import FakeEvolution, FakeGmail, fazer_settings  # noqa: E402
from whatsapp.crm import (  # noqa: E402
    ABA_CONTATOS,
    ABA_INTERACOES,
    CABECALHO_CONTATOS,
    CABECALHO_INTERACOES,
    CRM,
    _id_da_url,
)
from whatsapp.drive import nome_seguro  # noqa: E402
from whatsapp.handlers import Roteador  # noqa: E402
from whatsapp.state import Store  # noqa: E402


# --------------------------------------------------------------- dublês


class FakeDrive:
    """Guarda pastas e arquivos em memória, imitando o escopo drive.file."""

    def __init__(self) -> None:
        self.pastas: dict[tuple[str, str | None], dict[str, Any]] = {}
        self.arquivos: list[dict[str, Any]] = []
        self._seq = 0

    def _novo_id(self, prefixo: str) -> str:
        self._seq += 1
        return f"{prefixo}-{self._seq}"

    def criar_pasta(self, nome: str, pai: str | None = None) -> dict[str, Any]:
        nome = nome_seguro(nome)
        ident = self._novo_id("pasta")
        registro = {
            "id": ident,
            "name": nome,
            "webViewLink": f"https://drive.google.com/drive/folders/{ident}",
        }
        self.pastas[(nome, pai)] = registro
        return registro

    def buscar(self, nome: str, pai: str | None = None, mimetype: str | None = None):
        return self.pastas.get((nome_seguro(nome), pai))

    def garantir_pasta(self, nome: str, pai: str | None = None) -> dict[str, Any]:
        return self.buscar(nome, pai=pai) or self.criar_pasta(nome, pai)

    def enviar_arquivo(self, conteudo, nome, pasta_id, mimetype="") -> dict[str, Any]:
        ident = self._novo_id("arquivo")
        registro = {
            "id": ident,
            "name": nome_seguro(nome),
            "pasta_id": pasta_id,
            "bytes": conteudo,
            "mimetype": mimetype,
            "webViewLink": f"https://drive.google.com/file/d/{ident}/view",
        }
        self.arquivos.append(registro)
        return registro


class FakeSheets:
    """Planilha em memória: {aba: [linhas]}. Interpreta intervalos A1 simples."""

    def __init__(self) -> None:
        self.abas: dict[str, list[list[Any]]] = {
            ABA_CONTATOS: [list(CABECALHO_CONTATOS)],
            ABA_INTERACOES: [list(CABECALHO_INTERACOES)],
        }
        self.congelou = False

    @staticmethod
    def _partes(intervalo: str) -> tuple[str, str]:
        aba, _, resto = intervalo.partition("!")
        return aba, resto

    @staticmethod
    def _coluna(letra: str) -> int:
        return ord(letra.upper()) - ord("A")

    def _garantir(self, aba: str, linha_idx: int, colunas: int) -> list[Any]:
        linhas = self.abas.setdefault(aba, [])
        while len(linhas) <= linha_idx:
            linhas.append([])
        linha = linhas[linha_idx]
        while len(linha) < colunas:
            linha.append("")
        return linha

    def ler(self, planilha_id: str, intervalo: str) -> list[list[str]]:
        aba, resto = self._partes(intervalo)
        linhas = self.abas.get(aba, [])
        inicio, _, fim = resto.partition(":")
        col_ini = self._coluna(inicio[0])
        lin_ini = int(inicio[1:] or 1)
        col_fim = self._coluna(fim[0]) if fim and fim[0].isalpha() else len(CABECALHO_CONTATOS)
        lin_fim = int("".join(c for c in fim if c.isdigit()) or len(linhas))

        recorte = []
        for linha in linhas[lin_ini - 1 : lin_fim]:
            fatia = linha[col_ini : col_fim + 1]
            recorte.append([str(v) for v in fatia])
        while recorte and not any(recorte[-1]):
            recorte.pop()
        return recorte

    def acrescentar(self, planilha_id: str, aba: str, linhas: list[list[Any]]) -> dict:
        self.abas.setdefault(aba, []).extend(linhas)
        return {}

    def atualizar(self, planilha_id: str, intervalo: str, linhas: list[list[Any]]) -> dict:
        aba, resto = self._partes(intervalo)
        inicio = resto.partition(":")[0]
        col = self._coluna(inicio[0])
        lin = int(inicio[1:] or 1) - 1
        for deslocamento, valores in enumerate(linhas):
            alvo = self._garantir(aba, lin + deslocamento, col + len(valores))
            for i, valor in enumerate(valores):
                alvo[col + i] = valor
        return {}

    def congelar_cabecalho(self, planilha_id: str) -> None:
        self.congelou = True


@pytest.fixture()
def crm() -> CRM:
    return CRM(FakeSheets(), FakeDrive(), planilha_id="planilha-1", pasta_raiz_id="raiz-1")


# --------------------------------------------------------------- unidades


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://drive.google.com/drive/folders/abc123_-X", "abc123_-X"),
        ("https://drive.google.com/drive/folders/abc?usp=sharing", "abc"),
        ("", ""),
        ("texto qualquer", ""),
    ],
)
def test_id_da_url(url: str, esperado: str) -> None:
    assert _id_da_url(url) == esperado


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("João / Silva", "João - Silva"),
        ("con:trato?.pdf", "con-trato-.pdf"),
        ("   ", "sem-nome"),
    ],
)
def test_nome_seguro(entrada: str, esperado: str) -> None:
    assert nome_seguro(entrada) == esperado


# --------------------------------------------------------------- contatos


def test_contato_novo_cria_pasta_e_linha(crm: CRM) -> None:
    registro = crm.garantir_contato("5511999998888", "João Silva")

    assert registro["pasta_id"]
    pastas = list(crm.drive.pastas.values())
    assert [p["name"] for p in pastas] == ["5511999998888 - João Silva"]

    linhas = crm.sheets.abas[ABA_CONTATOS]
    assert len(linhas) == 2  # cabeçalho + o contato
    assert linhas[1][0] == "5511999998888"
    assert linhas[1][1] == "João Silva"
    assert linhas[1][6] == "Novo"


def test_contato_existente_nao_duplica(crm: CRM) -> None:
    primeiro = crm.garantir_contato("5511999998888", "João")
    segundo = crm.garantir_contato("5511999998888", "João")

    assert primeiro["pasta_id"] == segundo["pasta_id"]
    assert len(crm.sheets.abas[ABA_CONTATOS]) == 2
    assert len(crm.drive.pastas) == 1


def test_numero_sem_nome_usa_so_o_numero(crm: CRM) -> None:
    crm.garantir_contato("5511888887777")
    assert [p["name"] for p in crm.drive.pastas.values()] == ["5511888887777"]


def test_pasta_recriada_quando_link_some(crm: CRM) -> None:
    crm.garantir_contato("5511999998888", "João")
    # Simula alguém apagando a coluna do link na planilha.
    crm.sheets.abas[ABA_CONTATOS][1][5] = ""
    crm._cache = None

    registro = crm.garantir_contato("5511999998888", "João")
    assert registro["pasta_id"]
    assert crm.sheets.abas[ABA_CONTATOS][1][5].startswith("https://")


# --------------------------------------------------------------- interações


def test_registrar_grava_interacao_e_atualiza_resumo(crm: CRM) -> None:
    crm.registrar("5511999998888", "João", "recebida", "texto", "bom dia, doutor")

    interacoes = crm.sheets.abas[ABA_INTERACOES]
    assert len(interacoes) == 2
    assert interacoes[1][1] == "5511999998888"
    assert interacoes[1][3] == "recebida"
    assert interacoes[1][5] == "bom dia, doutor"

    assert crm.sheets.abas[ABA_CONTATOS][1][4] == 1  # contador de mensagens


def test_contador_de_mensagens_incrementa(crm: CRM) -> None:
    for i in range(3):
        crm.registrar("5511999998888", "João", "recebida", "texto", f"msg {i}")
    assert crm.sheets.abas[ABA_CONTATOS][1][4] == 3
    assert len(crm.sheets.abas[ABA_INTERACOES]) == 4


def test_nome_preenchido_quando_aparece_depois(crm: CRM) -> None:
    crm.registrar("5511999998888", "", "recebida", "texto", "oi")
    assert crm.sheets.abas[ABA_CONTATOS][1][1] == ""

    crm.registrar("5511999998888", "João Silva", "recebida", "texto", "sou o João")
    assert crm.sheets.abas[ABA_CONTATOS][1][1] == "João Silva"


def test_mensagem_longa_e_truncada(crm: CRM) -> None:
    crm.registrar("5511999998888", "João", "recebida", "texto", "x" * 5000)
    assert len(crm.sheets.abas[ABA_INTERACOES][1][5]) == 2000


def test_historico_devolve_do_mais_recente(crm: CRM) -> None:
    for i in range(4):
        crm.registrar("5511999998888", "João", "recebida", "texto", f"msg {i}")
    crm.registrar("5511777776666", "Outro", "recebida", "texto", "de outro numero")

    historico = crm.historico("5511999998888", limite=2)
    assert [linha[5] for linha in historico] == ["msg 3", "msg 2"]


# --------------------------------------------------------------- arquivos


def test_arquivo_vai_para_a_pasta_do_contato(crm: CRM) -> None:
    link = crm.salvar_arquivo(
        "5511999998888", "João", "procuracao.pdf", b"%PDF-1.4", "application/pdf"
    )

    assert link.startswith("https://drive.google.com/file/")
    arquivo = crm.drive.arquivos[0]
    assert arquivo["name"].endswith("procuracao.pdf")
    assert arquivo["pasta_id"] == crm.contato("5511999998888")["pasta_id"]
    assert arquivo["bytes"] == b"%PDF-1.4"


def test_arquivo_recebe_carimbo_de_data(crm: CRM) -> None:
    crm.salvar_arquivo("5511999998888", "João", "doc.pdf", b"x")
    # Prefixo "AAAA-MM-DD HH-MM ".
    assert crm.drive.arquivos[0]["name"][:4].isdigit()


# --------------------------------------------------------------- busca


def test_buscar_por_nome_e_por_numero(crm: CRM) -> None:
    crm.garantir_contato("5511999998888", "João Silva")
    crm.garantir_contato("5511777776666", "Maria Souza")

    assert [a["numero"] for a in crm.buscar_por_nome("silva")] == ["5511999998888"]
    assert [a["numero"] for a in crm.buscar_por_nome("7777")] == ["5511777776666"]
    assert crm.buscar_por_nome("ninguem") == []
    assert crm.buscar_por_nome("") == []


def test_resumo_contato_devolve_dicionario(crm: CRM) -> None:
    crm.garantir_contato("5511999998888", "João Silva")
    ficha = crm.resumo_contato("5511999998888")
    assert ficha is not None
    assert ficha["Numero"] == "5511999998888"
    assert ficha["Nome"] == "João Silva"
    assert ficha["Pasta no Drive"].startswith("https://")
    assert crm.resumo_contato("5500000000000") is None


# --------------------------------------------------------------- integração


@pytest.fixture()
def ambiente_crm(tmp_path: Path):
    settings = dataclasses.replace(fazer_settings(tmp_path), max_chars_mensagem=10_000)
    evo, gm = FakeEvolution(), FakeGmail()
    crm = CRM(FakeSheets(), FakeDrive(), "planilha-1", "raiz-1")
    roteador = Roteador(settings, evo, gm, Store(tmp_path / "s.json"), crm=crm)
    return roteador, evo, gm, crm


def _evento(texto: str, numero: str = "5511999998888", **extra: Any) -> dict:
    key = {"remoteJid": f"{numero}@s.whatsapp.net", "fromMe": extra.pop("from_me", False)}
    key["id"] = extra.pop("message_id", "X1")
    return {
        "event": "messages.upsert",
        "data": {
            "key": key,
            "pushName": extra.pop("push_name", "João Silva"),
            "message": extra.pop("message", {"conversation": texto}),
        },
    }


def test_desconhecido_e_registrado_mas_nao_recebe_resposta(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm
    roteador.processar_evento(_evento("bom dia, preciso de um advogado", numero="5511000001111"))

    assert evo.enviados == []  # silêncio para quem está fora da whitelist
    assert crm.contato("5511000001111") is not None
    assert crm.sheets.abas[ABA_INTERACOES][1][5] == "bom dia, preciso de um advogado"
    assert [p["name"] for p in crm.drive.pastas.values()] == ["5511000001111 - João Silva"]


def test_mensagem_autorizada_e_registrada_e_respondida(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm
    roteador.processar_evento(_evento("/ajuda"))

    assert "/emails" in evo.enviados[0][1]
    assert crm.sheets.abas[ABA_INTERACOES][1][5] == "/ajuda"


def test_eco_da_propria_resposta_nao_e_registrado(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm
    roteador._enviados.append("ECO-1")

    roteador.processar_evento(
        _evento("resposta do bot", from_me=True, message_id="ECO-1")
    )
    assert len(crm.sheets.abas[ABA_INTERACOES]) == 1  # só o cabeçalho


def test_mensagem_propria_manual_entra_como_enviada(ambiente_crm) -> None:
    roteador, _, _, crm = ambiente_crm
    roteador.processar_evento(
        _evento("respondi pelo celular", from_me=True, message_id="MANUAL-1")
    )
    assert crm.sheets.abas[ABA_INTERACOES][1][3] == "enviada"


def test_grupo_nao_entra_no_crm(ambiente_crm) -> None:
    roteador, _, _, crm = ambiente_crm
    evento = _evento("mensagem de grupo")
    evento["data"]["key"]["remoteJid"] = "12345@g.us"
    roteador.processar_evento(evento)
    assert len(crm.sheets.abas[ABA_INTERACOES]) == 1


def test_documento_recebido_vai_para_o_drive(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm
    evo.midia = {
        "base64": base64.b64encode(b"%PDF conteudo").decode(),
        "mimetype": "application/pdf",
        "fileName": "contrato.pdf",
    }
    roteador.processar_evento(
        _evento(
            "",
            numero="5511000001111",
            message={"documentMessage": {"fileName": "contrato.pdf"}},
        )
    )
    arquivo = crm.drive.arquivos[0]
    assert arquivo["name"].endswith("contrato.pdf")
    assert arquivo["bytes"] == b"%PDF conteudo"
    assert crm.sheets.abas[ABA_INTERACOES][1][6].startswith("https://")
    assert crm.sheets.abas[ABA_INTERACOES][1][4] == "documento"


def test_midia_baixada_uma_vez_so(ambiente_crm) -> None:
    """O arquivo serve ao CRM e ao anexo do e-mail sem dois downloads."""
    roteador, evo, gm, crm = ambiente_crm
    evo.midia = {
        "base64": base64.b64encode(b"conteudo").decode(),
        "mimetype": "application/pdf",
        "fileName": "procuracao.pdf",
    }
    chamadas = {"n": 0}
    original = evo.baixar_midia

    def contar(message):
        chamadas["n"] += 1
        return original(message)

    evo.baixar_midia = contar

    roteador.processar_evento(
        _evento(
            "",
            message={
                "documentMessage": {
                    "fileName": "procuracao.pdf",
                    "caption": "/enviar cliente@x.com | Procuração | Segue",
                }
            },
        )
    )
    assert chamadas["n"] == 1
    assert crm.drive.arquivos  # foi para o Drive
    assert gm.enviados[0]["anexos"][0][0] == "procuracao.pdf"  # e virou anexo


def test_falha_do_crm_nao_impede_o_comando(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm

    def explodir(*a: Any, **k: Any):
        raise RuntimeError("planilha fora do ar")

    crm.registrar = explodir
    roteador.processar_evento(_evento("/ajuda"))
    assert "/emails" in evo.enviados[0][1]


def test_comando_contato_mostra_ficha_e_pasta(ambiente_crm) -> None:
    roteador, evo, _, crm = ambiente_crm
    crm.registrar("5511000001111", "Maria Souza", "recebida", "texto", "preciso de ajuda")

    roteador.processar_evento(_evento("/contato Maria"))
    resposta = evo.enviados[-1][1]
    assert "Maria Souza" in resposta
    assert "5511000001111" in resposta
    assert "drive.google.com" in resposta
    assert "preciso de ajuda" in resposta


def test_comando_contato_sem_resultado(ambiente_crm) -> None:
    roteador, evo, _, _ = ambiente_crm
    roteador.processar_evento(_evento("/contato Ninguem"))
    assert "Nenhum contato" in evo.enviados[-1][1]


def test_comando_contato_exige_argumento(ambiente_crm) -> None:
    roteador, evo, _, _ = ambiente_crm
    roteador.processar_evento(_evento("/contato"))
    assert "Diga quem procurar" in evo.enviados[-1][1]
