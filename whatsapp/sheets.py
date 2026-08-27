"""Cliente da Google Sheets API v4 (REST direto, via httpx/truststore).

O escopo `drive.file` basta: a Sheets API aceita esse escopo para planilhas
criadas pelo próprio app, que é o caso da planilha do CRM.
"""

from __future__ import annotations

from typing import Any

import httpx

from http_session import make_client

from .google_oauth import TokenProvider

API = "https://sheets.googleapis.com/v4/spreadsheets"


class SheetsError(RuntimeError):
    pass


class SheetsClient:
    def __init__(self, tokens: TokenProvider, timeout: float = 60.0) -> None:
        self.tokens = tokens
        self.timeout = timeout

    def _request(self, metodo: str, url: str, **kwargs: Any) -> dict[str, Any]:
        headers = {**self.tokens.headers(), **kwargs.pop("headers", {})}
        with make_client(timeout=self.timeout) as client:
            try:
                r = client.request(metodo, url, headers=headers, **kwargs)
            except httpx.HTTPError as exc:
                raise SheetsError(f"falha de rede na Sheets API: {exc}") from exc
        if r.status_code >= 400:
            raise SheetsError(f"Sheets API {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else {}

    # --- criação ---

    def criar(self, titulo: str, abas: list[str]) -> dict[str, Any]:
        return self._request(
            "POST",
            API,
            json={
                "properties": {"title": titulo, "locale": "pt_BR"},
                "sheets": [{"properties": {"title": aba}} for aba in abas],
            },
        )

    def congelar_cabecalho(self, planilha_id: str) -> None:
        """Congela a primeira linha de todas as abas e aplica negrito."""
        meta = self._request("GET", f"{API}/{planilha_id}", params={"fields": "sheets.properties"})
        pedidos: list[dict[str, Any]] = []
        for aba in meta.get("sheets", []):
            sheet_id = aba["properties"]["sheetId"]
            pedidos.append(
                {
                    "updateSheetProperties": {
                        "properties": {
                            "sheetId": sheet_id,
                            "gridProperties": {"frozenRowCount": 1},
                        },
                        "fields": "gridProperties.frozenRowCount",
                    }
                }
            )
            pedidos.append(
                {
                    "repeatCell": {
                        "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold",
                    }
                }
            )
        if pedidos:
            self._request(
                "POST", f"{API}/{planilha_id}:batchUpdate", json={"requests": pedidos}
            )

    # --- leitura e escrita ---

    def ler(self, planilha_id: str, intervalo: str) -> list[list[str]]:
        dados = self._request("GET", f"{API}/{planilha_id}/values/{intervalo}")
        return dados.get("values", []) or []

    def acrescentar(self, planilha_id: str, aba: str, linhas: list[list[Any]]) -> dict[str, Any]:
        return self._request(
            "POST",
            f"{API}/{planilha_id}/values/{aba}!A1:append",
            params={
                "valueInputOption": "USER_ENTERED",
                "insertDataOption": "INSERT_ROWS",
            },
            json={"values": linhas},
        )

    def atualizar(self, planilha_id: str, intervalo: str, linhas: list[list[Any]]) -> dict[str, Any]:
        return self._request(
            "PUT",
            f"{API}/{planilha_id}/values/{intervalo}",
            params={"valueInputOption": "USER_ENTERED"},
            json={"values": linhas},
        )

    def titulo(self, planilha_id: str) -> str:
        dados = self._request(
            "GET", f"{API}/{planilha_id}", params={"fields": "properties.title"}
        )
        return (dados.get("properties") or {}).get("title", "")
