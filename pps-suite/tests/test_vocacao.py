"""Casos golden da ordem de vocação hereditária.

Cada teste corresponde a um caso conferido à mão contra o dispositivo citado.
São estes os testes que defendem o parecer quando o cálculo for questionado.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from pps.builder import CasoBuilder
from pps.core.money import Dinheiro, soma
from pps.models.enums import (
    ClasseSucessoria,
    ModoConcorrenciaParcial,
    ModoPiso1832,
    OrigemBem,
    RegimeBens,
    Sexo,
    SituacaoConjugal,
)
from pps.sucessorio.motor import calcular
from pps.sucessorio.opcoes import OpcoesSucessorias

OBITO_ANTIGO = date(2015, 6, 1)


def fracoes(resultado) -> dict[str, Fraction]:
    return {c.pessoa_id: c.fracao for c in resultado.vocacao.chamados}


# ---------------------------------------------------------------------------
# Art. 1.829, I — concorrência do cônjuge com descendentes
# ---------------------------------------------------------------------------


def test_comunhao_parcial_sem_bens_particulares_conjuge_nao_concorre():
    """CC art. 1.829, I, parte final. Só meação."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.COMUNHAO_PARCIAL)
        .filho("f1").filho("f2").filho("f3")
        .bem("1000000", origem=OrigemBem.COMUM)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.DESCENDENTES
    assert r.composicao.meacao == Dinheiro("500000")
    assert r.composicao.heranca == Dinheiro("500000")
    assert fracoes(r) == {"f1": Fraction(1, 3), "f2": Fraction(1, 3), "f3": Fraction(1, 3)}
    assert soma([q.a_receber for q in r.quinhoes]) == Dinheiro("500000")


def test_comunhao_universal_conjuge_nao_concorre():
    """CC art. 1.829, I. Comunhão universal: meação apenas."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.COMUNHAO_UNIVERSAL)
        .filho("f1").filho("f2")
        .bem("1000000", origem=OrigemBem.COMUM)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.meacao == Dinheiro("500000")
    assert fracoes(r) == {"f1": Fraction(1, 2), "f2": Fraction(1, 2)}
    assert r.quinhao_de("conjuge").meacao == Dinheiro("500000")
    assert r.quinhao_de("conjuge").a_receber == Dinheiro.zero()


def test_separacao_convencional_conjuge_concorre():
    """A separação convencional NÃO está entre as exclusões do art. 1.829, I."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .filho("f1").filho("f2")
        .bem("900000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.DESCENDENTES_COM_CONJUGE
    assert r.composicao.meacao == Dinheiro.zero()
    assert fracoes(r) == {
        "f1": Fraction(1, 3),
        "f2": Fraction(1, 3),
        "conjuge": Fraction(1, 3),
    }


def test_separacao_obrigatoria_conjuge_nao_concorre():
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_OBRIGATORIA)
        .filho("f1")
        .bem("500000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.DESCENDENTES
    assert fracoes(r) == {"f1": Fraction(1)}


def test_comunhao_parcial_com_particulares_concorrencia_restrita():
    """STJ, REsp 1.368.123/SP: o cônjuge concorre só sobre os bens particulares."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.COMUNHAO_PARCIAL)
        .filho("f1").filho("f2")
        .bem("600000", origem=OrigemBem.COMUM)
        .bem("400000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.meacao == Dinheiro("300000")
    assert r.composicao.heranca == Dinheiro("700000")
    # particular/herança = 4/7; cônjuge concorre em 1/3 apenas dessa parcela.
    assert fracoes(r) == {
        "f1": Fraction(17, 42),
        "f2": Fraction(17, 42),
        "conjuge": Fraction(4, 21),
    }
    assert soma([q.a_receber for q in r.quinhoes]) == Dinheiro("700000")


def test_comunhao_parcial_com_particulares_concorrencia_ampla():
    """Mesmo caso, opção TODA_HERANCA: 1/3 sobre todo o acervo hereditário."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.COMUNHAO_PARCIAL)
        .filho("f1").filho("f2")
        .bem("600000", origem=OrigemBem.COMUM)
        .bem("400000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    opcoes = OpcoesSucessorias(
        concorrencia_comunhao_parcial=ModoConcorrenciaParcial.TODA_HERANCA
    )
    r = calcular(familia, acervo, opcoes).valor

    assert fracoes(r) == {
        "f1": Fraction(1, 3),
        "f2": Fraction(1, 3),
        "conjuge": Fraction(1, 3),
    }


# ---------------------------------------------------------------------------
# Art. 1.832 — piso de 1/4 do cônjuge
# ---------------------------------------------------------------------------


def test_piso_de_um_quarto_com_quatro_filhos_comuns():
    """Com 4 descendentes comuns, 1/5 < 1/4: o piso passa a valer."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .filho("f1").filho("f2").filho("f3").filho("f4")
        .bem("1600000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert fracoes(r)["conjuge"] == Fraction(1, 4)
    assert fracoes(r)["f1"] == Fraction(3, 16)
    assert r.quinhao_de("conjuge").a_receber == Dinheiro("400000")
    assert r.quinhao_de("f1").a_receber == Dinheiro("300000")


def test_piso_nao_incide_com_tres_filhos():
    """Com 3 descendentes, 1/4 da divisão simples já é exatamente 1/4."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .filho("f1").filho("f2").filho("f3")
        .bem("1200000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor
    assert fracoes(r)["conjuge"] == Fraction(1, 4)


def test_filiacao_hibrida_piso_afastado_por_padrao():
    """Enunciado 527 da CJF: com filhos exclusivos, o piso não incide."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .filho("comum1").filho("comum2")
        .filho("exclusivo1", comum=False).filho("exclusivo2", comum=False)
        .bem("1000000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert fracoes(r)["conjuge"] == Fraction(1, 5)
    assert fracoes(r)["exclusivo1"] == Fraction(1, 5)


def test_filiacao_hibrida_piso_sempre_por_opcao_do_consultor():
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .filho("comum1").filho("comum2")
        .filho("exclusivo1", comum=False).filho("exclusivo2", comum=False)
        .bem("1000000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    opcoes = OpcoesSucessorias(piso_conjuge_1832=ModoPiso1832.SEMPRE)
    r = calcular(familia, acervo, opcoes).valor

    assert fracoes(r)["conjuge"] == Fraction(1, 4)
    assert fracoes(r)["comum1"] == Fraction(3, 16)


# ---------------------------------------------------------------------------
# Arts. 1.833 e 1.835 — representação por estirpe
# ---------------------------------------------------------------------------


def test_representacao_por_estirpe():
    """Um filho vivo e um pré-morto com dois netos: a estirpe é uma cabeça."""
    builder = CasoBuilder()
    builder.filho("f1")
    builder.filho("f2", obito=OBITO_ANTIGO)
    builder.filho("n1", de="f2")
    builder.filho("n2", de="f2")
    builder.bem("600000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor

    assert fracoes(r) == {
        "f1": Fraction(1, 2),
        "n1": Fraction(1, 4),
        "n2": Fraction(1, 4),
    }
    assert r.quinhao_de("f1").a_receber == Dinheiro("300000")
    assert r.quinhao_de("n1").a_receber == Dinheiro("150000")

    por_representacao = {
        c.pessoa_id: c.representa for c in r.vocacao.chamados if c.representa
    }
    assert por_representacao == {"n1": "f2", "n2": "f2"}


def test_todos_os_filhos_premortos_netos_herdam_por_cabeca():
    """CC art. 1.833: sem sobrevivente no grau, o seguinte herda por cabeça.

    Contraste direto com o teste anterior: aqui os três netos recebem 1/3 cada,
    e não 1/4, 1/4, 1/2.
    """
    builder = CasoBuilder()
    builder.filho("f1", obito=OBITO_ANTIGO)
    builder.filho("f2", obito=OBITO_ANTIGO)
    builder.filho("n1", de="f1")
    builder.filho("n2", de="f1")
    builder.filho("n3", de="f2")
    builder.bem("600000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor

    assert fracoes(r) == {
        "n1": Fraction(1, 3),
        "n2": Fraction(1, 3),
        "n3": Fraction(1, 3),
    }
    assert r.quinhao_de("n3").a_receber == Dinheiro("200000")


def test_filho_premorto_sem_prole_e_simplesmente_excluido():
    builder = CasoBuilder()
    builder.filho("f1")
    builder.filho("f2")
    builder.filho("f3", obito=OBITO_ANTIGO)
    builder.bem("600000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor
    assert fracoes(r) == {"f1": Fraction(1, 2), "f2": Fraction(1, 2)}


# ---------------------------------------------------------------------------
# Arts. 1.836 e 1.837 — ascendentes
# ---------------------------------------------------------------------------


def test_conjuge_com_ambos_os_pais():
    """CC art. 1.837: um terço ao cônjuge; o resto por linha (art. 1.836, §2º)."""
    builder = CasoBuilder()
    builder.conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
    builder.genitor("pai", sexo=Sexo.MASCULINO)
    builder.genitor("mae", sexo=Sexo.FEMININO)
    builder.bem("900000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.ASCENDENTES_COM_CONJUGE
    assert fracoes(r) == {
        "conjuge": Fraction(1, 3),
        "pai": Fraction(1, 3),
        "mae": Fraction(1, 3),
    }


def test_conjuge_com_um_unico_ascendente():
    """CC art. 1.837, segunda parte: metade ao cônjuge."""
    builder = CasoBuilder()
    builder.conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
    builder.genitor("mae", sexo=Sexo.FEMININO)
    builder.bem("800000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor
    assert fracoes(r) == {"conjuge": Fraction(1, 2), "mae": Fraction(1, 2)}


def test_avos_de_linhas_diferentes():
    """CC art. 1.836, §2º: metade para cada linha, ainda que desiguais em número."""
    builder = CasoBuilder()
    builder.genitor("pai", sexo=Sexo.MASCULINO, obito=OBITO_ANTIGO)
    builder.genitor("mae", sexo=Sexo.FEMININO, obito=OBITO_ANTIGO)
    builder.genitor("avo_paterno", de="pai", sexo=Sexo.MASCULINO)
    builder.genitor("ava_paterna", de="pai", sexo=Sexo.FEMININO)
    builder.genitor("ava_materna", de="mae", sexo=Sexo.FEMININO)
    builder.bem("800000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor

    assert fracoes(r) == {
        "avo_paterno": Fraction(1, 4),
        "ava_paterna": Fraction(1, 4),
        "ava_materna": Fraction(1, 2),
    }


# ---------------------------------------------------------------------------
# Arts. 1.838 a 1.843 — cônjuge sozinho e colaterais
# ---------------------------------------------------------------------------


def test_conjuge_sozinho_recebe_tudo():
    familia, acervo = (
        CasoBuilder()
        .conjuge(regime=RegimeBens.SEPARACAO_CONVENCIONAL)
        .bem("500000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.CONJUGE
    assert fracoes(r) == {"conjuge": Fraction(1)}


def test_companheiro_equiparado_ao_conjuge():
    """STF, RE 878.694 (Tema 809): o art. 1.790 é inconstitucional."""
    familia, acervo = (
        CasoBuilder()
        .conjuge(
            "companheira",
            regime=RegimeBens.COMUNHAO_PARCIAL,
            situacao=SituacaoConjugal.UNIAO_ESTAVEL,
        )
        .filho("f1")
        .bem("400000", origem=OrigemBem.COMUM)
        .bem("400000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.DESCENDENTES_COM_CONJUGE
    assert r.composicao.meacao == Dinheiro("200000")
    assert fracoes(r)["companheira"] > 0


def test_irmaos_bilaterais_herdam_o_dobro_dos_unilaterais():
    """CC art. 1.841."""
    builder = CasoBuilder()
    builder.genitor("pai", sexo=Sexo.MASCULINO, obito=OBITO_ANTIGO)
    builder.genitor("mae", sexo=Sexo.FEMININO, obito=OBITO_ANTIGO)
    builder.irmao("bilateral", bilateral=True)
    builder.irmao("unilateral1", bilateral=False)
    builder.irmao("unilateral2", bilateral=False)
    builder.bem("400000", origem=OrigemBem.PARTICULAR)
    familia, acervo = builder.construir()

    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.COLATERAIS
    assert fracoes(r) == {
        "bilateral": Fraction(1, 2),
        "unilateral1": Fraction(1, 4),
        "unilateral2": Fraction(1, 4),
    }
    assert r.quinhao_de("bilateral").a_receber == Dinheiro("200000")


def test_sem_herdeiros_a_heranca_e_vacante():
    familia, acervo = CasoBuilder().bem("100000").construir()
    r = calcular(familia, acervo).valor

    assert r.vocacao.classe is ClasseSucessoria.VACANTE
    assert r.quinhoes == []
