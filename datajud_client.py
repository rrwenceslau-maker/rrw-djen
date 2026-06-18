"""Cliente para a API Pública do DataJud (CNJ).

Documentação: https://datajud-wiki.cnj.jus.br/api-publica/
"""

from __future__ import annotations

import re
from typing import Any

from http_session import make_client

DATAJUD_BASE = "https://api-publica.datajud.cnj.jus.br"
DATAJUD_API_KEY = (
    "cDZHYzlZa0JadVREZDJCendQbXY6SkJlTzNjLV9TRENyQk1RdnFKZGRQdw=="
)

TRIBUNAIS: dict[str, str] = {
    # Tribunais Superiores
    "STJ - Superior Tribunal de Justiça": "api_publica_stj",
    "TST - Tribunal Superior do Trabalho": "api_publica_tst",
    "TSE - Tribunal Superior Eleitoral": "api_publica_tse",
    "STM - Superior Tribunal Militar": "api_publica_stm",
    # Justiça Federal
    "TRF1 - Tribunal Regional Federal 1ª Região": "api_publica_trf1",
    "TRF2 - Tribunal Regional Federal 2ª Região": "api_publica_trf2",
    "TRF3 - Tribunal Regional Federal 3ª Região": "api_publica_trf3",
    "TRF4 - Tribunal Regional Federal 4ª Região": "api_publica_trf4",
    "TRF5 - Tribunal Regional Federal 5ª Região": "api_publica_trf5",
    "TRF6 - Tribunal Regional Federal 6ª Região": "api_publica_trf6",
    # Justiça Estadual
    "TJAC - Acre": "api_publica_tjac",
    "TJAL - Alagoas": "api_publica_tjal",
    "TJAP - Amapá": "api_publica_tjap",
    "TJAM - Amazonas": "api_publica_tjam",
    "TJBA - Bahia": "api_publica_tjba",
    "TJCE - Ceará": "api_publica_tjce",
    "TJDFT - Distrito Federal e Territórios": "api_publica_tjdft",
    "TJES - Espírito Santo": "api_publica_tjes",
    "TJGO - Goiás": "api_publica_tjgo",
    "TJMA - Maranhão": "api_publica_tjma",
    "TJMT - Mato Grosso": "api_publica_tjmt",
    "TJMS - Mato Grosso do Sul": "api_publica_tjms",
    "TJMG - Minas Gerais": "api_publica_tjmg",
    "TJPA - Pará": "api_publica_tjpa",
    "TJPB - Paraíba": "api_publica_tjpb",
    "TJPR - Paraná": "api_publica_tjpr",
    "TJPE - Pernambuco": "api_publica_tjpe",
    "TJPI - Piauí": "api_publica_tjpi",
    "TJRJ - Rio de Janeiro": "api_publica_tjrj",
    "TJRN - Rio Grande do Norte": "api_publica_tjrn",
    "TJRS - Rio Grande do Sul": "api_publica_tjrs",
    "TJRO - Rondônia": "api_publica_tjro",
    "TJRR - Roraima": "api_publica_tjrr",
    "TJSC - Santa Catarina": "api_publica_tjsc",
    "TJSP - São Paulo": "api_publica_tjsp",
    "TJSE - Sergipe": "api_publica_tjse",
    "TJTO - Tocantins": "api_publica_tjto",
    # Justiça do Trabalho
    **{
        f"TRT{i} - Tribunal Regional do Trabalho {i}ª Região": f"api_publica_trt{i}"
        for i in range(1, 25)
    },
    # Justiça Militar Estadual
    "TJMMG - Justiça Militar MG": "api_publica_tjmmg",
    "TJMRS - Justiça Militar RS": "api_publica_tjmrs",
    "TJMSP - Justiça Militar SP": "api_publica_tjmsp",
}


def _digits(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r"\D", "", value) or None


def _post(endpoint: str, body: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
    headers = {
        "Authorization": f"APIKey {DATAJUD_API_KEY}",
        "Content-Type": "application/json",
    }
    url = f"{DATAJUD_BASE}/{endpoint}/_search"
    with make_client(timeout=timeout) as client:
        r = client.post(url, json=body, headers=headers)
        r.raise_for_status()
        return r.json()


def consultar_processo(tribunal_alias: str, numero_processo: str) -> dict[str, Any]:
    """Busca um processo pelo número CNJ no índice do tribunal informado."""
    numero = _digits(numero_processo)
    if not numero:
        raise ValueError("Número de processo inválido")
    body = {
        "query": {"match": {"numeroProcesso": numero}},
        "size": 10,
    }
    return _post(tribunal_alias, body)


def buscar_por_parte(
    tribunal_alias: str,
    nome_parte: str,
    tamanho: int = 50,
) -> dict[str, Any]:
    """Busca processos por nome de parte (best-effort — depende da indexação do tribunal)."""
    body = {
        "query": {
            "match_phrase": {"partes.nome": nome_parte},
        },
        "size": min(max(tamanho, 1), 100),
    }
    return _post(tribunal_alias, body)


def buscar_por_classe(
    tribunal_alias: str,
    codigo_classe: int,
    tamanho: int = 50,
) -> dict[str, Any]:
    body = {
        "query": {"match": {"classe.codigo": codigo_classe}},
        "size": min(max(tamanho, 1), 100),
    }
    return _post(tribunal_alias, body)


def extrair_processo(hit: dict[str, Any]) -> dict[str, Any]:
    """Achata um hit do DataJud para uma estrutura plana de uso direto."""
    src = hit.get("_source", {})
    classe = src.get("classe") or {}
    orgao = src.get("orgaoJulgador") or {}
    assuntos = src.get("assuntos") or []
    movimentos = src.get("movimentos") or []
    return {
        "numero_processo": src.get("numeroProcesso"),
        "tribunal": src.get("tribunal"),
        "grau": src.get("grau"),
        "data_ajuizamento": src.get("dataAjuizamento"),
        "data_ultima_atualizacao": src.get("dataHoraUltimaAtualizacao"),
        "classe_codigo": classe.get("codigo"),
        "classe_nome": classe.get("nome"),
        "orgao_julgador": orgao.get("nome"),
        "orgao_codigo": orgao.get("codigo"),
        "assuntos": "; ".join(
            f"{a.get('nome', '')} ({a.get('codigo', '')})" for a in assuntos
        ),
        "qtd_movimentos": len(movimentos),
        "movimentos": movimentos,
        "nivel_sigilo": src.get("nivelSigilo"),
        "formato": (src.get("formato") or {}).get("nome"),
        "sistema": (src.get("sistema") or {}).get("nome"),
    }


def extrair_movimentos(hit: dict[str, Any]) -> list[dict[str, Any]]:
    src = hit.get("_source", {})
    movimentos = src.get("movimentos") or []
    saida = []
    for m in movimentos:
        complementos = m.get("complementosTabelados") or []
        saida.append(
            {
                "data": m.get("dataHora"),
                "codigo": m.get("codigo"),
                "nome": m.get("nome"),
                "complementos": "; ".join(
                    f"{c.get('nome', '')}: {c.get('descricao', '')}"
                    for c in complementos
                ),
            }
        )
    return saida
