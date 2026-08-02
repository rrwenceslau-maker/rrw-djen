"""Representação por estirpe na linha descendente (arts. 1.833 a 1.835).

Duas regras que costumam ser confundidas na planilha:

* **Representação** (art. 1.835) — havendo descendente vivo no grau mais
  próximo, os descendentes do pré-morto tomam o lugar dele e dividem *entre si*
  o quinhão que caberia ao representado. A estirpe conta como **uma cabeça**.
* **Direito próprio** (art. 1.833) — se *nenhum* descendente do grau mais
  próximo sobrevive, os do grau seguinte herdam por cabeça, em igualdade, e não
  por estirpe.

A diferença muda o resultado: dois netos de um filho e um neto de outro filho
recebem 1/4, 1/4 e 1/2 no primeiro caso, e 1/3 cada no segundo.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from pps.models.familia import Familia, Pessoa


@dataclass(frozen=True)
class Cabeca:
    """Uma unidade de divisão no grau mais próximo — "por cabeça"."""

    titular_id: str
    """Quem ocupa a cabeça: o descendente vivo, ou o pré-morto representado."""
    titular_nome: str
    por_representacao: bool
    participacoes: dict[str, Fraction]
    """Quem efetivamente recebe dentro desta cabeça. Soma sempre 1."""


def _vivos_e_premortos(
    familia: Familia, pais_ids: list[str]
) -> tuple[list[Pessoa], list[Pessoa]]:
    abertura = familia.data_abertura
    vistos: dict[str, Pessoa] = {}
    for pai_id in pais_ids:
        for filho in familia.filhos_de(pai_id):
            vistos.setdefault(filho.id, filho)

    vivos = [p for p in vistos.values() if not p.falecido_antes_de(abertura)]
    premortos_com_prole = [
        p
        for p in vistos.values()
        if p.falecido_antes_de(abertura) and _tem_descendente_vivo(familia, p.id)
    ]
    return vivos, premortos_com_prole


def _tem_descendente_vivo(familia: Familia, pessoa_id: str) -> bool:
    abertura = familia.data_abertura
    fila = [pessoa_id]
    vistos = {pessoa_id}
    while fila:
        atual = fila.pop()
        for filho in familia.filhos_de(atual):
            if filho.id in vistos:
                continue
            vistos.add(filho.id)
            if not filho.falecido_antes_de(abertura):
                return True
            fila.append(filho.id)
    return False


def cabecas_da_prole(familia: Familia, pais_ids: list[str]) -> list[Cabeca]:
    """Unidades de divisão entre os descendentes de ``pais_ids``."""
    vivos, premortos = _vivos_e_premortos(familia, pais_ids)

    if not vivos and not premortos:
        return []

    if not vivos:
        # Nenhum sobrevivente no grau: os do grau seguinte herdam por direito
        # próprio, por cabeça (art. 1.833), e não por estirpe.
        return cabecas_da_prole(familia, [p.id for p in premortos])

    cabecas: list[Cabeca] = []
    for pessoa in vivos:
        cabecas.append(
            Cabeca(
                titular_id=pessoa.id,
                titular_nome=pessoa.nome,
                por_representacao=False,
                participacoes={pessoa.id: Fraction(1)},
            )
        )
    for pessoa in premortos:
        cabecas.append(
            Cabeca(
                titular_id=pessoa.id,
                titular_nome=pessoa.nome,
                por_representacao=True,
                participacoes=divisao_interna(familia, pessoa.id),
            )
        )
    return cabecas


def divisao_interna(familia: Familia, representado_id: str) -> dict[str, Fraction]:
    """Como o quinhão do representado se reparte entre seus descendentes."""
    sub = cabecas_da_prole(familia, [representado_id])
    if not sub:
        return {}
    quota = Fraction(1, len(sub))
    resultado: dict[str, Fraction] = {}
    for cabeca in sub:
        for pessoa_id, fracao in cabeca.participacoes.items():
            resultado[pessoa_id] = resultado.get(pessoa_id, Fraction(0)) + fracao * quota
    return resultado


def cabecas_descendentes(familia: Familia) -> list[Cabeca]:
    """Cabeças na linha descendente do autor da herança."""
    return cabecas_da_prole(familia, [familia.autor_id])
