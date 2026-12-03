"""Pause existing chats before switching DadTvBot to owner opt-in mode."""

import sys
from pathlib import Path

from dotenv import load_dotenv

backend = Path(sys.argv[1]).resolve()
load_dotenv(backend / ".env", override=True)
sys.path.insert(0, str(backend))

from bot.repository import Repository  # noqa: E402
from bot.settings import Settings  # noqa: E402

settings = Settings.from_env()
settings.validate()
count = Repository(settings.database_path).pause_all()
print(f"Conversaciones existentes pausadas: {count}")
