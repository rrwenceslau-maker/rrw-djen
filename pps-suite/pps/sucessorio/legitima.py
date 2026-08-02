"""Acervo líquido, colação, legítima e disponível (arts. 1.846, 1.847 e 2.002+).

A sequência importa e é justamente a que se erra na planilha:

    bens − dívidas − funeral            = acervo líquido
    acervo líquido − meação             = herança
    herança + doações                   = base de cálculo da legítima
    base × 1/2                          = legítima  |  base × 1/2 = disponível
    disponível − doações dispensadas    = espaço para legados
    herança − legados válidos + doações colacionáveis = monte partível
"""

from __future__ import annotations

from fractions import Fraction

from pps.core.money import Dinheiro
from pps.core.trace import Trace
from pps.models.enums import OrigemBem
from pps.models.familia import Familia
from pps.models.patrimonio import Acervo
from pps.sucessorio.meacao import calcular_meacao
from pps.sucessorio.opcoes import OpcoesSucessorias
from pps.sucessorio.resultado import ComposicaoAcervo

METADE = Fraction(1, 2)


def parcela_particular_da_heranca(acervo: Acervo) -> Dinheiro:
    """Bens particulares do autor, líquidos do rateio proporcional de dívidas.

    É o valor que define se há concorrência do cônjuge na comunhão parcial
    (art. 1.829, I, parte final) e sobre o que ela incide.
    """
    total = acervo.total_bens()
    if total.centavos == 0:
        return Dinheiro.zero()
    particulares = acervo.total_por_origem(OrigemBem.PARTICULAR)
    encargos = acervo.total_dividas() + acervo.despesas_funeral
    proporcao = particulares.proporcao_de(total)
    return particulares - encargos * proporcao


def compor_acervo(
    familia: Familia,
    acervo: Acervo,
    opcoes: OpcoesSucessorias,
    trace: Trace,
) -> ComposicaoAcervo:
    total_bens = acervo.total_bens()
    dividas = acervo.total_dividas()
    funeral = acervo.despesas_funeral
    acervo_liquido = total_bens - dividas - funeral

    trace.registrar(
        "Acervo líquido",
        fundamento="CC, art. 1.847",
        formula="bens − dívidas − despesas de funeral",
        valores={
            "bens": total_bens.formatado(),
            "dívidas": dividas.formatado(),
            "funeral": funeral.formatado(),
        },
        resultado=acervo_liquido.formatado(),
    )

    meacao = calcular_meacao(familia, acervo, opcoes, trace)
    heranca = acervo_liquido - meacao
    trace.registrar(
        "Herança — o que resta após separada a meação",
        fundamento="CC, art. 1.784",
        formula="acervo_líquido − meação",
        valores={"meação": meacao.formatado()},
        resultado=heranca.formatado(),
    )

    colacionaveis = Dinheiro.zero()
    dispensadas = Dinheiro.zero()
    for doacao in acervo.doacoes:
        valor = doacao.valor_para_colacao(opcoes.base_colacao)
        if doacao.dispensada_de_colacao:
            dispensadas = dispensadas + valor
        else:
            colacionaveis = colacionaveis + valor

    if acervo.doacoes:
        trace.registrar(
            f"Doações em vida computadas na base de cálculo "
            f"(critério: valor de {opcoes.base_colacao.value})",
            fundamento="CC, arts. 1.847 e 2.002 a 2.006",
            valores={
                "sujeitas a colação": colacionaveis.formatado(),
                "dispensadas de colação": dispensadas.formatado(),
            },
            resultado=(colacionaveis + dispensadas).formatado(),
        )

    base_legitima = heranca + colacionaveis + dispensadas
    legitima = base_legitima * METADE
    disponivel = base_legitima - legitima

    trace.registrar(
        "Legítima e parte disponível",
        fundamento="CC, arts. 1.846 e 1.847",
        formula="(herança + doações) × 1/2",
        valores={"base de cálculo": base_legitima.formatado()},
        resultado=f"legítima {legitima.formatado()} | disponível {disponivel.formatado()}",
    )

    espaco_legados = disponivel - dispensadas
    if espaco_legados < Dinheiro.zero():
        espaco_legados = Dinheiro.zero()

    total_legados = acervo.total_legados()
    if total_legados > espaco_legados:
        legados_validos = espaco_legados
        legados_reduzidos = total_legados - espaco_legados
        trace.registrar(
            "Legados excedem a parte disponível — redução proporcional",
            fundamento="CC, art. 1.967",
            formula="legado × espaço_disponível / total_dos_legados",
            valores={
                "total dos legados": total_legados.formatado(),
                "espaço disponível": espaco_legados.formatado(),
            },
            resultado=f"reduzidos em {legados_reduzidos.formatado()}",
        )
    else:
        legados_validos = total_legados
        legados_reduzidos = Dinheiro.zero()
        if total_legados.centavos > 0:
            trace.registrar(
                "Legados cabem integralmente na parte disponível",
                fundamento="CC, art. 1.967, a contrario sensu",
                resultado=legados_validos.formatado(),
            )

    monte_partivel = heranca - legados_validos + colacionaveis
    trace.registrar(
        "Monte partível entre os herdeiros",
        fundamento="CC, arts. 2.002 e 2.003",
        formula="herança − legados válidos + doações a colacionar",
        resultado=monte_partivel.formatado(),
    )

    return ComposicaoAcervo(
        total_bens=total_bens,
        dividas=dividas,
        despesas_funeral=funeral,
        acervo_liquido=acervo_liquido,
        meacao=meacao,
        heranca=heranca,
        doacoes_colacionaveis=colacionaveis,
        doacoes_dispensadas=dispensadas,
        base_legitima=base_legitima,
        legitima=legitima,
        disponivel=disponivel,
        legados_validos=legados_validos,
        legados_reduzidos=legados_reduzidos,
        monte_partivel=monte_partivel,
    )
