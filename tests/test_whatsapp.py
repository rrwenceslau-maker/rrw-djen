"""Testes da ponte WhatsApp <-> Gmail (tudo offline, com dublês)."""

from __future__ import annotations

import base64
import dataclasses
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from whatsapp.config import Settings, normalizar_numero  # noqa: E402
from whatsapp.evolution import _fatiar  # noqa: E402
from whatsapp.gmail import _extrair_corpo_e_anexos, _html_para_texto  # noqa: E402
from whatsapp.crm import CRM  # noqa: E402
from whatsapp.handlers import Roteador, extrair_mensagem  # noqa: E402
from whatsapp.state import Store  # noqa: E402


# --------------------------------------------------------------- config


def fazer_settings(tmp_path: Path, autorizados: tuple[str, ...] = ("5511999998888",)) -> Settings:
    return Settings(
        evolution_url="https://evo.test",
        evolution_api_key="k",
        evolution_instance="i",
        webhook_token="t",
        numeros_autorizados=autorizados,
        google_client_id="cid",
        google_client_secret="cs",
        google_refresh_token="rt",
        gmail_poll_segundos=0,
        gmail_poll_query="is:unread",
        numero_notificacao="5511999998888",
        crm_planilha_id="planilha-1",
        crm_pasta_raiz_id="raiz-1",
        crm_salvar_midia=True,
        state_file=tmp_path / "state.json",
        max_chars_mensagem=100,
    )


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("5511999998888@s.whatsapp.net", "5511999998888"),
        ("+55 (11) 99999-8888", "5511999998888"),
        ("", ""),
    ],
)
def test_normalizar_numero(entrada: str, esperado: str) -> None:
    assert normalizar_numero(entrada) == esperado


def test_whitelist_e_fail_closed(tmp_path: Path) -> None:
    s = fazer_settings(tmp_path)
    assert s.autorizado("5511999998888@s.whatsapp.net")
    assert not s.autorizado("5511777776666")

    vazia = fazer_settings(tmp_path, autorizados=())
    assert not vazia.autorizado("5511999998888")


# --------------------------------------------------------------- webhook


def test_extrair_mensagem_texto_simples() -> None:
    msg = extrair_mensagem(
        {
            "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "A1"},
            "message": {"conversation": "/emails 3"},
        }
    )
    assert msg is not None
    assert msg.texto == "/emails 3"
    assert msg.numero == "5511999998888"
    assert not msg.de_grupo and not msg.tem_midia


def test_extrair_mensagem_texto_estendido_e_grupo() -> None:
    msg = extrair_mensagem(
        {
            "key": {"remoteJid": "12345@g.us", "fromMe": False, "id": "A2"},
            "message": {"extendedTextMessage": {"text": "/ajuda"}},
        }
    )
    assert msg is not None and msg.de_grupo and msg.texto == "/ajuda"


def test_extrair_mensagem_documento_com_legenda() -> None:
    msg = extrair_mensagem(
        {
            "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "A3"},
            "message": {
                "documentMessage": {"fileName": "peticao.pdf", "caption": "/enviar a@b.com | X | Y"}
            },
        }
    )
    assert msg is not None and msg.tem_midia
    assert msg.texto.startswith("/enviar")


def test_extrair_mensagem_sem_jid() -> None:
    assert extrair_mensagem({"message": {"conversation": "oi"}}) is None


# --------------------------------------------------------------- evolution


def test_fatiar_respeita_limite_e_prefere_quebra_de_linha() -> None:
    texto = "\n".join(f"linha {i} com algum conteudo" for i in range(20))
    partes = _fatiar(texto, 100)
    assert all(len(p) <= 100 for p in partes)
    assert "".join(p.replace("\n", "") for p in partes) == texto.replace("\n", "")


def test_fatiar_texto_curto_nao_quebra() -> None:
    assert _fatiar("oi", 100) == ["oi"]


# --------------------------------------------------------------- gmail


def _b64(texto: str) -> str:
    return base64.urlsafe_b64encode(texto.encode()).decode().rstrip("=")


def test_extrair_corpo_prefere_texto_plano_e_lista_anexos() -> None:
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {
                "mimeType": "multipart/alternative",
                "parts": [
                    {"mimeType": "text/plain", "body": {"data": _b64("corpo puro")}},
                    {"mimeType": "text/html", "body": {"data": _b64("<b>corpo rico</b>")}},
                ],
            },
            {
                "mimeType": "application/pdf",
                "filename": "contrato.pdf",
                "body": {"attachmentId": "att-1", "size": 2048},
            },
        ],
    }
    corpo, anexos = _extrair_corpo_e_anexos(payload)
    assert corpo == "corpo puro"
    assert anexos == [
        {
            "nome": "contrato.pdf",
            "mimetype": "application/pdf",
            "tamanho": 2048,
            "attachment_id": "att-1",
        }
    ]


def test_extrair_corpo_cai_para_html_quando_nao_ha_texto() -> None:
    payload = {"mimeType": "text/html", "body": {"data": _b64("<p>Ola<br>mundo</p>")}}
    corpo, anexos = _extrair_corpo_e_anexos(payload)
    assert corpo == "Ola\nmundo"
    assert anexos == []


def test_html_para_texto_remove_script_e_entidades() -> None:
    assert _html_para_texto("<style>x{}</style><p>A &amp; B</p>") == "A & B"


# --------------------------------------------------------------- state


def test_store_listagem_por_indice(tmp_path: Path) -> None:
    store = Store(tmp_path / "s.json")
    store.salvar_listagem("jid", ["id-a", "id-b"])
    assert store.id_por_indice("jid", 1) == "id-a"
    assert store.id_por_indice("jid", 2) == "id-b"
    assert store.id_por_indice("jid", 3) is None
    assert store.id_por_indice("outro", 1) is None


def test_store_persiste_em_disco(tmp_path: Path) -> None:
    caminho = tmp_path / "s.json"
    Store(caminho).salvar_listagem("jid", ["x"])
    assert Store(caminho).id_por_indice("jid", 1) == "x"


# --------------------------------------------------------------- dublês


class FakeEvolution:
    instance = "i"

    def __init__(self) -> None:
        self.enviados: list[tuple[str, str]] = []
        self.documentos: list[dict[str, Any]] = []
        self.midia: dict[str, Any] = {}

    def enviar_texto(self, numero: str, texto: str) -> dict:
        self.enviados.append((numero, texto))
        return {}

    def enviar_documento(self, numero, base64_conteudo, nome_arquivo, mimetype, legenda="") -> dict:
        self.documentos.append({"nome": nome_arquivo, "mimetype": mimetype})
        return {}

    def marcar_lida(self, *a: Any, **k: Any) -> None: ...

    def digitando(self, *a: Any, **k: Any) -> None: ...

    def estado_conexao(self) -> dict:
        return {"instance": {"state": "open"}}

    def baixar_midia(self, message: dict) -> dict:
        return self.midia


class FakeGmail:
    def __init__(self) -> None:
        self.mensagens = [
            {
                "id": "m1",
                "thread_id": "t1",
                "de": "Cliente <cliente@x.com>",
                "para": "eu@x.com",
                "assunto": "Contrato de honorários",
                "data": "27/08/2026 10:00",
                "resumo": "segue em anexo",
                "nao_lida": True,
                "labels": ["UNREAD"],
            }
        ]
        self.enviados: list[dict[str, Any]] = []
        self.respostas: list[dict[str, Any]] = []
        self.arquivados: list[str] = []

    def listar(self, query: str = "", limite: int = 5) -> list[dict[str, Any]]:
        return self.mensagens[:limite]

    def ler(self, msg_id: str) -> dict[str, Any]:
        base = dict(self.mensagens[0])
        base.update(
            {
                "corpo": "texto do e-mail",
                "cc": "",
                "message_id": "<abc@x>",
                "references": "",
                "anexos": [
                    {
                        "nome": "contrato.pdf",
                        "mimetype": "application/pdf",
                        "tamanho": 1024,
                        "attachment_id": "att-1",
                    }
                ],
            }
        )
        return base

    def baixar_anexo(self, msg_id: str, attachment_id: str) -> bytes:
        return b"%PDF-1.4 fake"

    def enviar(self, para, assunto, corpo, anexos=None, **kwargs: Any) -> dict:
        self.enviados.append(
            {"para": para, "assunto": assunto, "corpo": corpo, "anexos": anexos or []}
        )
        return {}

    def responder(self, msg_id, texto, anexos=None) -> dict:
        self.respostas.append({"id": msg_id, "texto": texto, "anexos": anexos or []})
        return {}

    def encaminhar(self, msg_id, para, comentario="") -> dict:
        self.enviados.append({"para": para, "assunto": "Fwd", "corpo": comentario, "anexos": []})
        return {}

    def marcar_lida(self, msg_id: str) -> None: ...

    def arquivar(self, msg_id: str) -> None:
        self.arquivados.append(msg_id)

    def perfil(self) -> dict:
        return {"emailAddress": "eu@x.com", "messagesTotal": 10}


@pytest.fixture()
def ambiente(tmp_path: Path):
    settings = dataclasses.replace(fazer_settings(tmp_path), max_chars_mensagem=10_000)
    evo, gm = FakeEvolution(), FakeGmail()
    roteador = Roteador(settings, evo, gm, Store(tmp_path / "s.json"))
    return roteador, evo, gm


def _evento(texto: str, extra_message: dict | None = None) -> dict:
    mensagem: dict[str, Any] = {"conversation": texto}
    if extra_message:
        mensagem = extra_message
    return {
        "event": "messages.upsert",
        "data": {
            "key": {"remoteJid": "5511999998888@s.whatsapp.net", "fromMe": False, "id": "X"},
            "message": mensagem,
        },
    }


# --------------------------------------------------------------- roteador


def test_numero_nao_autorizado_nao_recebe_resposta(ambiente) -> None:
    roteador, evo, _ = ambiente
    evento = _evento("/emails")
    evento["data"]["key"]["remoteJid"] = "5511000000000@s.whatsapp.net"
    roteador.processar_evento(evento)
    assert evo.enviados == []


def test_mensagem_propria_e_ignorada(ambiente) -> None:
    roteador, evo, _ = ambiente
    evento = _evento("/emails")
    evento["data"]["key"]["fromMe"] = True
    roteador.processar_evento(evento)
    assert evo.enviados == []


def test_evento_de_outro_tipo_e_ignorado(ambiente) -> None:
    roteador, evo, _ = ambiente
    evento = _evento("/emails")
    evento["event"] = "connection.update"
    roteador.processar_evento(evento)
    assert evo.enviados == []


def test_ajuda_lista_comandos(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/ajuda"))
    assert "/emails" in evo.enviados[0][1]


def test_comando_inexistente_orienta(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/xpto"))
    assert "não existe" in evo.enviados[0][1]


def test_texto_livre_sugere_ajuda(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("bom dia"))
    assert "/ajuda" in evo.enviados[0][1]


def test_emails_lista_e_ler_usa_o_indice(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/emails"))
    assert "Contrato de honorários" in evo.enviados[0][1]

    roteador.processar_evento(_evento("/ler 1"))
    assert "texto do e-mail" in evo.enviados[1][1]


def test_ler_sem_listagem_previa_avisa(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/ler 1"))
    assert "primeiro" in evo.enviados[0][1]


def test_responder_mantem_thread(ambiente) -> None:
    roteador, evo, gm = ambiente
    roteador.processar_evento(_evento("/emails"))
    roteador.processar_evento(_evento("/responder 1 segue minha manifestação"))
    assert gm.respostas == [{"id": "m1", "texto": "segue minha manifestação", "anexos": []}]


def test_enviar_valida_formato(ambiente) -> None:
    roteador, evo, gm = ambiente
    roteador.processar_evento(_evento("/enviar so-o-endereco@x.com"))
    assert "Formato" in evo.enviados[0][1]
    assert gm.enviados == []


def test_enviar_valida_endereco(ambiente) -> None:
    roteador, evo, gm = ambiente
    roteador.processar_evento(_evento("/enviar naoehemail | A | B"))
    assert "não parece um e-mail válido" in evo.enviados[0][1]
    assert gm.enviados == []


def test_enviar_com_corpo_contendo_barra_vertical(ambiente) -> None:
    roteador, evo, gm = ambiente
    roteador.processar_evento(_evento("/enviar a@b.com | Assunto | linha1 | linha2"))
    assert gm.enviados[0]["para"] == "a@b.com"
    assert gm.enviados[0]["corpo"] == "linha1 | linha2"


def test_anexos_vao_como_documento_no_whatsapp(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/emails"))
    roteador.processar_evento(_evento("/anexos 1"))
    assert evo.documentos == [{"nome": "contrato.pdf", "mimetype": "application/pdf"}]


def test_documento_do_whatsapp_vira_anexo_do_email(ambiente) -> None:
    roteador, evo, gm = ambiente
    evo.midia = {
        "base64": base64.b64encode(b"conteudo").decode(),
        "mimetype": "application/pdf; charset=binary",
        "fileName": "procuracao.pdf",
    }
    roteador.processar_evento(
        _evento(
            "",
            extra_message={
                "documentMessage": {
                    "fileName": "procuracao.pdf",
                    "caption": "/enviar cliente@x.com | Procuração | Segue anexo",
                }
            },
        )
    )
    assert gm.enviados[0]["anexos"] == [("procuracao.pdf", "application/pdf", b"conteudo")]


def test_arquivar(ambiente) -> None:
    roteador, evo, gm = ambiente
    roteador.processar_evento(_evento("/emails"))
    roteador.processar_evento(_evento("/arquivar 1"))
    assert gm.arquivados == ["m1"]


def test_status_reune_evolution_e_gmail(ambiente) -> None:
    roteador, evo, _ = ambiente
    roteador.processar_evento(_evento("/status"))
    resposta = evo.enviados[0][1]
    assert "open" in resposta and "eu@x.com" in resposta
