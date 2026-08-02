"""Estruturas de saída do motor sucessório."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from pps.core.money import Dinheiro, pct
from pps.models.enums import ClasseSucessoria, Severidade, TituloSucessorio


@dataclass(frozen=True)
class Chamado:
    """Uma pessoa convocada à sucessão, com sua fração da herança."""

    pessoa_id: str
    nome: str
    titulo: TituloSucessorio
    fracao: Fraction
    representa: str | None = None
    """Id do herdeiro pré-morto representado (art. 1.835), quando for o caso."""

    @property
    def percentual(self) -> Decimal:
        return pct(self.fracao)


@dataclass(frozen=True)
class Vocacao:
    """Quem é chamado e em que proporção."""

    classe: ClasseSucessoria
    chamados: tuple[Chamado, ...]
    justificativa: str = ""

    def fracao_de(self, pessoa_id: str) -> Fraction:
        return sum(
            (c.fracao for c in self.chamados if c.pessoa_id == pessoa_id),
            Fraction(0),
        )


@dataclass(frozen=True)
class Alerta:
    """Crítica automática do motor."""

    severidade: Severidade
    mensagem: str
    fundamento: str
    pessoa_id: str | None = None


@dataclass
class Quinhao:
    """O que uma pessoa recebe, decomposto por título."""

    pessoa_id: str
    nome: str
    titulo: TituloSucessorio
    fracao_heranca: Fraction
    quinhao_bruto: Dinheiro
    """Fração aplicada sobre o monte partível (já somadas as doações a colacionar)."""
    doacoes_colacionadas: Dinheiro = field(default_factory=Dinheiro.zero)
    legados: Dinheiro = field(default_factory=Dinheiro.zero)
    meacao: Dinheiro = field(default_factory=Dinheiro.zero)
    a_receber: Dinheiro = field(default_factory=Dinheiro.zero)
    """Quinhão bruto menos o que já foi recebido em vida por colação."""

    @property
    def total_recebido(self) -> Dinheiro:
        """Tudo que a pessoa recebe do patrimônio do autor, a qualquer título."""
        return self.meacao + self.a_receber + self.doacoes_colacionadas + self.legados

    @property
    def percentual_heranca(self) -> Decimal:
        return pct(self.fracao_heranca)


@dataclass
class ComposicaoAcervo:
    """Todos os totais intermediários — cada um vira uma linha do parecer."""

    total_bens: Dinheiro
    dividas: Dinheiro
    despesas_funeral: Dinheiro
    acervo_liquido: Dinheiro
    meacao: Dinheiro
    heranca: Dinheiro
    doacoes_colacionaveis: Dinheiro
    doacoes_dispensadas: Dinheiro
    base_legitima: Dinheiro
    legitima: Dinheiro
    disponivel: Dinheiro
    legados_validos: Dinheiro
    legados_reduzidos: Dinheiro
    monte_partivel: Dinheiro


@dataclass
class ResultadoSucessorio:
    """Saída completa do motor — é o que o gerador de PDF consome."""

    modo: str
    """'inventario' ou 'planejamento_em_vida'."""
    composicao: ComposicaoAcervo
    vocacao: Vocacao
    quinhoes: list[Quinhao]
    alertas: list[Alerta] = field(default_factory=list)
    opcoes_adotadas: dict[str, str] = field(default_factory=dict)

    def quinhao_de(self, pessoa_id: str) -> Quinhao | None:
        for q in self.quinhoes:
            if q.pessoa_id == pessoa_id:
                return q
        return None

    @property
    def tem_violacao(self) -> bool:
        return any(a.severidade is Severidade.VIOLACAO for a in self.alertas)
