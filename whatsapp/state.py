"""Estado leve em arquivo JSON (última listagem por chat, ids já notificados).

Não é banco de dados: é um dicionário persistido com escrita atômica e um
lock de processo. Suficiente para uma instância única do serviço.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()


class Store:
    def __init__(self, caminho: Path) -> None:
        self.caminho = Path(caminho)
        self._cache: dict[str, Any] | None = None

    def _carregar(self) -> dict[str, Any]:
        if self._cache is None:
            try:
                self._cache = json.loads(self.caminho.read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                self._cache = {}
        return self._cache

    def _salvar(self) -> None:
        dados = self._carregar()
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(self.caminho.suffix + ".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.caminho)

    def get(self, chave: str, padrao: Any = None) -> Any:
        with _lock:
            return self._carregar().get(chave, padrao)

    def set(self, chave: str, valor: Any) -> None:
        with _lock:
            self._carregar()[chave] = valor
            self._salvar()

    # --- helpers de domínio ---

    def salvar_listagem(self, jid: str, ids: list[str]) -> None:
        """Guarda os ids do Gmail da última listagem enviada para um chat."""
        self.set(f"listagem:{jid}", ids)

    def id_por_indice(self, jid: str, indice: int) -> str | None:
        """Converte o número que o usuário digitou (1-based) em id do Gmail."""
        ids: list[str] = self.get(f"listagem:{jid}", []) or []
        if 1 <= indice <= len(ids):
            return ids[indice - 1]
        return None

    def marcar_notificados(self, ids: list[str], limite: int = 500) -> None:
        vistos: list[str] = self.get("gmail_notificados", []) or []
        vistos.extend(i for i in ids if i not in vistos)
        self.set("gmail_notificados", vistos[-limite:])

    def ja_notificado(self, msg_id: str) -> bool:
        return msg_id in (self.get("gmail_notificados", []) or [])
