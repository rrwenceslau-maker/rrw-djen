"""A família como grafo — Pessoa + Vinculo.

Decisão estruturante: **não** modelar "filhos", "netos" e "cônjuge" como listas
separadas. Um grafo resolve de graça o que listas fixas não resolvem:

* representação por estirpe em qualquer profundidade (art. 1.835);
* filhos comuns × exclusivos, que mudam a aplicação do piso do art. 1.832;
* irmãos bilaterais × unilaterais na proporção 2:1 (art. 1.841);
* as convenções gráficas de McGoldrick para o desenho do genograma.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterator

from pps.models.enums import (
    OrigemFiliacao,
    RegimeBens,
    Sexo,
    SituacaoConjugal,
    TipoVinculo,
)


@dataclass
class Pessoa:
    """Um nó do grafo familiar.

    ``obito`` preenchido significa pessoa falecida — seja o próprio autor da
    herança, seja um herdeiro pré-morto (que abre representação).
    """

    id: str
    nome: str
    sexo: Sexo = Sexo.NAO_INFORMADO
    nascimento: date | None = None
    obito: date | None = None
    observacoes: str = ""

    @property
    def vivo(self) -> bool:
        return self.obito is None

    def falecido_antes_de(self, quando: date | None) -> bool:
        """Pré-morto em relação a uma data de abertura da sucessão."""
        if self.obito is None:
            return False
        if quando is None:
            return True
        return self.obito < quando


@dataclass
class Vinculo:
    """Uma aresta do grafo.

    FILIACAO: ``de`` é o genitor, ``para`` é o filho.
    CONJUGAL: ``de`` e ``para`` são os cônjuges/companheiros (não ordenado).
    """

    tipo: TipoVinculo
    de: str
    para: str
    regime: RegimeBens | None = None
    situacao: SituacaoConjugal | None = None
    origem_filiacao: OrigemFiliacao = OrigemFiliacao.BIOLOGICA
    inicio: date | None = None
    fim: date | None = None

    def liga(self, a: str, b: str) -> bool:
        return {self.de, self.para} == {a, b}

    @property
    def gera_direito_sucessorio(self) -> bool:
        """Só casamento e união estável vigentes convocam o sobrevivente.

        Separação de fato é tratada à parte, por opção do consultor
        (art. 1.830), e por isso não entra aqui.
        """
        return self.situacao in (
            SituacaoConjugal.CASADO,
            SituacaoConjugal.UNIAO_ESTAVEL,
        )


@dataclass
class Familia:
    """Grafo familiar centrado no autor da herança."""

    autor_id: str
    pessoas: dict[str, Pessoa] = field(default_factory=dict)
    vinculos: list[Vinculo] = field(default_factory=list)

    # ---------- construção ----------

    def adicionar(self, pessoa: Pessoa) -> Pessoa:
        if pessoa.id in self.pessoas:
            raise ValueError(f"pessoa duplicada: {pessoa.id}")
        self.pessoas[pessoa.id] = pessoa
        return pessoa

    def ligar(self, vinculo: Vinculo) -> Vinculo:
        for extremo in (vinculo.de, vinculo.para):
            if extremo not in self.pessoas:
                raise ValueError(f"vínculo referencia pessoa inexistente: {extremo}")
        self.vinculos.append(vinculo)
        return vinculo

    # ---------- consultas básicas ----------

    def pessoa(self, pessoa_id: str) -> Pessoa:
        try:
            return self.pessoas[pessoa_id]
        except KeyError:
            raise KeyError(f"pessoa não encontrada: {pessoa_id}") from None

    @property
    def autor(self) -> Pessoa:
        return self.pessoa(self.autor_id)

    @property
    def data_abertura(self) -> date | None:
        """Data do óbito do autor. ``None`` = planejamento em vida."""
        return self.autor.obito

    @property
    def planejamento_em_vida(self) -> bool:
        return self.autor.obito is None

    def filhos_de(self, pessoa_id: str) -> list[Pessoa]:
        return [
            self.pessoa(v.para)
            for v in self.vinculos
            if v.tipo is TipoVinculo.FILIACAO and v.de == pessoa_id
        ]

    def genitores_de(self, pessoa_id: str) -> list[Pessoa]:
        return [
            self.pessoa(v.de)
            for v in self.vinculos
            if v.tipo is TipoVinculo.FILIACAO and v.para == pessoa_id
        ]

    def vinculo_conjugal_vigente(self) -> Vinculo | None:
        """O vínculo conjugal do autor que convoca o sobrevivente à sucessão."""
        candidatos = [
            v
            for v in self.vinculos
            if v.tipo is TipoVinculo.CONJUGAL
            and self.autor_id in (v.de, v.para)
            and v.gera_direito_sucessorio
        ]
        if not candidatos:
            return None
        if len(candidatos) > 1:
            raise ValueError(
                "há mais de um vínculo conjugal vigente para o autor da herança; "
                "resolva a situação conjugal antes de calcular"
            )
        return candidatos[0]

    def conjuge_sobrevivente(self) -> Pessoa | None:
        """Cônjuge ou companheiro sobrevivente.

        Companheiro é equiparado ao cônjuge para todos os efeitos sucessórios
        (STF, RE 878.694, Tema 809 — art. 1.790 do CC declarado inconstitucional).
        """
        vinculo = self.vinculo_conjugal_vigente()
        if vinculo is None:
            return None
        outro_id = vinculo.para if vinculo.de == self.autor_id else vinculo.de
        pessoa = self.pessoa(outro_id)
        if pessoa.falecido_antes_de(self.data_abertura):
            return None
        return pessoa

    def regime_de_bens(self) -> RegimeBens | None:
        vinculo = self.vinculo_conjugal_vigente()
        if vinculo is None:
            return None
        if vinculo.regime is not None:
            return vinculo.regime
        if vinculo.situacao is SituacaoConjugal.UNIAO_ESTAVEL:
            # Regime supletivo da união estável (art. 1.725).
            return RegimeBens.COMUNHAO_PARCIAL
        return None

    # ---------- consultas sucessórias ----------

    def descendentes_diretos(self) -> list[Pessoa]:
        return self.filhos_de(self.autor_id)

    def e_filho_comum(self, filho_id: str) -> bool:
        """Filho comum ao autor e ao cônjuge sobrevivente.

        Determina a incidência do piso de 1/4 do art. 1.832. Derivado do grafo:
        basta o filho ter vínculo de filiação com ambos.
        """
        conjuge = self.conjuge_sobrevivente()
        if conjuge is None:
            return False
        ids_genitores = {p.id for p in self.genitores_de(filho_id)}
        return conjuge.id in ids_genitores

    def ascendentes_por_grau(self) -> dict[int, list[Pessoa]]:
        """Ascendentes vivos agrupados por grau (1 = pais, 2 = avós, ...)."""
        resultado: dict[int, list[Pessoa]] = {}
        nivel = [self.autor_id]
        grau = 0
        vistos = {self.autor_id}
        while nivel:
            grau += 1
            proximo: list[str] = []
            for pessoa_id in nivel:
                for genitor in self.genitores_de(pessoa_id):
                    if genitor.id in vistos:
                        continue
                    vistos.add(genitor.id)
                    proximo.append(genitor.id)
                    if not genitor.falecido_antes_de(self.data_abertura):
                        resultado.setdefault(grau, []).append(genitor)
            nivel = proximo
        return resultado

    def linha_do_ascendente(self, ascendente_id: str) -> str | None:
        """'paterna' ou 'materna' — para o rateio do art. 1.836, §2º."""
        pais = self.genitores_de(self.autor_id)
        for pai in pais:
            if pai.id == ascendente_id or self._e_ancestral(pai.id, ascendente_id):
                return "paterna" if pai.sexo is Sexo.MASCULINO else "materna"
        return None

    def _e_ancestral(self, base_id: str, candidato_id: str) -> bool:
        fila = [base_id]
        vistos = {base_id}
        while fila:
            atual = fila.pop()
            for genitor in self.genitores_de(atual):
                if genitor.id == candidato_id:
                    return True
                if genitor.id not in vistos:
                    vistos.add(genitor.id)
                    fila.append(genitor.id)
        return False

    def irmaos(self) -> list[Pessoa]:
        """Irmãos do autor — vivos ou pré-mortos (estes abrem representação)."""
        pais_do_autor = {p.id for p in self.genitores_de(self.autor_id)}
        if not pais_do_autor:
            return []
        vistos: dict[str, Pessoa] = {}
        for pai_id in pais_do_autor:
            for filho in self.filhos_de(pai_id):
                if filho.id != self.autor_id:
                    vistos.setdefault(filho.id, filho)
        return list(vistos.values())

    def e_irmao_bilateral(self, irmao_id: str) -> bool:
        """Bilateral = compartilha ambos os genitores (art. 1.841)."""
        pais_autor = {p.id for p in self.genitores_de(self.autor_id)}
        pais_irmao = {p.id for p in self.genitores_de(irmao_id)}
        return len(pais_autor & pais_irmao) >= 2

    def sobrinhos_de(self, irmao_id: str) -> list[Pessoa]:
        return self.filhos_de(irmao_id)

    def tios(self) -> list[Pessoa]:
        """Colaterais de 3º grau pela via ascendente: filhos dos avós, menos os pais."""
        pais = self.genitores_de(self.autor_id)
        ids_pais = {p.id for p in pais}
        vistos: dict[str, Pessoa] = {}
        for pai in pais:
            for avo in self.genitores_de(pai.id):
                for tio in self.filhos_de(avo.id):
                    if tio.id not in ids_pais:
                        vistos.setdefault(tio.id, tio)
        return list(vistos.values())

    def __iter__(self) -> Iterator[Pessoa]:
        return iter(self.pessoas.values())
