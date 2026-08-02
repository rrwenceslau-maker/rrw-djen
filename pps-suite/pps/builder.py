"""Construtor fluente de casos — para testes e para carregar YAML/JSON.

Montar um grafo familiar à mão é verboso. Este builder existe para que um caso
golden caiba em dez linhas legíveis, o que é condição para a suíte de testes
crescer até as dezenas de casos que o motor precisa ter.
"""

from __future__ import annotations

from datetime import date

from pps.core.money import Dinheiro
from pps.models.enums import (
    NaturezaBem,
    OrigemBem,
    RegimeBens,
    Sexo,
    SituacaoConjugal,
    TipoVinculo,
)
from pps.models.familia import Familia, Pessoa, Vinculo
from pps.models.patrimonio import Acervo, Bem, Divida, DoacaoEmVida, Legado

OBITO_PADRAO = date(2026, 1, 1)


class CasoBuilder:
    """Monta família e acervo com o mínimo de cerimônia."""

    def __init__(
        self,
        autor: str = "autor",
        *,
        obito: date | None = OBITO_PADRAO,
        sexo: Sexo = Sexo.NAO_INFORMADO,
    ) -> None:
        self.familia = Familia(autor_id=autor)
        self.familia.adicionar(Pessoa(id=autor, nome=autor, sexo=sexo, obito=obito))
        self.acervo = Acervo()
        self._conjuge_id: str | None = None

    # ---------- pessoas ----------

    def _garantir(self, pessoa_id: str, **kwargs) -> Pessoa:
        if pessoa_id in self.familia.pessoas:
            return self.familia.pessoa(pessoa_id)
        return self.familia.adicionar(
            Pessoa(id=pessoa_id, nome=kwargs.pop("nome", pessoa_id), **kwargs)
        )

    def conjuge(
        self,
        pessoa_id: str = "conjuge",
        *,
        regime: RegimeBens = RegimeBens.COMUNHAO_PARCIAL,
        situacao: SituacaoConjugal = SituacaoConjugal.CASADO,
        obito: date | None = None,
    ) -> "CasoBuilder":
        self._garantir(pessoa_id, obito=obito)
        self.familia.ligar(
            Vinculo(
                tipo=TipoVinculo.CONJUGAL,
                de=self.familia.autor_id,
                para=pessoa_id,
                regime=regime,
                situacao=situacao,
            )
        )
        self._conjuge_id = pessoa_id
        return self

    def filho(
        self,
        pessoa_id: str,
        *,
        de: str | None = None,
        comum: bool = True,
        obito: date | None = None,
    ) -> "CasoBuilder":
        """Adiciona descendente. ``comum=True`` o vincula também ao cônjuge."""
        pai = de or self.familia.autor_id
        self._garantir(pessoa_id, obito=obito)
        self.familia.ligar(
            Vinculo(tipo=TipoVinculo.FILIACAO, de=pai, para=pessoa_id)
        )
        if comum and pai == self.familia.autor_id and self._conjuge_id:
            self.familia.ligar(
                Vinculo(
                    tipo=TipoVinculo.FILIACAO, de=self._conjuge_id, para=pessoa_id
                )
            )
        return self

    def genitor(
        self,
        pessoa_id: str,
        *,
        de: str | None = None,
        sexo: Sexo = Sexo.NAO_INFORMADO,
        obito: date | None = None,
    ) -> "CasoBuilder":
        filho = de or self.familia.autor_id
        self._garantir(pessoa_id, sexo=sexo, obito=obito)
        self.familia.ligar(
            Vinculo(tipo=TipoVinculo.FILIACAO, de=pessoa_id, para=filho)
        )
        return self

    def irmao(
        self,
        pessoa_id: str,
        *,
        bilateral: bool = True,
        obito: date | None = None,
    ) -> "CasoBuilder":
        """Cria o irmão ligando-o aos genitores já cadastrados do autor."""
        pais = self.familia.genitores_de(self.familia.autor_id)
        if not pais:
            raise ValueError("cadastre ao menos um genitor do autor antes dos irmãos")
        self._garantir(pessoa_id, obito=obito)
        alvos = pais if bilateral else pais[:1]
        for pai in alvos:
            self.familia.ligar(
                Vinculo(tipo=TipoVinculo.FILIACAO, de=pai.id, para=pessoa_id)
            )
        return self

    # ---------- patrimônio ----------

    def bem(
        self,
        valor: str | int,
        *,
        id: str | None = None,
        origem: OrigemBem = OrigemBem.COMUM,
        natureza: NaturezaBem = NaturezaBem.OUTRO,
        indivisivel: bool = False,
        descricao: str = "",
    ) -> "CasoBuilder":
        bem_id = id or f"bem_{len(self.acervo.bens) + 1}"
        self.acervo.bens.append(
            Bem(
                id=bem_id,
                descricao=descricao or bem_id,
                valor_mercado=Dinheiro(valor),
                origem=origem,
                natureza=natureza,
                indivisivel=indivisivel,
            )
        )
        return self

    def divida(self, valor: str | int, *, descricao: str = "dívida") -> "CasoBuilder":
        self.acervo.dividas.append(
            Divida(
                id=f"div_{len(self.acervo.dividas) + 1}",
                descricao=descricao,
                valor=Dinheiro(valor),
            )
        )
        return self

    def funeral(self, valor: str | int) -> "CasoBuilder":
        self.acervo.despesas_funeral = Dinheiro(valor)
        return self

    def doacao(
        self,
        donatario_id: str,
        valor: str | int,
        *,
        historico: str | int | None = None,
        dispensada: bool = False,
    ) -> "CasoBuilder":
        self.acervo.doacoes.append(
            DoacaoEmVida(
                id=f"doa_{len(self.acervo.doacoes) + 1}",
                donatario_id=donatario_id,
                descricao=f"doação a {donatario_id}",
                valor_mercado=Dinheiro(valor),
                valor_historico=Dinheiro(historico) if historico is not None else None,
                dispensada_de_colacao=dispensada,
            )
        )
        return self

    def legado(self, beneficiario_id: str, valor: str | int) -> "CasoBuilder":
        self._garantir(beneficiario_id)
        self.acervo.legados.append(
            Legado(
                id=f"leg_{len(self.acervo.legados) + 1}",
                beneficiario_id=beneficiario_id,
                descricao=f"legado a {beneficiario_id}",
                valor=Dinheiro(valor),
            )
        )
        return self

    def construir(self) -> tuple[Familia, Acervo]:
        return self.familia, self.acervo
