"""Create the dashboard-only deployment archive without env or customer data."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "dadtvplay-dashboard-only-v4.zip"
FILES = (
    "backend/dashboard_server.py",
    "backend/bot/analytics.py",
    "backend/bot/commerce_analytics.py",
    "backend/bot/historical_analytics.py",
    "backend/bot/intent_model.py",
    "backend/bot/repository.py",
    "backend/bot/model/intent_apf3.json",
    "backend/dashboard/index.html",
    "backend/dashboard/dashboard.css",
    "backend/dashboard/dashboard.js",
    "scripts/deploy-dashboard-only.ps1",
)

with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as archive:
    for relative in FILES:
        archive.write(ROOT / relative, relative)
print(OUTPUT)
