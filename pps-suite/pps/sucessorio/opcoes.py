"""Parâmetros controversos — decisão explícita do consultor.

Princípio do projeto: onde a lei não é cogente ou a doutrina diverge, o motor
**não decide em silêncio**. Ele oferece a opção, adota um padrão declarado e
registra a escolha na memória de cálculo, para que o parecer possa dizer qual
entendimento foi adotado.
"""

from __future__ import annotations

from dataclasses import dataclass

from pps.models.enums import (
    BaseColacao,
    ModoConcorrenciaParcial,
    ModoPiso1832,
)


@dataclass(frozen=True)
class OpcoesSucessorias:
    base_colacao: BaseColacao = BaseColacao.MERCADO
    """Valor da doação trazida à colação.

    Padrão MERCADO. O art. 2.004 aponta para o valor do tempo da doação; o
    art. 639, parágrafo único, do CPC/2015 e parte da jurisprudência apontam
    para o valor atual.
    """

    piso_conjuge_1832: ModoPiso1832 = ModoPiso1832.SOMENTE_COMUNS
    """Piso de 1/4 do cônjuge na filiação híbrida.

    Padrão SOMENTE_COMUNS — o piso só incide se todos os descendentes com que
    concorre forem comuns (Enunciado 527 da CJF).
    """

    concorrencia_comunhao_parcial: ModoConcorrenciaParcial = (
        ModoConcorrenciaParcial.SOMENTE_PARTICULARES
    )
    """Base sobre a qual o cônjuge concorre na comunhão parcial.

    Padrão SOMENTE_PARTICULARES (STJ, REsp 1.368.123/SP).
    """

    conjuge_colaciona: bool = False
    """Se doações ao cônjuge são trazidas à colação.

    O art. 2.002 impõe o dever aos descendentes. A extensão ao cônjuge é
    controvertida; padrão do motor: não colaciona.
    """

    sumula_377_separacao_obrigatoria: bool = False
    """Meação dos aquestos no regime da separação obrigatória (Súmula 377/STF).

    Padrão desligado. Ligado, o sobrevivente meia os bens de origem COMUM,
    ainda que não concorra à herança.
    """

    separado_de_fato_herda: bool = False
    """Se o cônjuge separado de fato mantém direito sucessório (art. 1.830).

    Padrão desligado. A situação SEPARADO_DE_FATO já não convoca à sucessão;
    esta opção existe para o caso de o consultor sustentar a exceção do
    art. 1.830 (separação há menos de dois anos, ou sem culpa do sobrevivente).
    """

    def descricao(self) -> dict[str, str]:
        """Resumo textual para carimbar no parecer."""
        return {
            "Base de colação": self.base_colacao.value,
            "Piso do art. 1.832": self.piso_conjuge_1832.value,
            "Concorrência na comunhão parcial": self.concorrencia_comunhao_parcial.value,
            "Cônjuge colaciona": "sim" if self.conjuge_colaciona else "não",
            "Súmula 377/STF": "aplicada" if self.sumula_377_separacao_obrigatoria else "não aplicada",
            "Separado de fato herda": "sim" if self.separado_de_fato_herda else "não",
        }
