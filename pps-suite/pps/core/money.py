"""Tipo monetário exato.

Regra inegociável do projeto: ``Decimal`` sempre, ``float`` nunca. Erro de
arredondamento em partilha é o tipo de defeito que o cliente encontra e o
consultor não.

O método :meth:`Dinheiro.ratear` garante que a soma das partes é exatamente
igual ao todo — sem isso, quinhões não fecham e o parecer perde credibilidade.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Sequence, Union

CENTAVO = Decimal("0.01")

Numerico = Union[int, str, Decimal, Fraction]


def _para_decimal(valor: object) -> Decimal:
    if isinstance(valor, Dinheiro):
        return valor.valor
    if isinstance(valor, float):
        raise TypeError(
            "float é proibido em valores monetários. "
            "Use str ('1234.56'), int, Decimal ou Fraction."
        )
    if isinstance(valor, Fraction):
        return Decimal(valor.numerator) / Decimal(valor.denominator)
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, (int, str)):
        return Decimal(str(valor))
    raise TypeError(f"tipo não suportado para Dinheiro: {type(valor).__name__}")


class Dinheiro:
    """Valor monetário em reais, quantizado em centavos (ROUND_HALF_UP)."""

    __slots__ = ("valor",)

    def __init__(self, valor: Numerico | "Dinheiro" = 0) -> None:
        self.valor = _para_decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)

    # ---------- construtores auxiliares ----------

    @classmethod
    def de_centavos(cls, centavos: int) -> "Dinheiro":
        return cls(Decimal(centavos) / 100)

    @classmethod
    def zero(cls) -> "Dinheiro":
        return cls(0)

    @property
    def centavos(self) -> int:
        return int(self.valor * 100)

    # ---------- aritmética ----------

    def __add__(self, outro: Numerico | "Dinheiro") -> "Dinheiro":
        return Dinheiro(self.valor + _para_decimal(outro))

    __radd__ = __add__

    def __sub__(self, outro: Numerico | "Dinheiro") -> "Dinheiro":
        return Dinheiro(self.valor - _para_decimal(outro))

    def __rsub__(self, outro: Numerico | "Dinheiro") -> "Dinheiro":
        return Dinheiro(_para_decimal(outro) - self.valor)

    def __mul__(self, fator: Numerico) -> "Dinheiro":
        """Multiplicação por escalar (nunca por outro Dinheiro)."""
        if isinstance(fator, Dinheiro):
            raise TypeError("não se multiplica dinheiro por dinheiro")
        return Dinheiro(self.valor * _para_decimal(fator))

    __rmul__ = __mul__

    def __truediv__(self, divisor: Numerico) -> "Dinheiro":
        if isinstance(divisor, Dinheiro):
            raise TypeError("use Dinheiro.proporcao_de para dividir dinheiro por dinheiro")
        return Dinheiro(self.valor / _para_decimal(divisor))

    def __neg__(self) -> "Dinheiro":
        return Dinheiro(-self.valor)

    def __abs__(self) -> "Dinheiro":
        return Dinheiro(abs(self.valor))

    def proporcao_de(self, total: "Dinheiro") -> Fraction:
        """Fração exata que este valor representa de ``total``."""
        if total.centavos == 0:
            return Fraction(0)
        return Fraction(self.centavos, total.centavos)

    # ---------- comparação ----------

    def __eq__(self, outro: object) -> bool:
        if isinstance(outro, Dinheiro):
            return self.valor == outro.valor
        if isinstance(outro, (int, str, Decimal, Fraction)):
            return self.valor == Dinheiro(outro).valor
        return NotImplemented

    def __lt__(self, outro: Numerico | "Dinheiro") -> bool:
        return self.valor < Dinheiro(outro).valor

    def __le__(self, outro: Numerico | "Dinheiro") -> bool:
        return self.valor <= Dinheiro(outro).valor

    def __gt__(self, outro: Numerico | "Dinheiro") -> bool:
        return self.valor > Dinheiro(outro).valor

    def __ge__(self, outro: Numerico | "Dinheiro") -> bool:
        return self.valor >= Dinheiro(outro).valor

    def __hash__(self) -> int:
        return hash(self.valor)

    def __bool__(self) -> bool:
        return self.centavos != 0

    # ---------- rateio ----------

    def ratear(self, pesos: Sequence[Fraction]) -> list["Dinheiro"]:
        """Divide o valor conforme ``pesos``, garantindo que a soma feche.

        Usa o método do maior resto: cada parte recebe o piso em centavos e os
        centavos remanescentes vão para as maiores partes fracionárias. Empates
        são resolvidos pela ordem de entrada, o que torna o resultado
        determinístico e reproduzível entre execuções.
        """
        if not pesos:
            return []
        if self.centavos < 0:
            raise ValueError("ratear não é definido para valores negativos")

        soma = sum(pesos, Fraction(0))
        if soma <= 0:
            raise ValueError("a soma dos pesos precisa ser positiva")

        total = self.centavos
        brutos = [Fraction(total) * Fraction(p) / soma for p in pesos]
        pisos = [b.numerator // b.denominator for b in brutos]
        resto = total - sum(pisos)

        ordem = sorted(
            range(len(brutos)),
            key=lambda i: (-(brutos[i] - pisos[i]), i),
        )
        for k in range(resto):
            pisos[ordem[k]] += 1

        return [Dinheiro.de_centavos(c) for c in pisos]

    # ---------- apresentação ----------

    def formatado(self) -> str:
        """Formato brasileiro: R$ 1.234.567,89"""
        sinal = "-" if self.valor < 0 else ""
        inteiro, _, decimais = f"{abs(self.valor):.2f}".partition(".")
        grupos = []
        while len(inteiro) > 3:
            grupos.insert(0, inteiro[-3:])
            inteiro = inteiro[:-3]
        grupos.insert(0, inteiro)
        return f"{sinal}R$ {'.'.join(grupos)},{decimais}"

    def __str__(self) -> str:
        return self.formatado()

    def __repr__(self) -> str:
        return f"Dinheiro('{self.valor}')"


def soma(valores: Sequence[Dinheiro]) -> Dinheiro:
    total = Dinheiro.zero()
    for v in valores:
        total = total + v
    return total


def pct(fracao: Fraction, casas: int = 4) -> Decimal:
    """Converte fração exata em percentual decimal, para exibição."""
    bruto = Decimal(fracao.numerator) / Decimal(fracao.denominator) * 100
    return bruto.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
