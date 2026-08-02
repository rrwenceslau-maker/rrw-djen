"""Acervo patrimonial, doações em vida e legados.

Serve tanto ao inventário (acervo existente) quanto ao planejamento em vida
(mutação patrimonial proposta, p. ex. integralização em holding).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pps.core.money import Dinheiro
from pps.models.enums import BaseColacao, NaturezaBem, OrigemBem


@dataclass
class Bem:
    """Um item do acervo.

    ``origem`` decide a meação: só bens COMUM entram na comunhão (conforme o
    regime). ``valor_historico`` só é usado em doações trazidas à colação.
    ``indivisivel`` marca o bem que não comporta fracionamento e que, portanto,
    tende a gerar torna na partilha.
    """

    id: str
    descricao: str
    valor_mercado: Dinheiro
    natureza: NaturezaBem = NaturezaBem.OUTRO
    origem: OrigemBem = OrigemBem.COMUM
    valor_historico: Dinheiro | None = None
    indivisivel: bool = False
    observacoes: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.valor_mercado, Dinheiro):
            self.valor_mercado = Dinheiro(self.valor_mercado)
        if self.valor_historico is not None and not isinstance(
            self.valor_historico, Dinheiro
        ):
            self.valor_historico = Dinheiro(self.valor_historico)


@dataclass
class Divida:
    id: str
    descricao: str
    valor: Dinheiro
    do_espolio: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.valor, Dinheiro):
            self.valor = Dinheiro(self.valor)


@dataclass
class DoacaoEmVida:
    """Adiantamento de legítima, salvo dispensa expressa.

    ``dispensada_de_colacao`` (arts. 2.005/2.006) move a doação para a parte
    disponível: o donatário não precisa conferi-la para igualar quinhões, mas
    ela continua sendo computada para verificar excesso sobre a disponível.
    """

    id: str
    donatario_id: str
    descricao: str
    valor_mercado: Dinheiro
    valor_historico: Dinheiro | None = None
    data: date | None = None
    dispensada_de_colacao: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.valor_mercado, Dinheiro):
            self.valor_mercado = Dinheiro(self.valor_mercado)
        if self.valor_historico is not None and not isinstance(
            self.valor_historico, Dinheiro
        ):
            self.valor_historico = Dinheiro(self.valor_historico)

    def valor_para_colacao(self, base: BaseColacao) -> Dinheiro:
        if base is BaseColacao.HISTORICO and self.valor_historico is not None:
            return self.valor_historico
        return self.valor_mercado


@dataclass
class Legado:
    """Disposição testamentária a título singular.

    Imputa-se na parte disponível; o excesso é reduzido proporcionalmente
    (art. 1.967).
    """

    id: str
    beneficiario_id: str
    descricao: str
    valor: Dinheiro
    bem_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.valor, Dinheiro):
            self.valor = Dinheiro(self.valor)


@dataclass
class Acervo:
    """Conjunto patrimonial submetido ao cálculo."""

    bens: list[Bem] = field(default_factory=list)
    dividas: list[Divida] = field(default_factory=list)
    despesas_funeral: Dinheiro = field(default_factory=Dinheiro.zero)
    doacoes: list[DoacaoEmVida] = field(default_factory=list)
    legados: list[Legado] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.despesas_funeral, Dinheiro):
            self.despesas_funeral = Dinheiro(self.despesas_funeral)

    def bem(self, bem_id: str) -> Bem:
        for b in self.bens:
            if b.id == bem_id:
                return b
        raise KeyError(f"bem não encontrado: {bem_id}")

    def total_bens(self) -> Dinheiro:
        total = Dinheiro.zero()
        for b in self.bens:
            total = total + b.valor_mercado
        return total

    def total_por_origem(self, origem: OrigemBem) -> Dinheiro:
        total = Dinheiro.zero()
        for b in self.bens:
            if b.origem is origem:
                total = total + b.valor_mercado
        return total

    def total_dividas(self) -> Dinheiro:
        total = Dinheiro.zero()
        for d in self.dividas:
            if d.do_espolio:
                total = total + d.valor
        return total

    def total_legados(self) -> Dinheiro:
        total = Dinheiro.zero()
        for legado in self.legados:
            total = total + legado.valor
        return total
