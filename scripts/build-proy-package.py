"""Create the VM deployment archive from explicit, credential-free source files."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "dadtvplay-proy-dashboard.zip"
FILES = (
    "backend/main.py",
    "backend/bot/analytics.py",
    "backend/bot/commerce_analytics.py",
    "backend/bot/dashboard_session.py",
    "backend/bot/engine.py",
    "backend/bot/historical_analytics.py",
    "backend/bot/intent_model.py",
    "backend/bot/repository.py",
    "backend/bot/service.py",
    "backend/bot/wasender.py",
    "backend/bot/model/intent_apf3.json",
    "backend/dashboard/index.html",
    "backend/dashboard/dashboard.css",
    "backend/dashboard/dashboard.js",
    "scripts/deploy-proy-dashboard.ps1",
    "scripts/switch-to-live-demo.ps1",
    "scripts/switch-to-paused-dashboard.ps1",
    "scripts/activate-single-contact-demo.ps1",
    "scripts/validate-single-contact-demo.py",
    "scripts/restore-single-contact-env.ps1",
    "scripts/capture-live-evidence.py",
    "scripts/audit-message-source.py",
)

with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as archive:
    for relative in FILES:
        archive.write(ROOT / relative, relative)
print(OUTPUT)
