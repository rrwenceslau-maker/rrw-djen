"""Sessão HTTP central que usa a cadeia de certificados do sistema operacional.

Resolve falhas de TLS quando há antivírus / proxy corporativo injetando CA
próprio (cenário comum em Windows).
"""

from __future__ import annotations

import ssl

import httpx
import truststore

_ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def make_client(timeout: float = 60.0) -> httpx.Client:
    return httpx.Client(timeout=timeout, verify=_ctx)
