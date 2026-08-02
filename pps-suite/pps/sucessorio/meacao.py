"""Meação — o passo que precede a herança.

Erro clássico da planilha: tratar a meação como quinhão hereditário. **Meação
não é herança.** É a metade que já pertence ao cônjuge sobrevivente por força do
regime de bens. Sai primeiro; só o que resta é objeto de sucessão.

As dívidas do espólio são rateadas proporcionalmente entre a massa comum e a
massa particular, de modo que a meação incide sobre o comum *líquido*. É uma
simplificação declarada: a rigor, cada dívida se imputa à massa que a originou.
Quando o caso exigir precisão, cadastre a dívida com o bem correspondente.
"""

from __future__ import annotations

from fractions import Fraction

from pps.core.money import Dinheiro
from pps.core.trace import Trace
from pps.models.enums import OrigemBem, RegimeBens
from pps.models.familia import Familia
from pps.models.patrimonio import Acervo
from pps.sucessorio.opcoes import OpcoesSucessorias

METADE = Fraction(1, 2)


def calcular_meacao(
    familia: Familia,
    acervo: Acervo,
    opcoes: OpcoesSucessorias,
    trace: Trace,
) -> Dinheiro:
    """Meação do cônjuge/companheiro sobrevivente, conforme o regime."""
    conjuge = familia.conjuge_sobrevivente()
    if conjuge is None:
        trace.registrar(
            "Não há cônjuge ou companheiro sobrevivente: não há meação",
            fundamento="CC, art. 1.658 e seguintes",
            resultado=Dinheiro.zero().formatado(),
        )
        return Dinheiro.zero()

    regime = familia.regime_de_bens()
    if regime is None:
        raise ValueError(
            "regime de bens não informado para o vínculo conjugal vigente — "
            "sem ele não é possível calcular a meação"
        )

    total_bens = acervo.total_bens()
    dividas = acervo.total_dividas() + acervo.despesas_funeral
    acervo_liquido = total_bens - dividas

    if regime is RegimeBens.COMUNHAO_UNIVERSAL:
        meacao = acervo_liquido * METADE
        trace.registrar(
            f"Meação de {conjuge.nome} — comunhão universal: metade do acervo líquido",
            fundamento="CC, art. 1.667",
            formula="acervo_líquido × 1/2",
            valores={"acervo_líquido": acervo_liquido.formatado()},
            resultado=meacao.formatado(),
        )
        return meacao

    meia_aquestos = regime in (
        RegimeBens.COMUNHAO_PARCIAL,
        RegimeBens.PARTICIPACAO_FINAL_AQUESTOS,
    ) or (
        regime is RegimeBens.SEPARACAO_OBRIGATORIA
        and opcoes.sumula_377_separacao_obrigatoria
    )

    if not meia_aquestos:
        trace.registrar(
            f"Regime de {regime.value}: não há meação",
            fundamento="CC, arts. 1.687 e 1.641",
            resultado=Dinheiro.zero().formatado(),
        )
        return Dinheiro.zero()

    bens_comuns = acervo.total_por_origem(OrigemBem.COMUM)
    if total_bens.centavos == 0:
        return Dinheiro.zero()

    proporcao_comum = bens_comuns.proporcao_de(total_bens)
    dividas_comuns = dividas * proporcao_comum
    comuns_liquidos = bens_comuns - dividas_comuns
    meacao = comuns_liquidos * METADE

    fundamento = (
        "STF, Súmula 377"
        if regime is RegimeBens.SEPARACAO_OBRIGATORIA
        else "CC, arts. 1.658 a 1.660"
    )
    trace.registrar(
        f"Meação de {conjuge.nome} — metade dos bens comuns (aquestos), líquidos",
        fundamento=fundamento,
        formula="(bens_comuns − dívidas_rateadas) × 1/2",
        valores={
            "bens_comuns": bens_comuns.formatado(),
            "dívidas_rateadas": dividas_comuns.formatado(),
        },
        resultado=meacao.formatado(),
    )
    return meacao
