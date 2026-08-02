"""O tipo monetário. Se isto falhar, todo parecer está errado."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

import pytest

from pps.core.money import Dinheiro, soma


def test_float_e_recusado():
    with pytest.raises(TypeError, match="float é proibido"):
        Dinheiro(1234.56)


def test_arredondamento_meio_para_cima():
    assert Dinheiro("0.005").valor == Decimal("0.01")
    assert Dinheiro("2.675").valor == Decimal("2.68")


def test_aritmetica_basica():
    assert Dinheiro("100.10") + Dinheiro("0.90") == Dinheiro("101.00")
    assert Dinheiro("100.00") - Dinheiro("0.01") == Dinheiro("99.99")
    assert Dinheiro("100.00") * Fraction(1, 3) == Dinheiro("33.33")


def test_nao_multiplica_dinheiro_por_dinheiro():
    with pytest.raises(TypeError):
        Dinheiro(10) * Dinheiro(10)


@pytest.mark.parametrize(
    "total,pesos",
    [
        ("1000000.00", [Fraction(1, 3)] * 3),
        ("0.01", [Fraction(1, 2)] * 2),
        ("999999.99", [Fraction(1, 7)] * 7),
        ("700000.00", [Fraction(17, 42), Fraction(17, 42), Fraction(4, 21)]),
        ("123456.78", [Fraction(1), Fraction(2), Fraction(3), Fraction(5)]),
    ],
)
def test_rateio_sempre_fecha(total, pesos):
    valor = Dinheiro(total)
    partes = valor.ratear(pesos)
    assert soma(partes) == valor, "a soma das partes precisa ser exatamente o todo"
    assert len(partes) == len(pesos)


def test_rateio_e_deterministico():
    valor = Dinheiro("100.00")
    pesos = [Fraction(1, 3)] * 3
    assert valor.ratear(pesos) == valor.ratear(pesos)
    assert valor.ratear(pesos) == [
        Dinheiro("33.34"),
        Dinheiro("33.33"),
        Dinheiro("33.33"),
    ]


def test_formatacao_brasileira():
    assert Dinheiro("1234567.89").formatado() == "R$ 1.234.567,89"
    assert Dinheiro("0.05").formatado() == "R$ 0,05"
    assert Dinheiro("-1000").formatado() == "-R$ 1.000,00"


def test_proporcao_exata():
    assert Dinheiro("400000").proporcao_de(Dinheiro("700000")) == Fraction(4, 7)
    assert Dinheiro("1").proporcao_de(Dinheiro.zero()) == Fraction(0)
