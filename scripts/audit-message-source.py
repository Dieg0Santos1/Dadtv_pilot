"""Read-only count of WhatsApp text available for a possible real-data audit.

This does not certify that messages are from customers or authorized for reuse.
It never prints a phone, message, provider identifier, or credential.
"""

import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", type=Path, default=Path(r"C:\DadTvPlay-Pilot\backend\.env"))
    args = parser.parse_args()
    config = dotenv_values(args.env)
    db_path = Path(config.get("BOT_DATABASE_PATH") or "")
    if not db_path.is_absolute():
        db_path = args.env.parent / db_path
    if not db_path.is_file():
        raise SystemExit("No se encontro el SQLite operativo de la VM.")
    account_phone = (
        config.get("WASENDER_ACCOUNT_PHONE") if config.get("BOT_PROVIDER") == "wasender"
        else config.get("WAMUNDO_ACCOUNT_ID")
    )
    account = f"{config.get('TENANT_ID')}:{config.get('BOT_PROVIDER')}:{account_phone}"
    excluded = tuple(
        value.strip().lstrip("+") for value in
        (config.get("BOT_ALLOWED_PHONES") or "").split(",") if value.strip()
    )
    db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        query = (
            "SELECT COUNT(*),COUNT(DISTINCT phone),MIN(received_at),MAX(received_at) "
            "FROM inbox WHERE account=? AND status='done' AND attachment=0 "
            "AND TRIM(message)<>''"
        )
        all_rows = db.execute(query, (account,)).fetchone()
        if excluded:
            placeholders = ",".join("?" for _ in excluded)
            other_rows = db.execute(
                query + f" AND phone NOT IN ({placeholders})", (account, *excluded)
            ).fetchone()
        else:
            other_rows = all_rows
    finally:
        db.close()

    def period(rows):
        if rows[2] is None:
            return "sin fechas"
        return " a ".join(
            datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m")
            for value in (rows[2], rows[3])
        )

    print(f"Textos entrantes procesados: {all_rows[0]}; contactos distintos: {all_rows[1]}; periodo UTC: {period(all_rows)}")
    print(f"Excluyendo contactos de prueba configurados: {other_rows[0]} textos; {other_rows[1]} contactos; periodo UTC: {period(other_rows)}")
    print("Conteo preliminar: no acredita origen de cliente, autorizacion, anonimato ni etiqueta revisada.")


if __name__ == "__main__":
    main()
