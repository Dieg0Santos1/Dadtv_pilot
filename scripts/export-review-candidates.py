"""Export private, preliminary text candidates for two human reviewers.

The output is NOT anonymized enough for publication and does not certify a
customer, authorization, or label. Keep it off GitHub and the final report.
"""

import argparse
import csv
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values


def mask_obvious_identifiers(text: str) -> str:
    text = re.sub(r"https?://\S+", "[ENLACE]", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[CORREO]", text)
    text = re.sub(r"(?<!\d)\+?\d[\d\s().-]{7,}\d(?!\d)", "[NUMERO]", text)
    text = re.sub(r"(?i)(c[oó]digo|operaci[oó]n|pin|clave)\s*[:#-]?\s*\d{4,}", r"\1 [CODIGO]", text)
    return text.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", type=Path, default=Path(r"C:\DadTvPlay-Pilot\backend\.env"))
    parser.add_argument("--output", type=Path, default=Path(r"C:\DadTvPrivateReview\candidates.csv"))
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path.cwd().resolve()):
        raise SystemExit("El archivo privado debe quedar fuera del repositorio/directorio actual.")
    config = dotenv_values(args.env)
    db_path = Path(config.get("BOT_DATABASE_PATH") or "")
    if not db_path.is_absolute():
        db_path = args.env.parent / db_path
    if not db_path.is_file():
        raise SystemExit("No se encontro el SQLite operativo.")
    account_phone = (
        config.get("WASENDER_ACCOUNT_PHONE") if config.get("BOT_PROVIDER") == "wasender"
        else config.get("WAMUNDO_ACCOUNT_ID")
    )
    account = f"{config.get('TENANT_ID')}:{config.get('BOT_PROVIDER')}:{account_phone}"
    excluded = {
        value.strip().lstrip("+") for value in
        (config.get("BOT_ALLOWED_PHONES") or "").split(",") if value.strip()
    }
    db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        candidates = db.execute(
            "SELECT phone,message,received_at FROM inbox WHERE account=? AND status='done' "
            "AND attachment=0 AND TRIM(message)<>'' ORDER BY received_at",
            (account,),
        ).fetchall()
    finally:
        db.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    map_output = args.output.parent / "candidate_source_map.csv"
    if map_output.resolve().is_relative_to(Path.cwd().resolve()):
        raise SystemExit("El mapa privado debe quedar fuera del repositorio/directorio actual.")
    fields = ("record_id", "contact_ref", "text_for_review", "source_system", "source_month",
              "origin", "reviewer_1", "reviewer_2", "adjudicated_label",
              "authorization_ref", "include_final")
    count = 0
    contact_refs = {}
    with args.output.open("w", encoding="utf-8", newline="") as handle, \
            map_output.open("w", encoding="utf-8", newline="") as map_handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        map_writer = csv.DictWriter(map_handle, fieldnames=("record_id", "contact_ref", "phone"))
        writer.writeheader()
        map_writer.writeheader()
        for phone, message, received_at in candidates:
            if phone in excluded:
                continue
            record_id = str(uuid4())
            contact_ref = contact_refs.setdefault(phone, f"C{len(contact_refs) + 1:02d}")
            writer.writerow({
                "record_id": record_id,
                "contact_ref": contact_ref,
                "text_for_review": mask_obvious_identifiers(message),
                "source_system": "bot_inbox_candidate",
                "source_month": datetime.fromtimestamp(received_at, timezone.utc).strftime("%Y-%m"),
                "origin": "unknown",
                "reviewer_1": "", "reviewer_2": "", "adjudicated_label": "",
                "authorization_ref": "", "include_final": "",
            })
            map_writer.writerow({"record_id": record_id, "contact_ref": contact_ref, "phone": phone})
            count += 1
    print(f"{count} candidatos exportados a {args.output}; mapa de contactos: {map_output}. AMBOS PRIVADOS: revisar nombres, contexto, origen y autorizacion antes de compartir.")


if __name__ == "__main__":
    main()
