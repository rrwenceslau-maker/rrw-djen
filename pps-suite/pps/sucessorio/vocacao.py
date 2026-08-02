"""Ordem de vocação hereditária (arts. 1.829 a 1.844).

Determina **quem é chamado** e **em que fração da herança**. Não trata de
valores: devolve frações exatas (``Fraction``), que só depois são convertidas em
dinheiro. Isso mantém o cálculo livre de erro de arredondamento e torna cada
regra testável isoladamente.
"""

from __future__ import annotations

from fractions import Fraction

from pps.core.money import Dinheiro
from pps.core.trace import Trace
from pps.models.enums import (
    ClasseSucessoria,
    ModoConcorrenciaParcial,
    ModoPiso1832,
    RegimeBens,
    TituloSucessorio,
)
from pps.models.familia import Familia
from pps.sucessorio.estirpe import Cabeca, cabecas_descendentes
from pps.sucessorio.opcoes import OpcoesSucessorias
from pps.sucessorio.resultado import Chamado, Vocacao

UM_QUARTO = Fraction(1, 4)


# --------------------------------------------------------------------------
# Concorrência do cônjuge com descendentes (art. 1.829, I)
# --------------------------------------------------------------------------


def conjuge_concorre_com_descendentes(
    familia: Familia, tem_bens_particulares: bool, trace: Trace
) -> bool:
    """O art. 1.829, I, exclui a concorrência em três hipóteses.

    Comunhão universal e separação obrigatória excluem sempre. Comunhão parcial
    exclui apenas quando o autor **não** deixou bens particulares. Note que a
    separação *convencional* não está na lista de exclusões — o cônjuge concorre.
    """
    regime = familia.regime_de_bens()
    if regime is None:
        return False

    if regime is RegimeBens.COMUNHAO_UNIVERSAL:
        trace.registrar(
            "Cônjuge não concorre com descendentes — comunhão universal",
            fundamento="CC, art. 1.829, I",
            resultado="apenas meação",
        )
        return False

    if regime is RegimeBens.SEPARACAO_OBRIGATORIA:
        trace.registrar(
            "Cônjuge não concorre com descendentes — separação obrigatória",
            fundamento="CC, art. 1.829, I, c/c art. 1.641",
            resultado="excluído da concorrência",
        )
        return False

    if regime is RegimeBens.COMUNHAO_PARCIAL and not tem_bens_particulares:
        trace.registrar(
            "Cônjuge não concorre — comunhão parcial sem bens particulares do autor",
            fundamento="CC, art. 1.829, I, parte final",
            resultado="apenas meação",
        )
        return False

    trace.registrar(
        f"Cônjuge concorre com os descendentes — regime de {regime.value}",
        fundamento="CC, art. 1.829, I",
        resultado="concorre",
    )
    return True


def _piso_aplicavel(
    familia: Familia, cabecas: list[Cabeca], opcoes: OpcoesSucessorias, trace: Trace
) -> Fraction:
    """Piso do art. 1.832, se cabível. Zero significa "sem piso"."""
    comuns = [c for c in cabecas if familia.e_filho_comum(c.titular_id)]
    total = len(cabecas)

    if not comuns:
        trace.registrar(
            "Piso de 1/4 não incide — nenhum descendente é comum ao cônjuge",
            fundamento="CC, art. 1.832, parte final",
            resultado="sem piso",
        )
        return Fraction(0)

    if len(comuns) == total:
        trace.registrar(
            "Piso de 1/4 incide — o cônjuge é ascendente de todos os concorrentes",
            fundamento="CC, art. 1.832",
            resultado="1/4",
        )
        return UM_QUARTO

    # Filiação híbrida: a lei não resolve, a doutrina diverge.
    if opcoes.piso_conjuge_1832 is ModoPiso1832.SOMENTE_COMUNS:
        trace.registrar(
            f"Filiação híbrida ({len(comuns)} comuns de {total}) — piso afastado",
            fundamento="CC, art. 1.832; Enunciado 527 da CJF (opção do consultor)",
            resultado="sem piso",
        )
        return Fraction(0)

    if opcoes.piso_conjuge_1832 is ModoPiso1832.SEMPRE:
        trace.registrar(
            f"Filiação híbrida ({len(comuns)} comuns de {total}) — piso integral",
            fundamento="CC, art. 1.832 (opção do consultor)",
            resultado="1/4",
        )
        return UM_QUARTO

    proporcional = UM_QUARTO * Fraction(len(comuns), total)
    trace.registrar(
        f"Filiação híbrida ({len(comuns)} comuns de {total}) — piso proporcional",
        fundamento="CC, art. 1.832 (construção doutrinária; opção do consultor)",
        formula="1/4 × comuns / total",
        resultado=str(proporcional),
    )
    return proporcional


def _divisao_com_conjuge(
    n_cabecas: int, piso: Fraction
) -> tuple[Fraction, Fraction]:
    """Frações (cônjuge, cada cabeça) numa massa em que o cônjuge concorre."""
    por_cabeca = Fraction(1, n_cabecas + 1)
    if piso > 0 and por_cabeca < piso:
        return piso, (1 - piso) / n_cabecas
    return por_cabeca, por_cabeca


# --------------------------------------------------------------------------
# Classe 1 — descendentes
# --------------------------------------------------------------------------


def _vocacao_descendentes(
    familia: Familia,
    cabecas: list[Cabeca],
    heranca: Dinheiro,
    parcela_particular: Dinheiro,
    opcoes: OpcoesSucessorias,
    trace: Trace,
) -> Vocacao:
    conjuge = familia.conjuge_sobrevivente()
    tem_particulares = parcela_particular.centavos > 0
    concorre = conjuge is not None and conjuge_concorre_com_descendentes(
        familia, tem_particulares, trace
    )
    n = len(cabecas)

    if not concorre:
        fracao_cabeca = Fraction(1, n)
        fracao_conjuge = Fraction(0)
        trace.registrar(
            f"Herança dividida entre {n} cabeça(s) na linha descendente",
            fundamento="CC, arts. 1.829, I, e 1.834",
            formula=f"1 / {n}",
            resultado=str(fracao_cabeca),
        )
    else:
        piso = _piso_aplicavel(familia, cabecas, opcoes, trace)
        regime = familia.regime_de_bens()
        restringe = (
            regime is RegimeBens.COMUNHAO_PARCIAL
            and opcoes.concorrencia_comunhao_parcial
            is ModoConcorrenciaParcial.SOMENTE_PARTICULARES
        )

        if restringe and heranca.centavos > 0:
            peso_particular = parcela_particular.proporcao_de(heranca)
            peso_comum = Fraction(1) - peso_particular
            conj_part, cabeca_part = _divisao_com_conjuge(n, piso)
            fracao_conjuge = peso_particular * conj_part
            fracao_cabeca = peso_particular * cabeca_part + peso_comum * Fraction(1, n)
            trace.registrar(
                "Concorrência restrita aos bens particulares do autor",
                fundamento="STJ, REsp 1.368.123/SP (opção do consultor)",
                formula="cônjuge concorre só sobre a parcela particular da herança",
                valores={
                    "parcela particular": parcela_particular.formatado(),
                    "herança": heranca.formatado(),
                },
                resultado=f"cônjuge {fracao_conjuge}; cada cabeça {fracao_cabeca}",
            )
        else:
            fracao_conjuge, fracao_cabeca = _divisao_com_conjuge(n, piso)
            trace.registrar(
                f"Cônjuge concorre com {n} cabeça(s) sobre toda a herança",
                fundamento="CC, arts. 1.829, I, e 1.832",
                formula=f"1 / ({n} + 1), observado o piso",
                resultado=f"cônjuge {fracao_conjuge}; cada cabeça {fracao_cabeca}",
            )

    chamados: list[Chamado] = []
    for cabeca in cabecas:
        for pessoa_id, interna in cabeca.participacoes.items():
            chamados.append(
                Chamado(
                    pessoa_id=pessoa_id,
                    nome=familia.pessoa(pessoa_id).nome,
                    titulo=(
                        TituloSucessorio.DESCENDENTE_POR_REPRESENTACAO
                        if cabeca.por_representacao
                        else TituloSucessorio.DESCENDENTE
                    ),
                    fracao=fracao_cabeca * interna,
                    representa=cabeca.titular_id if cabeca.por_representacao else None,
                )
            )

    classe = ClasseSucessoria.DESCENDENTES
    if conjuge is not None and fracao_conjuge > 0:
        classe = ClasseSucessoria.DESCENDENTES_COM_CONJUGE
        chamados.append(
            Chamado(
                pessoa_id=conjuge.id,
                nome=conjuge.nome,
                titulo=TituloSucessorio.CONJUGE_CONCORRENTE,
                fracao=fracao_conjuge,
            )
        )

    return Vocacao(
        classe=classe,
        chamados=tuple(chamados),
        justificativa="Primeira classe: descendentes (CC, art. 1.829, I).",
    )


# --------------------------------------------------------------------------
# Classe 2 — ascendentes
# --------------------------------------------------------------------------


def _vocacao_ascendentes(familia: Familia, trace: Trace) -> Vocacao:
    por_grau = familia.ascendentes_por_grau()
    grau = min(por_grau)
    ascendentes = por_grau[grau]
    conjuge = familia.conjuge_sobrevivente()

    trace.registrar(
        f"Segunda classe: {len(ascendentes)} ascendente(s) de {grau}º grau — "
        "o grau mais próximo exclui o mais remoto",
        fundamento="CC, art. 1.836, §1º",
        resultado=", ".join(a.nome for a in ascendentes),
    )

    if conjuge is not None:
        if grau == 1 and len(ascendentes) >= 2:
            fracao_conjuge = Fraction(1, 3)
            fundamento = "CC, art. 1.837, primeira parte"
        else:
            fracao_conjuge = Fraction(1, 2)
            fundamento = "CC, art. 1.837, segunda parte"
        trace.registrar(
            f"Cônjuge concorre com ascendente de {grau}º grau",
            fundamento=fundamento,
            resultado=str(fracao_conjuge),
        )
    else:
        fracao_conjuge = Fraction(0)

    resto = Fraction(1) - fracao_conjuge
    chamados: list[Chamado] = []

    linhas: dict[str, list] = {}
    for asc in ascendentes:
        linha = familia.linha_do_ascendente(asc.id) or "indeterminada"
        linhas.setdefault(linha, []).append(asc)

    if len(linhas) >= 2:
        trace.registrar(
            "Igualdade em grau e diversidade de linha: metade para cada linha",
            fundamento="CC, art. 1.836, §2º",
            formula=f"{resto} × 1/{len(linhas)} por linha",
        )
        quota_linha = resto / len(linhas)
        for membros in linhas.values():
            for asc in membros:
                chamados.append(
                    Chamado(
                        pessoa_id=asc.id,
                        nome=asc.nome,
                        titulo=TituloSucessorio.ASCENDENTE,
                        fracao=quota_linha / len(membros),
                    )
                )
    else:
        quota = resto / len(ascendentes)
        for asc in ascendentes:
            chamados.append(
                Chamado(
                    pessoa_id=asc.id,
                    nome=asc.nome,
                    titulo=TituloSucessorio.ASCENDENTE,
                    fracao=quota,
                )
            )

    classe = ClasseSucessoria.ASCENDENTES
    if conjuge is not None:
        classe = ClasseSucessoria.ASCENDENTES_COM_CONJUGE
        chamados.append(
            Chamado(
                pessoa_id=conjuge.id,
                nome=conjuge.nome,
                titulo=TituloSucessorio.CONJUGE_CONCORRENTE,
                fracao=fracao_conjuge,
            )
        )

    return Vocacao(
        classe=classe,
        chamados=tuple(chamados),
        justificativa="Segunda classe: ascendentes (CC, art. 1.829, II).",
    )


# --------------------------------------------------------------------------
# Classe 4 — colaterais até o 4º grau
# --------------------------------------------------------------------------


def _vocacao_colaterais(familia: Familia, trace: Trace) -> Vocacao:
    abertura = familia.data_abertura
    irmaos = familia.irmaos()
    vivos = [i for i in irmaos if not i.falecido_antes_de(abertura)]
    premortos_com_prole = [
        i
        for i in irmaos
        if i.falecido_antes_de(abertura) and familia.sobrinhos_de(i.id)
    ]

    def peso(irmao_id: str) -> Fraction:
        """Bilateral herda o dobro do unilateral."""
        return Fraction(2) if familia.e_irmao_bilateral(irmao_id) else Fraction(1)

    chamados: list[Chamado] = []

    if vivos:
        unidades: list[tuple[str, Fraction, dict[str, Fraction]]] = []
        for irmao in vivos:
            unidades.append((irmao.id, peso(irmao.id), {irmao.id: Fraction(1)}))
        for irmao in premortos_com_prole:
            sobrinhos = familia.sobrinhos_de(irmao.id)
            vivos_sob = [s for s in sobrinhos if not s.falecido_antes_de(abertura)]
            if not vivos_sob:
                continue
            quota = Fraction(1, len(vivos_sob))
            unidades.append(
                (irmao.id, peso(irmao.id), {s.id: quota for s in vivos_sob})
            )

        total_peso = sum((u[1] for u in unidades), Fraction(0))
        trace.registrar(
            f"Quarta classe: {len(unidades)} unidade(s) de irmãos; "
            "bilaterais concorrem em dobro com unilaterais",
            fundamento="CC, arts. 1.840 e 1.841",
            formula="peso do irmão / soma dos pesos",
            resultado=f"soma dos pesos = {total_peso}",
        )
        for titular_id, p, participacoes in unidades:
            representacao = titular_id not in participacoes
            for pessoa_id, interna in participacoes.items():
                chamados.append(
                    Chamado(
                        pessoa_id=pessoa_id,
                        nome=familia.pessoa(pessoa_id).nome,
                        titulo=TituloSucessorio.COLATERAL,
                        fracao=(p / total_peso) * interna,
                        representa=titular_id if representacao else None,
                    )
                )
        return Vocacao(
            classe=ClasseSucessoria.COLATERAIS,
            chamados=tuple(chamados),
            justificativa="Quarta classe: colaterais (CC, art. 1.829, IV).",
        )

    # Sem irmãos vivos: sobrinhos herdam por cabeça, com a proporção 2:1 entre
    # filhos de irmãos bilaterais e de unilaterais.
    sobrinhos: list[tuple[str, Fraction]] = []
    for irmao in premortos_com_prole:
        p = peso(irmao.id)
        for sobrinho in familia.sobrinhos_de(irmao.id):
            if not sobrinho.falecido_antes_de(abertura):
                sobrinhos.append((sobrinho.id, p))

    if sobrinhos:
        total_peso = sum((p for _, p in sobrinhos), Fraction(0))
        trace.registrar(
            f"Não há irmãos vivos: {len(sobrinhos)} sobrinho(s) herdam por cabeça",
            fundamento="CC, art. 1.843, §§1º e 2º",
            resultado=f"soma dos pesos = {total_peso}",
        )
        for pessoa_id, p in sobrinhos:
            chamados.append(
                Chamado(
                    pessoa_id=pessoa_id,
                    nome=familia.pessoa(pessoa_id).nome,
                    titulo=TituloSucessorio.COLATERAL,
                    fracao=p / total_peso,
                )
            )
        return Vocacao(
            classe=ClasseSucessoria.COLATERAIS,
            chamados=tuple(chamados),
            justificativa="Quarta classe: filhos de irmãos (CC, art. 1.843).",
        )

    tios = [t for t in familia.tios() if not t.falecido_antes_de(abertura)]
    if tios:
        quota = Fraction(1, len(tios))
        trace.registrar(
            f"Não há irmãos nem sobrinhos: {len(tios)} tio(s), por cabeça",
            fundamento="CC, arts. 1.840 e 1.843, caput",
            resultado=str(quota),
        )
        for tio in tios:
            chamados.append(
                Chamado(
                    pessoa_id=tio.id,
                    nome=tio.nome,
                    titulo=TituloSucessorio.COLATERAL,
                    fracao=quota,
                )
            )
        return Vocacao(
            classe=ClasseSucessoria.COLATERAIS,
            chamados=tuple(chamados),
            justificativa="Quarta classe: tios (CC, art. 1.843, caput).",
        )

    trace.registrar(
        "Não há herdeiros nas quatro classes: herança jacente",
        fundamento="CC, arts. 1.819 e 1.844",
        resultado="vacante",
    )
    return Vocacao(
        classe=ClasseSucessoria.VACANTE,
        chamados=(),
        justificativa="Sem herdeiros legítimos (CC, art. 1.844).",
    )


# --------------------------------------------------------------------------
# Entrada
# --------------------------------------------------------------------------


def calcular_vocacao(
    familia: Familia,
    heranca: Dinheiro,
    parcela_particular: Dinheiro,
    opcoes: OpcoesSucessorias,
    trace: Trace,
) -> Vocacao:
    """Percorre as classes do art. 1.829 e devolve os chamados com suas frações."""
    cabecas = cabecas_descendentes(familia)
    if cabecas:
        return _vocacao_descendentes(
            familia, cabecas, heranca, parcela_particular, opcoes, trace
        )

    if familia.ascendentes_por_grau():
        return _vocacao_ascendentes(familia, trace)

    conjuge = familia.conjuge_sobrevivente()
    if conjuge is not None:
        trace.registrar(
            f"Terceira classe: {conjuge.nome} herda a totalidade",
            fundamento="CC, arts. 1.829, III, e 1.838",
            resultado="1/1",
        )
        return Vocacao(
            classe=ClasseSucessoria.CONJUGE,
            chamados=(
                Chamado(
                    pessoa_id=conjuge.id,
                    nome=conjuge.nome,
                    titulo=TituloSucessorio.CONJUGE_EXCLUSIVO,
                    fracao=Fraction(1),
                ),
            ),
            justificativa="Terceira classe: cônjuge sobrevivente (CC, art. 1.829, III).",
        )

    return _vocacao_colaterais(familia, trace)
