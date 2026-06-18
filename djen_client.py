"""Cliente para a API pública do DJEN (Diário de Justiça Eletrônico Nacional / CNJ)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from http_session import make_client

DJEN_BASE = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"

UFS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
]


def _digits(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r"\D", "", value) or None


def buscar_publicacoes(
    numero_oab: str | None = None,
    uf_oab: str | None = None,
    numero_processo: str | None = None,
    nome_parte: str | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    sigla_tribunal: str | None = None,
    pagina: int = 1,
    itens_por_pagina: int = 50,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Consulta o endpoint público de comunicações do DJEN.

    Retorna o JSON bruto da API. Use `coletar_todas_paginas` para iterar.
    """
    params: dict[str, Any] = {
        "pagina": pagina,
        "itensPorPagina": min(max(itens_por_pagina, 1), 100),
    }

    oab_num = _digits(numero_oab)
    if oab_num:
        params["numeroOab"] = oab_num
    if uf_oab:
        params["ufOab"] = uf_oab.strip().upper()
    if numero_processo:
        params["numeroProcesso"] = _digits(numero_processo)
    if nome_parte and nome_parte.strip():
        params["nomeParte"] = nome_parte.strip()
    if sigla_tribunal:
        params["siglaTribunal"] = sigla_tribunal.strip().upper()
    if data_inicio:
        params["dataDisponibilizacaoInicio"] = data_inicio.isoformat()
    if data_fim:
        params["dataDisponibilizacaoFim"] = data_fim.isoformat()

    with make_client(timeout=timeout) as client:
        r = client.get(DJEN_BASE, params=params)
        r.raise_for_status()
        return r.json()


def coletar_todas_paginas(
    max_paginas: int = 10,
    itens_por_pagina: int = 100,
    **filtros: Any,
) -> list[dict[str, Any]]:
    """Itera pelas páginas até esgotar resultados ou atingir o limite."""
    todos: list[dict[str, Any]] = []
    for pagina in range(1, max_paginas + 1):
        data = buscar_publicacoes(
            pagina=pagina,
            itens_por_pagina=itens_por_pagina,
            **filtros,
        )
        items = data.get("items") or []
        if not items:
            break
        todos.extend(items)
        if len(items) < itens_por_pagina:
            break
    return todos


def normalizar_publicacao(item: dict[str, Any]) -> dict[str, Any]:
    """Achata uma publicação do DJEN para uso em tabela."""
    advs = item.get("destinatarioadvogados") or []
    advogados = ", ".join(
        f"{a.get('advogado', {}).get('nome', '')} (OAB {a.get('advogado', {}).get('numero_oab', '')}/{a.get('advogado', {}).get('uf_oab', '')})"
        for a in advs
        if a.get("advogado")
    )
    partes = ", ".join(
        d.get("nome", "")
        for d in (item.get("destinatarios") or [])
        if d.get("nome")
    )
    return {
        "id": item.get("id"),
        "data": item.get("data_disponibilizacao"),
        "tribunal": item.get("siglaTribunal"),
        "orgao": item.get("nomeOrgao"),
        "tipo": item.get("tipoComunicacao") or item.get("tipoDocumento"),
        "processo": item.get("numero_processo") or item.get("numeroprocessocommascara"),
        "classe": item.get("nomeClasse"),
        "advogados": advogados,
        "partes": partes,
        "meio": item.get("meio"),
        "link": item.get("link"),
        "texto": item.get("texto") or "",
    }
