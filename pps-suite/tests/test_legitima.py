"""Legítima, colação, legados e as críticas automáticas do motor."""

from __future__ import annotations

from fractions import Fraction

from pps.builder import CasoBuilder
from pps.core.money import Dinheiro, soma
from pps.models.enums import BaseColacao, OrigemBem, Severidade
from pps.sucessorio.motor import calcular
from pps.sucessorio.opcoes import OpcoesSucessorias


def violacoes(resultado):
    return [a for a in resultado.alertas if a.severidade is Severidade.VIOLACAO]


# ---------------------------------------------------------------------------
# Arts. 1.846 e 1.847 — base de cálculo
# ---------------------------------------------------------------------------


def test_acervo_liquido_desconta_dividas_e_funeral():
    familia, acervo = (
        CasoBuilder()
        .filho("f1")
        .bem("1000000", origem=OrigemBem.PARTICULAR)
        .divida("150000")
        .funeral("50000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.acervo_liquido == Dinheiro("800000")
    assert r.composicao.heranca == Dinheiro("800000")
    assert r.composicao.legitima == Dinheiro("400000")
    assert r.composicao.disponivel == Dinheiro("400000")


def test_doacoes_entram_na_base_da_legitima():
    """CC art. 1.847: soma-se o valor dos bens sujeitos a colação."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1").filho("f2")
        .bem("800000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "200000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.base_legitima == Dinheiro("1000000")
    assert r.composicao.legitima == Dinheiro("500000")


# ---------------------------------------------------------------------------
# Arts. 2.002 a 2.007 — colação
# ---------------------------------------------------------------------------


def test_colacao_iguala_os_quinhoes():
    """Quem recebeu em vida recebe menos agora; o total fica igual."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1").filho("f2")
        .bem("800000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "200000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.monte_partivel == Dinheiro("1000000")
    assert r.quinhao_de("f1").quinhao_bruto == Dinheiro("500000")
    assert r.quinhao_de("f1").a_receber == Dinheiro("300000")
    assert r.quinhao_de("f2").a_receber == Dinheiro("500000")
    # O que sai do acervo é exatamente a herança.
    assert soma([q.a_receber for q in r.quinhoes]) == Dinheiro("800000")
    # E o total recebido por cada um se iguala.
    assert r.quinhao_de("f1").total_recebido == r.quinhao_de("f2").total_recebido


def test_base_de_colacao_e_escolha_do_consultor():
    familia, acervo = (
        CasoBuilder()
        .filho("f1").filho("f2")
        .bem("800000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "300000", historico="100000")
        .construir()
    )

    mercado = calcular(familia, acervo).valor
    historico = calcular(
        familia, acervo, OpcoesSucessorias(base_colacao=BaseColacao.HISTORICO)
    ).valor

    assert mercado.composicao.base_legitima == Dinheiro("1100000")
    assert historico.composicao.base_legitima == Dinheiro("900000")
    assert mercado.quinhao_de("f1").a_receber == Dinheiro("250000")
    assert historico.quinhao_de("f1").a_receber == Dinheiro("350000")


def test_doacao_acima_do_quinhao_gera_dever_de_repor():
    """CC art. 2.003, parágrafo único."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1").filho("f2")
        .bem("100000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "900000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.quinhao_de("f1").a_receber == Dinheiro.zero()
    assert any("deve ser reposto" in a.mensagem for a in violacoes(r))


def test_doacao_dispensada_nao_iguala_mas_consome_a_disponivel():
    """CC arts. 2.005 e 2.006: imputa-se na parte disponível."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1").filho("f2")
        .bem("800000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "200000", dispensada=True)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.doacoes_dispensadas == Dinheiro("200000")
    assert r.composicao.doacoes_colacionaveis == Dinheiro.zero()
    assert r.composicao.monte_partivel == Dinheiro("800000")
    assert r.quinhao_de("f1").a_receber == Dinheiro("400000")
    assert r.quinhao_de("f2").a_receber == Dinheiro("400000")


def test_doacao_dispensada_inoficiosa():
    """CC arts. 549 e 2.007: doação que estoura a disponível é reduzível."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1")
        .bem("200000", origem=OrigemBem.PARTICULAR)
        .doacao("f1", "800000", dispensada=True)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.disponivel == Dinheiro("500000")
    assert any("inoficiosa" in a.mensagem for a in violacoes(r))


# ---------------------------------------------------------------------------
# Art. 1.967 — redução de legados
# ---------------------------------------------------------------------------


def test_legado_dentro_da_disponivel():
    familia, acervo = (
        CasoBuilder()
        .filho("f1")
        .bem("1000000", origem=OrigemBem.PARTICULAR)
        .legado("terceiro", "300000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.legados_validos == Dinheiro("300000")
    assert r.composicao.legados_reduzidos == Dinheiro.zero()
    assert r.quinhao_de("f1").a_receber == Dinheiro("700000")
    assert r.quinhao_de("terceiro").legados == Dinheiro("300000")
    assert violacoes(r) == []


def test_legado_excedente_e_reduzido_proporcionalmente():
    familia, acervo = (
        CasoBuilder()
        .filho("f1")
        .bem("1000000", origem=OrigemBem.PARTICULAR)
        .legado("terceiro_a", "600000")
        .legado("terceiro_b", "200000")
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.legados_validos == Dinheiro("500000")
    assert r.composicao.legados_reduzidos == Dinheiro("300000")
    # 6:2 sobre 500.000
    assert r.quinhao_de("terceiro_a").legados == Dinheiro("375000")
    assert r.quinhao_de("terceiro_b").legados == Dinheiro("125000")
    assert r.quinhao_de("f1").a_receber == Dinheiro("500000")
    assert any(a.severidade is Severidade.ATENCAO for a in r.alertas)


def test_legitima_invadida_e_denunciada():
    """Doação dispensada consome a disponível e o filho fica abaixo da legítima."""
    familia, acervo = (
        CasoBuilder()
        .filho("f1")
        .bem("200000", origem=OrigemBem.PARTICULAR)
        .doacao("terceiro", "800000", dispensada=True)
        .construir()
    )
    r = calcular(familia, acervo).valor

    assert r.composicao.legitima == Dinheiro("500000")
    assert r.quinhao_de("f1").a_receber == Dinheiro("200000")
    assert any("Legítima de f1 invadida" in a.mensagem for a in violacoes(r))
    assert r.tem_violacao


# ---------------------------------------------------------------------------
# Modalidade e memória de cálculo
# ---------------------------------------------------------------------------


def test_planejamento_em_vida_nao_exige_data_de_obito():
    familia, acervo = (
        CasoBuilder(obito=None)
        .conjuge()
        .filho("f1")
        .bem("500000", origem=OrigemBem.COMUM)
        .construir()
    )
    resultado = calcular(familia, acervo)
    r = resultado.valor

    assert r.modo == "planejamento_em_vida"
    assert any(a.severidade is Severidade.INFO for a in r.alertas)
    assert r.composicao.meacao == Dinheiro("250000")


def test_memoria_de_calculo_tem_fundamento_em_todo_passo():
    familia, acervo = (
        CasoBuilder()
        .conjuge()
        .filho("f1")
        .bem("500000", origem=OrigemBem.COMUM)
        .bem("500000", origem=OrigemBem.PARTICULAR)
        .construir()
    )
    resultado = calcular(familia, acervo)

    assert len(resultado.passos) >= 6
    assert all(p.fundamento.strip() for p in resultado.passos)
    assert any("art. 1.829" in p.fundamento for p in resultado.passos)
    assert resultado.como_texto()


def test_opcoes_adotadas_ficam_registradas_no_resultado():
    familia, acervo = CasoBuilder().filho("f1").bem("100000").construir()
    r = calcular(familia, acervo).valor

    assert "Base de colação" in r.opcoes_adotadas
    assert r.opcoes_adotadas["Piso do art. 1.832"] == "somente_comuns"
