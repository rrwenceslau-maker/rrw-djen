"""Vocabulário do domínio.

Enums de string para que o JSON salvo seja legível por humanos e revisável por
outro advogado sem precisar do programa.
"""

from __future__ import annotations

from enum import StrEnum


class Sexo(StrEnum):
    FEMININO = "feminino"
    MASCULINO = "masculino"
    NAO_INFORMADO = "nao_informado"


class RegimeBens(StrEnum):
    """Regimes de bens relevantes para meação e para o art. 1.829, I."""

    COMUNHAO_PARCIAL = "comunhao_parcial"
    COMUNHAO_UNIVERSAL = "comunhao_universal"
    SEPARACAO_CONVENCIONAL = "separacao_convencional"
    SEPARACAO_OBRIGATORIA = "separacao_obrigatoria"
    PARTICIPACAO_FINAL_AQUESTOS = "participacao_final_aquestos"


class SituacaoConjugal(StrEnum):
    """Situação do vínculo na data da abertura da sucessão.

    Só CASADO e UNIAO_ESTAVEL geram direito sucessório. SEPARADO_DE_FATO é
    controverso (art. 1.830 — separação de fato há mais de dois anos, salvo
    prova de que a convivência se tornara impossível sem culpa do sobrevivente);
    o motor trata a hipótese por opção explícita do consultor.
    """

    CASADO = "casado"
    UNIAO_ESTAVEL = "uniao_estavel"
    SEPARADO_DE_FATO = "separado_de_fato"
    SEPARADO_JUDICIALMENTE = "separado_judicialmente"
    DIVORCIADO = "divorciado"
    VIUVO = "viuvo"
    NAMORO = "namoro"
    EX_COMPANHEIRO = "ex_companheiro"


class TipoVinculo(StrEnum):
    FILIACAO = "filiacao"
    CONJUGAL = "conjugal"
    IRMANDADE = "irmandade"


class OrigemFiliacao(StrEnum):
    """Não altera direitos sucessórios (CF art. 227, §6º) — serve ao genograma."""

    BIOLOGICA = "biologica"
    ADOTIVA = "adotiva"
    SOCIOAFETIVA = "socioafetiva"


class NaturezaBem(StrEnum):
    IMOVEL_URBANO = "imovel_urbano"
    IMOVEL_RURAL = "imovel_rural"
    PARTICIPACAO_SOCIETARIA = "participacao_societaria"
    APLICACAO_FINANCEIRA = "aplicacao_financeira"
    VEICULO = "veiculo"
    SEMOVENTE = "semovente"
    OUTRO = "outro"


class OrigemBem(StrEnum):
    """Determina se o bem entra na meação.

    COMUM  — aquesto: adquirido onerosamente na constância do casamento.
    PARTICULAR — anterior ao casamento, ou recebido por doação/herança.
    """

    COMUM = "comum"
    PARTICULAR = "particular"


class ClasseSucessoria(StrEnum):
    DESCENDENTES = "descendentes"
    DESCENDENTES_COM_CONJUGE = "descendentes_com_conjuge"
    ASCENDENTES = "ascendentes"
    ASCENDENTES_COM_CONJUGE = "ascendentes_com_conjuge"
    CONJUGE = "conjuge"
    COLATERAIS = "colaterais"
    VACANTE = "vacante"


class TituloSucessorio(StrEnum):
    """Por que a pessoa recebe — muda a natureza do quinhão no parecer."""

    MEACAO = "meacao"
    DESCENDENTE = "descendente"
    DESCENDENTE_POR_REPRESENTACAO = "descendente_por_representacao"
    ASCENDENTE = "ascendente"
    CONJUGE_CONCORRENTE = "conjuge_concorrente"
    CONJUGE_EXCLUSIVO = "conjuge_exclusivo"
    COLATERAL = "colateral"
    LEGATARIO = "legatario"


class BaseColacao(StrEnum):
    """Base de cálculo da doação trazida à colação — decisão do consultor.

    O art. 2.004 manda usar o valor do tempo da doação; o parágrafo único do
    art. 639 do CPC/2015 e parte relevante da jurisprudência apontam para o
    valor atual. O motor não escolhe: oferece e registra.
    """

    HISTORICO = "historico"
    MERCADO = "mercado"


class ModoPiso1832(StrEnum):
    """Aplicação do piso de 1/4 do cônjuge na filiação híbrida.

    A lei garante o piso "se for ascendente dos herdeiros com que concorrer".
    Na filiação híbrida (filhos comuns + exclusivos do falecido) a doutrina
    diverge. Padrão do motor: SOMENTE_COMUNS (Enunciado 527 da CJF).
    """

    SOMENTE_COMUNS = "somente_comuns"
    SEMPRE = "sempre"
    PROPORCIONAL = "proporcional"


class ModoConcorrenciaParcial(StrEnum):
    """Sobre o que o cônjuge concorre na comunhão parcial com bens particulares.

    TODA_HERANCA — concorre sobre todo o acervo hereditário.
    SOMENTE_PARTICULARES — concorre apenas sobre os bens particulares
        (STJ, REsp 1.368.123/SP, Segunda Seção).
    """

    TODA_HERANCA = "toda_heranca"
    SOMENTE_PARTICULARES = "somente_particulares"


class Severidade(StrEnum):
    INFO = "info"
    ATENCAO = "atencao"
    VIOLACAO = "violacao"
