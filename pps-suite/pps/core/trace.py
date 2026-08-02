"""Memória de cálculo como cidadã de primeira classe.

O cálculo *produz* a explicação — ela não é remontada depois pela camada de
apresentação. Todo motor devolve um :class:`Resultado`, que carrega o valor e a
sequência de passos, cada um com o dispositivo legal que o fundamenta.

É esse padrão que separa uma calculadora de um instrumento de trabalho jurídico
defensável: o PDF renderiza ``passos`` sem precisar saber nada de direito, e o
consultor sustenta cada número na frente do cliente.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, Iterable, Mapping, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Passo:
    """Um passo da memória de cálculo.

    ``fundamento`` é obrigatório e não pode ser vazio: passo sem base normativa
    é passo que o consultor não consegue defender. Os testes verificam isso.
    """

    descricao: str
    fundamento: str
    formula: str = ""
    valores: Mapping[str, str] = field(default_factory=dict)
    resultado: str = ""

    def __post_init__(self) -> None:
        if not self.descricao.strip():
            raise ValueError("passo sem descrição")
        if not self.fundamento.strip():
            raise ValueError(
                f"passo sem fundamento normativo: {self.descricao!r}. "
                "Use 'critério do consultor' quando a escolha for discricionária."
            )


class Trace:
    """Acumulador de passos durante um cálculo."""

    __slots__ = ("_passos",)

    def __init__(self, passos: Iterable[Passo] = ()) -> None:
        self._passos: list[Passo] = list(passos)

    def registrar(
        self,
        descricao: str,
        fundamento: str,
        *,
        formula: str = "",
        valores: Mapping[str, Any] | None = None,
        resultado: Any = "",
    ) -> None:
        self._passos.append(
            Passo(
                descricao=descricao,
                fundamento=fundamento,
                formula=formula,
                valores={k: str(v) for k, v in (valores or {}).items()},
                resultado=str(resultado),
            )
        )

    def absorver(self, outro: "Resultado[Any] | Trace") -> None:
        """Incorpora os passos de um subcálculo a este trace."""
        self._passos.extend(outro.passos)

    @property
    def passos(self) -> tuple[Passo, ...]:
        return tuple(self._passos)

    def concluir(self, valor: T) -> "Resultado[T]":
        return Resultado(valor=valor, passos=self.passos)

    def __len__(self) -> int:
        return len(self._passos)


@dataclass(frozen=True)
class Resultado(Generic[T]):
    """Valor calculado + a memória de cálculo que o justifica."""

    valor: T
    passos: tuple[Passo, ...] = ()

    def fundamentos(self) -> list[str]:
        """Dispositivos citados, sem repetição, na ordem de aparição."""
        vistos: dict[str, None] = {}
        for p in self.passos:
            vistos.setdefault(p.fundamento, None)
        return list(vistos)

    def como_texto(self) -> str:
        linhas = []
        for i, p in enumerate(self.passos, 1):
            linhas.append(f"{i}. {p.descricao}  [{p.fundamento}]")
            if p.formula:
                linhas.append(f"   {p.formula}")
            if p.valores:
                detalhe = "; ".join(f"{k} = {v}" for k, v in p.valores.items())
                linhas.append(f"   {detalhe}")
            if p.resultado:
                linhas.append(f"   → {p.resultado}")
        return "\n".join(linhas)
