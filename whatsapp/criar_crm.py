"""Cria a estrutura do CRM no seu Drive — rode uma vez, depois de autorizar.

    python -m whatsapp.criar_crm

Cria a pasta raiz e a planilha com as abas Contatos e Interacoes, e imprime os
dois IDs para colar no `.env`. É idempotente: rodar de novo reaproveita o que
já existe em vez de duplicar.
"""

from __future__ import annotations

import argparse
import sys

from .config import get_settings
from .crm import ABA_CONTATOS, ABA_INTERACOES, preparar_planilha
from .drive import MIME_PLANILHA, DriveClient, DriveError
from .google_oauth import GoogleAuthError, TokenProvider
from .sheets import SheetsClient, SheetsError


def main() -> None:
    parser = argparse.ArgumentParser(description="Cria a pasta e a planilha do CRM.")
    parser.add_argument(
        "--nome",
        default="CRM WhatsApp",
        help="nome da pasta raiz e da planilha (padrão: CRM WhatsApp)",
    )
    args = parser.parse_args()

    settings = get_settings()
    if not settings.gmail_configurado:
        sys.exit(
            "Credenciais do Google ausentes. Rode antes:\n"
            "  python -m whatsapp.autorizar_google --client-secrets client_secret.json"
        )

    tokens = TokenProvider(settings)
    drive = DriveClient(tokens)
    sheets = SheetsClient(tokens)

    try:
        pasta = drive.garantir_pasta(args.nome)
        print(f"Pasta raiz: {pasta['name']} ({pasta['id']})")

        existente = drive.buscar(args.nome, pai=pasta["id"], mimetype=MIME_PLANILHA)
        if existente:
            planilha_id = existente["id"]
            print(f"Planilha ja existia: {planilha_id}")
        else:
            criada = sheets.criar(args.nome, [ABA_CONTATOS, ABA_INTERACOES])
            planilha_id = criada["spreadsheetId"]
            # A Sheets API cria na raiz do Drive; movemos para a pasta do CRM.
            drive.mover(planilha_id, pasta["id"])
            print(f"Planilha criada: {planilha_id}")

        preparar_planilha(sheets, planilha_id)
    except (DriveError, SheetsError, GoogleAuthError) as exc:
        sys.exit(f"Falhou: {exc}")

    print("\n" + "=" * 60)
    print("Cole estas linhas no seu .env:\n")
    print(f"CRM_PLANILHA_ID={planilha_id}")
    print(f"CRM_PASTA_RAIZ_ID={pasta['id']}")
    print("=" * 60)
    print(f"\nPlanilha: https://docs.google.com/spreadsheets/d/{planilha_id}")
    print(f"Pasta:    https://drive.google.com/drive/folders/{pasta['id']}")


if __name__ == "__main__":
    main()
