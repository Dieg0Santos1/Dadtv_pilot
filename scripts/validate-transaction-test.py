"""Validate restricted real-transaction settings; never print credentials."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

backend = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(backend))
from bot.settings import Settings

load_dotenv(backend / '.env', override=True)
s = Settings.from_env()
s.validate()
if not (s.mode == 'live' and s.provider == 'wasender' and s.send_enabled
        and s.test_contacts_only and s.allowed_phones == (os.environ['PROY_DEMO_PHONE'],)
        and s.commerce_enabled and s.renewal_enabled and s.whatsapp_recharge_enabled
        and s.support_alert_phone in ('', os.environ['PROY_DEMO_PHONE'])):
    raise SystemExit('Configuracion incompatible con prueba de un solo contacto.')
print('Configuracion de transacciones validada para un contacto.')
