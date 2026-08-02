"""Orquestração do cálculo sucessório.

Ponto de entrada único: :func:`calcular`. Recebe família, acervo e as opções do
consultor; devolve o resultado completo com a memória de cálculo e as críticas
automáticas.

Funciona nas duas modalidades sem bifurcar a lógica: se o autor da herança não
tem data de óbito, o cálculo é de **planejamento em vida** (cenário hipotético);
se tem, é **inventário**.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

from pps.core.money import Dinheiro
from pps.core.trace import Resultado, Trace
from pps.models.enums import ClasseSucessoria, Severidade, TituloSucessorio
from pps.models.familia import Familia
from pps.models.patrimonio import Acervo
from pps.sucessorio.legitima import compor_acervo, parcela_particular_da_heranca
from pps.sucessorio.opcoes import OpcoesSucessorias
from pps.sucessorio.resultado import (
    Alerta,
    Chamado,
    ComposicaoAcervo,
    Quinhao,
    ResultadoSucessorio,
    Vocacao,
)
from pps.sucessorio.vocacao import calcular_vocacao

TOLERANCIA_CENTAVOS = Dinheiro("0.05")
"""Margem para o centavo distribuído pelo rateio do maior resto."""

TITULOS_NECESSARIOS = {
    TituloSucessorio.DESCENDENTE,
    TituloSucessorio.DESCENDENTE_POR_REPRESENTACAO,
    TituloSucessorio.ASCENDENTE,
    TituloSucessorio.CONJUGE_CONCORRENTE,
    TituloSucessorio.CONJUGE_EXCLUSIVO,
}


def _doacoes_por_donatario(
    familia: Familia, acervo: Acervo, opcoes: OpcoesSucessorias
) -> dict[str, Dinheiro]:
    """Doações sujeitas a colação, agrupadas por donatário."""
    conjuge = familia.conjuge_sobrevivente()
    por_pessoa: dict[str, Dinheiro] = {}
    for doacao in acervo.doacoes:
        if doacao.dispensada_de_colacao:
            continue
        if (
            conjuge is not None
            and doacao.donatario_id == conjuge.id
            and not opcoes.conjuge_colaciona
        ):
            continue
        valor = doacao.valor_para_colacao(opcoes.base_colacao)
        atual = por_pessoa.get(doacao.donatario_id, Dinheiro.zero())
        por_pessoa[doacao.donatario_id] = atual + valor
    return por_pessoa


def _legados_por_beneficiario(
    acervo: Acervo, composicao: ComposicaoAcervo
) -> dict[str, Dinheiro]:
    """Legados após eventual redução proporcional (art. 1.967)."""
    total = acervo.total_legados()
    if total.centavos == 0:
        return {}

    if composicao.legados_reduzidos.centavos == 0:
        fatias = [legado.valor for legado in acervo.legados]
    else:
        pesos = [Fraction(legado.valor.centavos) for legado in acervo.legados]
        fatias = composicao.legados_validos.ratear(pesos)

    por_pessoa: dict[str, Dinheiro] = {}
    for legado, valor in zip(acervo.legados, fatias):
        atual = por_pessoa.get(legado.beneficiario_id, Dinheiro.zero())
        por_pessoa[legado.beneficiario_id] = atual + valor
    return por_pessoa


def _montar_quinhoes(
    familia: Familia,
    acervo: Acervo,
    composicao: ComposicaoAcervo,
    vocacao: Vocacao,
    opcoes: OpcoesSucessorias,
    trace: Trace,
) -> tuple[list[Quinhao], list[Alerta]]:
    alertas: list[Alerta] = []
    colacoes = _doacoes_por_donatario(familia, acervo, opcoes)
    legados = _legados_por_beneficiario(acervo, composicao)
    conjuge = familia.conjuge_sobrevivente()

    # Consolida chamados repetidos antes de ratear, para que a soma feche.
    consolidado: dict[str, Chamado] = {}
    ordem: list[str] = []
    for chamado in vocacao.chamados:
        anterior = consolidado.get(chamado.pessoa_id)
        if anterior is None:
            consolidado[chamado.pessoa_id] = chamado
            ordem.append(chamado.pessoa_id)
        else:
            consolidado[chamado.pessoa_id] = replace(
                anterior, fracao=anterior.fracao + chamado.fracao
            )

    chamados = [consolidado[pid] for pid in ordem]
    brutos = (
        composicao.monte_partivel.ratear([c.fracao for c in chamados])
        if chamados
        else []
    )

    quinhoes: list[Quinhao] = []
    for chamado, bruto in zip(chamados, brutos):
        colacionado = colacoes.get(chamado.pessoa_id, Dinheiro.zero())
        a_receber = bruto - colacionado

        if a_receber < Dinheiro.zero():
            alertas.append(
                Alerta(
                    severidade=Severidade.VIOLACAO,
                    mensagem=(
                        f"{chamado.nome} recebeu em vida {colacionado.formatado()}, "
                        f"acima do seu quinhão de {bruto.formatado()}. O excedente de "
                        f"{abs(a_receber).formatado()} deve ser reposto ao monte."
                    ),
                    fundamento="CC, art. 2.003, parágrafo único, e art. 2.007",
                    pessoa_id=chamado.pessoa_id,
                )
            )
            a_receber = Dinheiro.zero()

        quinhoes.append(
            Quinhao(
                pessoa_id=chamado.pessoa_id,
                nome=chamado.nome,
                titulo=chamado.titulo,
                fracao_heranca=chamado.fracao,
                quinhao_bruto=bruto,
                doacoes_colacionadas=colacionado,
                legados=legados.pop(chamado.pessoa_id, Dinheiro.zero()),
                meacao=(
                    composicao.meacao
                    if conjuge is not None and chamado.pessoa_id == conjuge.id
                    else Dinheiro.zero()
                ),
                a_receber=a_receber,
            )
        )

    # Legatários que não são herdeiros.
    for pessoa_id, valor in legados.items():
        nome = (
            familia.pessoa(pessoa_id).nome
            if pessoa_id in familia.pessoas
            else pessoa_id
        )
        quinhoes.append(
            Quinhao(
                pessoa_id=pessoa_id,
                nome=nome,
                titulo=TituloSucessorio.LEGATARIO,
                fracao_heranca=Fraction(0),
                quinhao_bruto=Dinheiro.zero(),
                legados=valor,
                a_receber=Dinheiro.zero(),
            )
        )

    # Cônjuge que só meia (não concorre) precisa aparecer no quadro.
    if conjuge is not None and composicao.meacao.centavos > 0:
        if not any(q.pessoa_id == conjuge.id for q in quinhoes):
            quinhoes.append(
                Quinhao(
                    pessoa_id=conjuge.id,
                    nome=conjuge.nome,
                    titulo=TituloSucessorio.MEACAO,
                    fracao_heranca=Fraction(0),
                    quinhao_bruto=Dinheiro.zero(),
                    meacao=composicao.meacao,
                    a_receber=Dinheiro.zero(),
                )
            )

    trace.registrar(
        f"Quinhões individuais apurados para {len(quinhoes)} beneficiário(s)",
        fundamento="CC, art. 2.017",
        formula="monte_partível × fração, com rateio de centavos pelo maior resto",
        resultado=composicao.monte_partivel.formatado(),
    )
    return quinhoes, alertas


def _criticar_legitima(
    composicao: ComposicaoAcervo, quinhoes: list[Quinhao]
) -> list[Alerta]:
    """Verifica se algum herdeiro necessário teve a legítima invadida."""
    alertas: list[Alerta] = []
    if composicao.legitima.centavos == 0:
        return alertas

    for q in quinhoes:
        if q.titulo not in TITULOS_NECESSARIOS:
            continue
        devido = composicao.legitima * q.fracao_heranca
        recebido = q.a_receber + q.doacoes_colacionadas
        # Tolerância absorve o centavo de rateio; não mascara invasão real.
        if recebido + TOLERANCIA_CENTAVOS < devido:
            alertas.append(
                Alerta(
                    severidade=Severidade.VIOLACAO,
                    mensagem=(
                        f"Legítima de {q.nome} invadida: devido "
                        f"{devido.formatado()}, atribuído {recebido.formatado()} "
                        f"(diferença de {(devido - recebido).formatado()})."
                    ),
                    fundamento="CC, arts. 1.846 e 1.789",
                    pessoa_id=q.pessoa_id,
                )
            )
    return alertas


def calcular(
    familia: Familia,
    acervo: Acervo,
    opcoes: OpcoesSucessorias | None = None,
) -> Resultado[ResultadoSucessorio]:
    """Calcula a sucessão completa, com memória de cálculo e críticas."""
    opcoes = opcoes or OpcoesSucessorias()
    trace = Trace()

    modo = "planejamento_em_vida" if familia.planejamento_em_vida else "inventario"
    trace.registrar(
        (
            "Modalidade: planejamento em vida — cenário hipotético, calculado "
            "como se a sucessão se abrisse hoje"
            if modo == "planejamento_em_vida"
            else "Modalidade: inventário — sucessão aberta com o óbito do autor"
        ),
        fundamento="CC, art. 1.784 (saisine)",
        resultado=modo,
    )

    composicao = compor_acervo(familia, acervo, opcoes, trace)
    particular = parcela_particular_da_heranca(acervo)
    vocacao = calcular_vocacao(
        familia, composicao.heranca, particular, opcoes, trace
    )

    quinhoes, alertas = _montar_quinhoes(
        familia, acervo, composicao, vocacao, opcoes, trace
    )
    alertas.extend(_criticar_legitima(composicao, quinhoes))

    if composicao.legados_reduzidos.centavos > 0:
        alertas.append(
            Alerta(
                severidade=Severidade.ATENCAO,
                mensagem=(
                    "Os legados excederam a parte disponível e foram reduzidos "
                    f"em {composicao.legados_reduzidos.formatado()}."
                ),
                fundamento="CC, art. 1.967",
            )
        )

    if composicao.doacoes_dispensadas > composicao.disponivel:
        excesso = composicao.doacoes_dispensadas - composicao.disponivel
        alertas.append(
            Alerta(
                severidade=Severidade.VIOLACAO,
                mensagem=(
                    "Doações dispensadas de colação excedem a parte disponível em "
                    f"{excesso.formatado()} — doação inoficiosa, sujeita a redução."
                ),
                fundamento="CC, arts. 549 e 2.007",
            )
        )

    if vocacao.classe is ClasseSucessoria.VACANTE:
        alertas.append(
            Alerta(
                severidade=Severidade.ATENCAO,
                mensagem="Não foram identificados herdeiros nas quatro classes.",
                fundamento="CC, arts. 1.819 e 1.844",
            )
        )

    if modo == "planejamento_em_vida":
        alertas.append(
            Alerta(
                severidade=Severidade.INFO,
                mensagem=(
                    "Cenário hipotético de planejamento. A composição familiar e "
                    "patrimonial na abertura real da sucessão pode ser outra."
                ),
                fundamento="CC, art. 426 (vedação ao pacto sucessório)",
            )
        )

    resultado = ResultadoSucessorio(
        modo=modo,
        composicao=composicao,
        vocacao=vocacao,
        quinhoes=quinhoes,
        alertas=alertas,
        opcoes_adotadas=opcoes.descricao(),
    )
    return trace.concluir(resultado)
