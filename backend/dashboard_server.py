"""Read-only public dashboard while DadTvBot remains stopped.

The existing ngrok endpoint forwards to localhost:8000. This application may
occupy that port instead of the WhatsApp bot. It never starts a worker, loads
OpenAI/Supabase credentials, sends messages, or accepts commerce operations.
"""

import hmac
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

from bot.repository import Repository


class ReadOnlyRepository(Repository):
    def __init__(self, path, account):
        self.path = Path(path).resolve()
        self.account = account

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA query_only=ON")
            yield db
        finally:
            db.close()

    def has_table(self, name):
        with self.transaction() as db:
            return db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
            ).fetchone() is not None

    def dashboard_summary(self, days=7):
        if days not in {1, 7, 30, 90}:
            raise ValueError("Periodo no permitido")
        if self.has_table("model_events"):
            return super().dashboard_summary(days)
        return {
            "period_days": days, "since_epoch": None, "messages_classified": 0,
            "conversations": 0, "intent_conversations": {},
            "product_interest_conversations": [], "model_failures": 0,
            "clarifications": 0, "counting_rule": "Sin predicciones PROY guardadas todavía.",
            "sales_included": False,
        }

    def pending_handoffs(self):
        return super().pending_handoffs() if self.has_table("sessions") else []

    def recent_model_events(self, limit=20):
        return super().recent_model_events(limit) if self.has_table("model_events") else []


def create_app(env_path=None):
    env_file = Path(env_path) if env_path else Path(__file__).with_name(".env")
    config = dotenv_values(env_file)
    admin_token = (config.get("ADMIN_API_TOKEN") or "").strip()
    db_value = (config.get("BOT_DATABASE_PATH") or "").strip()
    provider = (config.get("BOT_PROVIDER") or "").strip()
    tenant = (config.get("TENANT_ID") or "").strip()
    provider_account = (
        config.get("WASENDER_ACCOUNT_PHONE") if provider == "wasender"
        else config.get("WAMUNDO_ACCOUNT_ID")
    )
    if not all((admin_token, db_value, provider, tenant, provider_account)):
        raise RuntimeError("Falta configuracion administrativa o de la base del bot.")
    db_path = Path(db_value)
    if not db_path.is_absolute():
        db_path = env_file.parent / db_path
    if not db_path.is_file():
        raise RuntimeError("No se encontro la base SQLite del bot.")
    repository = ReadOnlyRepository(db_path, f"{tenant}:{provider}:{provider_account}")
    app = FastAPI(
        title="DadTvPlay analytics only", docs_url=None, redoc_url=None,
        openapi_url=None,
    )
    app.state.repository = repository

    def admin(request: Request):
        header = request.headers.get("Authorization", "")
        submitted = header[7:] if header.startswith("Bearer ") else ""
        if not submitted or not hmac.compare_digest(submitted, admin_token):
            raise HTTPException(401, "Se requiere el token administrativo")

    @app.get("/health")
    def health():
        return {"ok": True, "mode": "dashboard_only", "bot_active": False}

    @app.get("/admin/analytics", dependencies=[Depends(admin)])
    def analytics(days: int = 7):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")
        return repository.dashboard_summary(days)

    @app.get("/admin/analytics/handovers", dependencies=[Depends(admin)])
    def handovers():
        return repository.pending_handoffs()

    @app.get("/admin/analytics/recent", dependencies=[Depends(admin)])
    def recent():
        return repository.recent_model_events()

    dashboard_dir = Path(__file__).with_name("dashboard")

    @app.get("/admin/dashboard")
    def page():
        return FileResponse(
            dashboard_dir / "index.html", media_type="text/html",
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; connect-src 'self'; "
                "style-src 'self'; script-src 'self'; img-src 'self' data:; "
                "base-uri 'none'; object-src 'none'",
            },
        )

    @app.get("/admin/dashboard.css")
    def css():
        return FileResponse(dashboard_dir / "dashboard.css", media_type="text/css")

    @app.get("/admin/dashboard.js")
    def js():
        return FileResponse(dashboard_dir / "dashboard.js", media_type="text/javascript")

    @app.post("/webhook/wasender")
    def paused_webhook():
        # WaSender keeps its URL while the owner has paused the bot. Ignore
        # delivery without reading or persisting a message body.
        return {"ok": True, "ignored": True, "bot_paused": True}

    return app
