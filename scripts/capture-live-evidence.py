"""Capture aggregate, phone-free evidence from a running DadTvBot on the VM.

Keep the resulting file private until a human reviews it for disclosure.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from dotenv import dotenv_values


def fetch(path, token):
    request = Request(
        "http://127.0.0.1:8000" + path,
        headers={"Authorization": f"Bearer {token}"},
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", type=Path, default=Path(r"C:\DadTvPlay-Pilot\backend\.env"))
    parser.add_argument("--output-dir", type=Path, default=Path(r"C:\DadTvEvidence"))
    args = parser.parse_args()
    token = (dotenv_values(args.env).get("ADMIN_API_TOKEN") or "").strip()
    if not token:
        raise SystemExit("Falta ADMIN_API_TOKEN en la VM; no se genero evidencia.")
    health = fetch("/health", token)
    if health.get("mode") != "live":
        raise SystemExit("DadTvBot no esta en modo live; no se genero evidencia.")
    status = fetch("/admin/status", token)
    summary = fetch("/admin/analytics?days=1", token)
    recent = fetch("/admin/analytics/recent", token)
    now = datetime.now(timezone.utc)
    evidence = {
        "captured_at_utc": now.isoformat(),
        "health": health,
        "model": {
            "enabled": status.get("intent_model_enabled"),
            "classes": status.get("intent_model_classes"),
            "sha256": status.get("intent_model_sha256"),
        },
        "analytics_24h": summary,
        "recent_predictions": recent,
        "note": "Captura administrativa sin texto ni telefono. Revisar antes de compartir.",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    target = args.output_dir / ("proy-live-" + now.strftime("%Y%m%d-%H%M%SZ") + ".json")
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Evidencia guardada en {target}; no incluye token ni telefonos.")


if __name__ == "__main__":
    main()
