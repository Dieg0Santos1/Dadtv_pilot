import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate-single-contact-demo.py"


def test_single_contact_validator_accepts_only_one_authorized_phone(tmp_path):
    config = "\n".join(
        (
            "BOT_MODE=live",
            "BOT_PROVIDER=wasender",
            "SUPABASE_URL=https://example.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY=fake-test-key",
            "TENANT_ID=test-tenant",
            "WASENDER_WEBHOOK_SECRET=fake-test-secret",
            "WASENDER_ACCOUNT_PHONE=51999999999",
            "WASENDER_API_TOKEN=fake-test-token",
            "BOT_INTENT_MODEL_ENABLED=false",
            "BOT_SEND_ENABLED=true",
            "BOT_TEST_CONTACTS_ONLY=true",
            "BOT_ALLOWED_PHONES=51911111111",
            f"BOT_DATABASE_PATH={tmp_path / 'bot.sqlite3'}",
            "",
        )
    )
    (tmp_path / ".env").write_text(config, encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "backend")
    env["PROY_DEMO_PHONE"] = "51911111111"
    accepted = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert accepted.returncode == 0, accepted.stderr

    (tmp_path / ".env").write_text(
        config.replace("BOT_ALLOWED_PHONES=51911111111", "BOT_ALLOWED_PHONES=51911111111,51922222222"),
        encoding="utf-8",
    )
    rejected = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert rejected.returncode != 0
    assert "La configuracion no esta limitada" in rejected.stderr
