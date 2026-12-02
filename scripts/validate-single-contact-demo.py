"""Validate the deployed one-contact configuration before starting DadTvBot."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def main() -> None:
    backend = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(backend))
    from bot.settings import Settings

    load_dotenv(backend / ".env", override=True)
    settings = Settings.from_env()
    settings.validate()
    expected_phone = os.environ["PROY_DEMO_PHONE"]
    if not (
        settings.mode == "live"
        and settings.test_contacts_only
        and settings.allowed_phones == (expected_phone,)
        and settings.send_enabled
        and not settings.commerce_enabled
        and not settings.renewal_enabled
        and not settings.whatsapp_recharge_enabled
        and not settings.support_alert_phone
    ):
        raise ValueError("La configuracion no esta limitada a un contacto de prueba")
    print("Configuracion limitada validada")


if __name__ == "__main__":
    main()
