"""Roteamento das mensagens do WhatsApp: registro no CRM e comandos do Gmail.

Duas responsabilidades com públicos diferentes:

- *Registro no CRM*: vale para todo mundo. Qualquer número que escreva vira
  contato, ganha pasta no Drive e tem a mensagem gravada na planilha.
- *Comandos*: só para os números da whitelist. Quem não está nela é registrado
  em silêncio, sem receber resposta.
"""

from __future__ import annotations

import base64
import logging
import re
from collections import deque
from dataclasses import dataclass, field
from email.utils import parseaddr
from typing import Any, Callable

from .config import Settings, normalizar_numero
from .crm import CRM, CRMError
from .drive import DriveError
from .evolution import EvolutionClient, EvolutionError
from .gmail import GmailClient, GmailError
from .google_oauth import GoogleAuthError
from .sheets import SheetsError
from .state import Store

log = logging.getLogger(__name__)

AJUDA = """*Assistente Gmail no WhatsApp*

📥 *Ler*
`/emails` — últimos não lidos (padrão 5, ex.: `/emails 10`)
`/buscar <consulta>` — sintaxe do Gmail
  ex.: `/buscar from:cliente@x.com has:attachment`
`/ler <n>` — abre o e-mail n da última lista
`/anexos <n>` — manda os anexos aqui no WhatsApp

✍️ *Escrever*
`/responder <n> <texto>` — responde na mesma thread
`/enviar destino@x.com | Assunto | Corpo`
`/encaminhar <n> destino@x.com | comentário`

📦 *Organizar*
`/lida <n>` — marca como lida
`/arquivar <n>` — tira da caixa de entrada

👤 *CRM*
`/contato <nome ou número>` — ficha, pasta no Drive e últimas interações

ℹ️ `/status` — conexão, conta e CRM

_Dica: mande um documento com a legenda `/enviar ...` ou `/responder <n> ...` para ir como anexo._"""


@dataclass
class Mensagem:
    """Uma mensagem recebida, já normalizada a partir do webhook."""

    jid: str
    numero: str
    message_id: str
    texto: str
    from_me: bool
    de_grupo: bool
    nome: str = ""          # pushName: como a pessoa aparece no WhatsApp
    tipo: str = "texto"
    tem_midia: bool = False
    bruto: dict[str, Any] = field(default_factory=dict)
    midia: dict[str, Any] | None = None  # preenchido sob demanda, uma vez só


def extrair_mensagem(data: dict[str, Any]) -> Mensagem | None:
    """Converte o objeto `data` de um evento `messages.upsert` em `Mensagem`.

    A Evolution entrega o texto em campos diferentes conforme o tipo
    (`conversation`, `extendedTextMessage`, legenda de mídia...).
    """
    if not isinstance(data, dict):
        return None
    key = data.get("key") or {}
    jid = key.get("remoteJid") or ""
    if not jid:
        return None

    conteudo = data.get("message") or {}
    texto = (
        conteudo.get("conversation")
        or (conteudo.get("extendedTextMessage") or {}).get("text")
        or (conteudo.get("documentMessage") or {}).get("caption")
        or (conteudo.get("imageMessage") or {}).get("caption")
        or (conteudo.get("videoMessage") or {}).get("caption")
        or (conteudo.get("documentWithCaptionMessage") or {})
        .get("message", {})
        .get("documentMessage", {})
        .get("caption")
        or ""
    )
    tem_midia = any(
        k in conteudo
        for k in (
            "documentMessage",
            "imageMessage",
            "videoMessage",
            "audioMessage",
            "documentWithCaptionMessage",
        )
    )
    return Mensagem(
        jid=jid,
        numero=normalizar_numero(jid),
        message_id=key.get("id") or "",
        texto=(texto or "").strip(),
        from_me=bool(key.get("fromMe")),
        de_grupo=jid.endswith("@g.us"),
        nome=(data.get("pushName") or "").strip(),
        tipo=_tipo_da_mensagem(conteudo),
        tem_midia=tem_midia,
        bruto=data,
    )


TIPOS = {
    "conversation": "texto",
    "extendedTextMessage": "texto",
    "documentMessage": "documento",
    "documentWithCaptionMessage": "documento",
    "imageMessage": "imagem",
    "videoMessage": "video",
    "audioMessage": "audio",
    "stickerMessage": "figurinha",
    "contactMessage": "contato",
    "locationMessage": "localizacao",
}


def _tipo_da_mensagem(conteudo: dict[str, Any]) -> str:
    for chave, rotulo in TIPOS.items():
        if chave in conteudo:
            return rotulo
    return "outro"


class Roteador:
    def __init__(
        self,
        settings: Settings,
        evolution: EvolutionClient,
        gmail: GmailClient,
        store: Store,
        crm: CRM | None = None,
    ) -> None:
        self.settings = settings
        self.evolution = evolution
        self.gmail = gmail
        self.store = store
        self.crm = crm
        # Ids das mensagens que nós mesmos enviamos, para não registrar o eco
        # que a Evolution devolve como `fromMe`.
        self._enviados: deque[str] = deque(maxlen=200)
        self.comandos: dict[str, Callable[[Mensagem, str], str]] = {
            "ajuda": self._cmd_ajuda,
            "help": self._cmd_ajuda,
            "status": self._cmd_status,
            "emails": self._cmd_emails,
            "email": self._cmd_emails,
            "buscar": self._cmd_buscar,
            "ler": self._cmd_ler,
            "anexos": self._cmd_anexos,
            "responder": self._cmd_responder,
            "enviar": self._cmd_enviar,
            "encaminhar": self._cmd_encaminhar,
            "lida": self._cmd_lida,
            "arquivar": self._cmd_arquivar,
            "contato": self._cmd_contato,
        }

    # --- entrada ---

    def processar_evento(self, payload: dict[str, Any]) -> None:
        """Ponto de entrada do webhook. Nunca levanta exceção para fora."""
        evento = (payload.get("event") or "").replace("_", ".").lower()
        if evento != "messages.upsert":
            return

        data = payload.get("data")
        # A Evolution pode mandar uma lista de mensagens no mesmo evento.
        for item in data if isinstance(data, list) else [data]:
            try:
                self._processar_mensagem(item)
            except Exception:  # noqa: BLE001 - o webhook não pode quebrar
                log.exception("erro processando mensagem")

    def _processar_mensagem(self, data: Any) -> None:
        msg = extrair_mensagem(data or {})
        if msg is None or msg.de_grupo:
            return
        if msg.from_me and msg.message_id in self._enviados:
            return  # eco de uma resposta nossa

        # 1. CRM: registra todo mundo, inclusive quem nunca vai receber resposta.
        self._registrar_no_crm(msg)

        # 2. Comandos: apenas a whitelist, e nunca as próprias mensagens.
        if msg.from_me or not msg.texto:
            return
        if not self.settings.autorizado(msg.numero):
            log.info("registrado sem responder (fora da whitelist): %s", msg.numero)
            return

        if not msg.texto.startswith("/"):
            self._responder(msg, "Não entendi. Mande `/ajuda` para ver os comandos.")
            return

        comando, _, argumento = msg.texto[1:].partition(" ")
        handler = self.comandos.get(comando.strip().lower())
        if handler is None:
            self._responder(msg, f"Comando `/{comando}` não existe. Veja `/ajuda`.")
            return

        self.evolution.marcar_lida(msg.jid, msg.message_id)
        self.evolution.digitando(msg.numero)
        try:
            resposta = handler(msg, argumento.strip())
        except GoogleAuthError as exc:
            resposta = f"🔑 Problema de autenticação com o Google:\n{exc}"
        except GmailError as exc:
            resposta = f"📭 O Gmail recusou a operação:\n{exc}"
        except EvolutionError as exc:
            log.error("erro da Evolution: %s", exc)
            return
        except ValueError as exc:
            resposta = f"⚠️ {exc}"
        self._responder(msg, resposta)

    def _responder(self, msg: Mensagem, texto: str) -> None:
        try:
            resposta = self.evolution.enviar_texto(msg.numero, texto)
        except EvolutionError as exc:
            log.error("não consegui responder %s: %s", msg.numero, exc)
            return
        enviado_id = ((resposta or {}).get("key") or {}).get("id")
        if enviado_id:
            self._enviados.append(enviado_id)

    # --- CRM ---

    def _registrar_no_crm(self, msg: Mensagem) -> None:
        """Grava a mensagem na planilha e o arquivo na pasta do atendimento.

        Falha aqui nunca interrompe o atendimento: no pior caso perdemos o
        registro daquela mensagem, mas o comando do usuário continua valendo.
        """
        if self.crm is None:
            return
        try:
            arquivo_url = ""
            if msg.tem_midia and self.settings.crm_salvar_midia:
                arquivo_url = self._arquivar_midia(msg)
            self.crm.registrar(
                numero=msg.numero,
                nome=msg.nome,
                direcao="enviada" if msg.from_me else "recebida",
                tipo=msg.tipo,
                texto=msg.texto,
                arquivo_url=arquivo_url,
            )
        except (CRMError, SheetsError, DriveError, GoogleAuthError) as exc:
            log.error("CRM: não registrei a mensagem de %s: %s", msg.numero, exc)
        except Exception:  # noqa: BLE001 - registro é acessório, não pode derrubar
            log.exception("CRM: erro inesperado registrando %s", msg.numero)

    def _arquivar_midia(self, msg: Mensagem) -> str:
        """Sobe o arquivo recebido para a pasta do contato e devolve o link."""
        midia = self._obter_midia(msg)
        if not midia:
            return ""
        nome = midia.get("fileName") or f"{msg.tipo}-{msg.message_id[:8]}"
        assert self.crm is not None
        return self.crm.salvar_arquivo(
            numero=msg.numero,
            nome_contato=msg.nome,
            nome_arquivo=nome,
            conteudo=midia["conteudo"],
            mimetype=midia.get("mimetype", ""),
        )

    def _obter_midia(self, msg: Mensagem) -> dict[str, Any] | None:
        """Baixa a mídia da Evolution uma única vez por mensagem.

        O CRM arquiva no Drive e o `/enviar` pode anexar ao e-mail — sem cache
        seriam dois downloads do mesmo arquivo.
        """
        if msg.midia is not None:
            return msg.midia or None
        try:
            bruta = self.evolution.baixar_midia(msg.bruto)
        except EvolutionError as exc:
            log.warning("não consegui baixar a mídia de %s: %s", msg.numero, exc)
            msg.midia = {}
            return None
        b64 = bruta.get("base64") or ""
        if not b64:
            msg.midia = {}
            return None
        msg.midia = {
            "conteudo": base64.b64decode(b64),
            "mimetype": (bruta.get("mimetype") or "application/octet-stream").split(";")[0].strip(),
            "fileName": bruta.get("fileName") or _nome_da_midia(msg),
        }
        return msg.midia

    # --- comandos ---

    def _cmd_ajuda(self, msg: Mensagem, arg: str) -> str:
        return AJUDA

    def _cmd_status(self, msg: Mensagem, arg: str) -> str:
        linhas = ["*Status do serviço*"]
        try:
            estado = self.evolution.estado_conexao()
            situacao = (estado.get("instance") or {}).get("state") or estado.get("state") or "?"
            linhas.append(f"📱 Instância `{self.evolution.instance}`: {situacao}")
        except EvolutionError as exc:
            linhas.append(f"📱 Instância: erro — {exc}")
        try:
            perfil = self.gmail.perfil()
            linhas.append(f"📧 Conta: {perfil.get('emailAddress', '?')}")
            linhas.append(f"✉️ Total de mensagens: {perfil.get('messagesTotal', '?')}")
        except (GmailError, GoogleAuthError) as exc:
            linhas.append(f"📧 Gmail: erro — {exc}")

        if self.crm is None:
            linhas.append("👤 CRM: desativado")
        else:
            try:
                linhas.append(f"👤 CRM: {self.crm.total_contatos()} contato(s)")
                linhas.append(f"📊 Planilha: {self.crm.link_planilha()}")
            except (SheetsError, GoogleAuthError) as exc:
                linhas.append(f"👤 CRM: erro — {exc}")
        return "\n".join(linhas)

    def _cmd_emails(self, msg: Mensagem, arg: str) -> str:
        limite = _inteiro(arg, padrao=5)
        return self._listar(msg, "is:unread in:inbox", limite, titulo="Não lidos")

    def _cmd_buscar(self, msg: Mensagem, arg: str) -> str:
        if not arg:
            raise ValueError("Diga o que buscar. Ex.: `/buscar from:cliente@x.com`")
        return self._listar(msg, arg, limite=10, titulo=f"Busca: {arg}")

    def _listar(self, msg: Mensagem, query: str, limite: int, titulo: str) -> str:
        resultados = self.gmail.listar(query=query, limite=limite)
        if not resultados:
            self.store.salvar_listagem(msg.jid, [])
            return f"📭 Nada encontrado para _{query}_."

        self.store.salvar_listagem(msg.jid, [r["id"] for r in resultados])
        linhas = [f"📥 *{titulo}* — {len(resultados)} resultado(s)\n"]
        for i, r in enumerate(resultados, start=1):
            marcador = "🔵" if r["nao_lida"] else "⚪"
            linhas.append(
                f"{marcador} *{i}.* {_remetente(r['de'])}\n"
                f"_{_truncar(r['assunto'], 70)}_\n"
                f"{r['data']} · {_truncar(r['resumo'], 110)}\n"
            )
        linhas.append("_`/ler n` · `/responder n <texto>` · `/anexos n`_")
        return "\n".join(linhas)

    def _cmd_ler(self, msg: Mensagem, arg: str) -> str:
        email = self.gmail.ler(self._resolver_id(msg, arg))
        anexos = email["anexos"]
        cabecalho = (
            f"✉️ *{email['assunto']}*\n"
            f"*De:* {email['de']}\n"
            f"*Para:* {email['para']}\n"
            f"*Data:* {email['data']}\n"
        )
        if anexos:
            nomes = ", ".join(f"{a['nome']} ({_tamanho(a['tamanho'])})" for a in anexos)
            cabecalho += f"*Anexos:* {nomes}\n"
        return f"{cabecalho}\n{'─' * 20}\n{email['corpo']}"

    def _cmd_anexos(self, msg: Mensagem, arg: str) -> str:
        msg_id = self._resolver_id(msg, arg)
        email = self.gmail.ler(msg_id)
        anexos = [a for a in email["anexos"] if a.get("attachment_id")]
        if not anexos:
            return "📎 Esse e-mail não tem anexos."
        for anexo in anexos:
            conteudo = self.gmail.baixar_anexo(msg_id, anexo["attachment_id"])
            self.evolution.enviar_documento(
                numero=msg.numero,
                base64_conteudo=base64.b64encode(conteudo).decode("ascii"),
                nome_arquivo=anexo["nome"],
                mimetype=anexo["mimetype"],
                legenda=_truncar(email["assunto"], 60),
            )
        return f"📎 {len(anexos)} anexo(s) enviado(s)."

    def _cmd_responder(self, msg: Mensagem, arg: str) -> str:
        indice, _, texto = arg.partition(" ")
        texto = texto.strip()
        if not texto:
            raise ValueError("Formato: `/responder <n> <texto da resposta>`")
        msg_id = self._resolver_id(msg, indice)
        anexos = self._anexos_da_mensagem(msg)
        self.gmail.responder(msg_id, texto, anexos=anexos or None)
        extra = f" com {len(anexos)} anexo(s)" if anexos else ""
        return f"✅ Resposta enviada{extra}."

    def _cmd_enviar(self, msg: Mensagem, arg: str) -> str:
        # maxsplit=2: o corpo pode conter "|" à vontade.
        partes = arg.split("|", 2)
        if len(partes) < 3 or not partes[0].strip():
            raise ValueError("Formato: `/enviar destino@x.com | Assunto | Corpo`")
        destino, assunto, corpo = (p.strip() for p in partes)
        if not _email_valido(destino):
            raise ValueError(f"`{destino}` não parece um e-mail válido.")
        anexos = self._anexos_da_mensagem(msg)
        self.gmail.enviar(destino, assunto, corpo, anexos=anexos or None)
        extra = f" com {len(anexos)} anexo(s)" if anexos else ""
        return f"✅ E-mail enviado para {destino}{extra}."

    def _cmd_encaminhar(self, msg: Mensagem, arg: str) -> str:
        indice, _, resto = arg.partition(" ")
        destino, _, comentario = resto.partition("|")
        destino = destino.strip()
        if not _email_valido(destino):
            raise ValueError("Formato: `/encaminhar <n> destino@x.com | comentário`")
        msg_id = self._resolver_id(msg, indice)
        self.gmail.encaminhar(msg_id, destino, comentario.strip())
        return f"✅ Encaminhado para {destino}."

    def _cmd_lida(self, msg: Mensagem, arg: str) -> str:
        self.gmail.marcar_lida(self._resolver_id(msg, arg))
        return "✅ Marcado como lido."

    def _cmd_arquivar(self, msg: Mensagem, arg: str) -> str:
        self.gmail.arquivar(self._resolver_id(msg, arg))
        return "📦 Arquivado (saiu da caixa de entrada)."

    def _cmd_contato(self, msg: Mensagem, arg: str) -> str:
        if self.crm is None:
            return "👤 O CRM não está configurado neste serviço."
        if not arg:
            raise ValueError("Diga quem procurar. Ex.: `/contato João` ou `/contato 5511999998888`")

        numero = normalizar_numero(arg)
        achados = (
            [{"numero": numero}] if self.crm.contato(numero) else self.crm.buscar_por_nome(arg)
        )
        if not achados:
            return f"👤 Nenhum contato com _{arg}_."
        if len(achados) > 1:
            linhas = [f"👤 *{len(achados)} contatos* para _{arg}_:\n"]
            linhas += [
                f"*{i}.* {a.get('nome') or '(sem nome)'} — `{a['numero']}`"
                for i, a in enumerate(achados, start=1)
            ]
            linhas.append("\n_Repita com o número para ver a ficha._")
            return "\n".join(linhas)

        alvo = achados[0]["numero"]
        ficha = self.crm.resumo_contato(alvo)
        if not ficha:
            return f"👤 Contato `{alvo}` sem ficha na planilha."

        linhas = [
            f"👤 *{ficha.get('Nome') or '(sem nome)'}*",
            f"📱 `{ficha.get('Numero')}`",
            f"🗓️ Primeiro contato: {ficha.get('Primeiro contato')}",
            f"🕐 Último: {ficha.get('Ultimo contato')}",
            f"💬 Mensagens: {ficha.get('Mensagens')}",
            f"🏷️ Status: {ficha.get('Status') or '—'}",
        ]
        if ficha.get("Observacoes"):
            linhas.append(f"📝 {ficha['Observacoes']}")
        if ficha.get("Pasta no Drive"):
            linhas.append(f"📁 {ficha['Pasta no Drive']}")

        historico = self.crm.historico(alvo, limite=5)
        if historico:
            linhas.append("\n*Últimas interações*")
            for bruto in historico:
                item = bruto + [""] * (7 - len(bruto))
                marcador = "▶️" if item[3] == "enviada" else "◀️"
                resumo = _truncar(item[5] or f"({item[4]})", 70)
                linhas.append(f"{marcador} {item[0]} — {resumo}")
        return "\n".join(linhas)

    # --- apoio ---

    def _resolver_id(self, msg: Mensagem, arg: str) -> str:
        """Traduz o número que o usuário digitou no id do Gmail correspondente."""
        indice = _inteiro(arg, padrao=0)
        if indice <= 0:
            raise ValueError("Informe o número do e-mail. Ex.: `/ler 1`")
        msg_id = self.store.id_por_indice(msg.jid, indice)
        if not msg_id:
            raise ValueError(
                f"Não tenho o e-mail {indice} nesta conversa. "
                "Rode `/emails` ou `/buscar ...` primeiro."
            )
        return msg_id

    def _anexos_da_mensagem(self, msg: Mensagem) -> list[tuple[str, str, bytes]]:
        """Se a mensagem do WhatsApp trouxe mídia, reaproveita para virar anexo."""
        if not msg.tem_midia:
            return []
        midia = self._obter_midia(msg)
        if not midia:
            raise ValueError("Não consegui baixar o arquivo anexado no WhatsApp.")
        return [
            (
                midia.get("fileName") or "anexo",
                midia.get("mimetype", "application/octet-stream"),
                midia["conteudo"],
            )
        ]


def _nome_da_midia(msg: Mensagem) -> str:
    conteudo = msg.bruto.get("message") or {}
    doc = conteudo.get("documentMessage") or {}
    return doc.get("fileName") or ""


def _inteiro(valor: str, padrao: int) -> int:
    achado = re.search(r"\d+", valor or "")
    return int(achado.group()) if achado else padrao


def _remetente(bruto: str) -> str:
    nome, endereco = parseaddr(bruto)
    return nome or endereco or bruto or "(desconhecido)"


def _email_valido(valor: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor or ""))


def _truncar(texto: str, limite: int) -> str:
    texto = (texto or "").replace("\n", " ").strip()
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def _tamanho(bytes_: int) -> str:
    valor = float(bytes_ or 0)
    for unidade in ("B", "KB", "MB", "GB"):
        if valor < 1024 or unidade == "GB":
            return f"{valor:.0f} {unidade}" if unidade == "B" else f"{valor:.1f} {unidade}"
        valor /= 1024
    return f"{valor:.1f} GB"
