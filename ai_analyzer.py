"""Análise de publicações jurídicas via Claude."""

from __future__ import annotations

from typing import Any

from anthropic import Anthropic

from http_session import make_client

MODELO_PADRAO = "claude-sonnet-4-6"


def _anthropic(api_key: str) -> Anthropic:
    return Anthropic(api_key=api_key, http_client=make_client(timeout=120.0))

PROMPT_SISTEMA = """Você é um assistente jurídico especializado em análise de
publicações do Diário de Justiça Eletrônico Nacional (DJEN) e dados processuais
do DataJud (CNJ).

Sua tarefa é ajudar advogados a triar rapidamente intimações, identificando:
1. Prazos processuais (com data e contagem em dias)
2. Tipo de ato (sentença, despacho, decisão, citação, intimação para audiência, etc.)
3. Ação requerida (cumprir, recorrer, contestar, comparecer, manifestar)
4. Urgência: ALTA (prazo ≤ 5 dias úteis, audiência iminente), MÉDIA (5-15 dias),
   BAIXA (informativo, sem prazo)

Seja objetivo, técnico e preciso. Não invente prazos — só cite o que está no texto.
Quando o texto for ambíguo, diga "verificar nos autos"."""


def analisar_publicacoes(
    publicacoes: list[dict[str, Any]],
    api_key: str,
    modelo: str = MODELO_PADRAO,
    max_publicacoes: int = 20,
) -> str:
    """Envia até `max_publicacoes` para o Claude e devolve análise em markdown."""
    if not publicacoes:
        return "_Nenhuma publicação para analisar._"

    selecionadas = publicacoes[:max_publicacoes]
    blocos = []
    for idx, p in enumerate(selecionadas, start=1):
        texto = (p.get("texto") or "")[:3000]
        blocos.append(
            f"### Publicação {idx}\n"
            f"- **Tribunal:** {p.get('tribunal', 'N/A')}\n"
            f"- **Órgão:** {p.get('orgao', 'N/A')}\n"
            f"- **Data:** {p.get('data', 'N/A')}\n"
            f"- **Tipo:** {p.get('tipo', 'N/A')}\n"
            f"- **Processo:** {p.get('processo', 'N/A')}\n"
            f"- **Classe:** {p.get('classe', 'N/A')}\n"
            f"- **Partes:** {p.get('partes', 'N/A')}\n"
            f"- **Texto:**\n{texto}\n"
        )

    user_msg = (
        f"Analise estas {len(selecionadas)} publicações e produza:\n\n"
        "1. **Resumo executivo** (3-5 bullets)\n"
        "2. **Tabela de prazos** (markdown): processo | data | prazo | urgência\n"
        "3. **Ações sugeridas** por publicação (numeradas)\n"
        "4. **Pontos de atenção** (riscos, ambiguidades)\n\n"
        f"PUBLICAÇÕES:\n\n{chr(10).join(blocos)}"
    )

    client = _anthropic(api_key)
    response = client.messages.create(
        model=modelo,
        max_tokens=4000,
        system=PROMPT_SISTEMA,
        messages=[{"role": "user", "content": user_msg}],
    )
    return response.content[0].text


def analisar_processo(
    processo: dict[str, Any],
    movimentos: list[dict[str, Any]],
    api_key: str,
    modelo: str = MODELO_PADRAO,
) -> str:
    """Gera um diagnóstico do processo a partir dos dados do DataJud."""
    movs_texto = "\n".join(
        f"- {m.get('data', 'N/A')}: [{m.get('codigo', '')}] {m.get('nome', '')}"
        f"{' — ' + m['complementos'] if m.get('complementos') else ''}"
        for m in movimentos[:80]
    ) or "_Sem movimentos registrados._"

    user_msg = (
        "Analise este processo do DataJud e produza um diagnóstico:\n\n"
        f"- **Número:** {processo.get('numero_processo')}\n"
        f"- **Tribunal:** {processo.get('tribunal')} ({processo.get('grau')})\n"
        f"- **Classe:** {processo.get('classe_nome')}\n"
        f"- **Órgão julgador:** {processo.get('orgao_julgador')}\n"
        f"- **Assuntos:** {processo.get('assuntos')}\n"
        f"- **Ajuizado em:** {processo.get('data_ajuizamento')}\n"
        f"- **Última atualização:** {processo.get('data_ultima_atualizacao')}\n\n"
        f"**Movimentos ({processo.get('qtd_movimentos')}):**\n{movs_texto}\n\n"
        "Forneça:\n"
        "1. **Status atual** (fase processual)\n"
        "2. **Linha do tempo** (eventos-chave)\n"
        "3. **Próximos passos prováveis**\n"
        "4. **Sinais de atenção** (paralisação, prescrição, etc.)"
    )

    client = _anthropic(api_key)
    response = client.messages.create(
        model=modelo,
        max_tokens=3000,
        system=PROMPT_SISTEMA,
        messages=[{"role": "user", "content": user_msg}],
    )
    return response.content[0].text
