"""Read-only public dashboard while DadTvBot remains stopped.

The existing ngrok endpoint forwards to localhost:8000. This application may
occupy that port instead of the WhatsApp bot. It never starts a worker, sends
messages, or accepts commerce operations. It reads store data for aggregates.
"""

import hashlib
import hmac
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse

from bot.commerce_analytics import commerce_summary
from bot.historical_analytics import historical_summary
from bot.intent_model import IntentModel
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


def create_app(env_path=None, commerce_provider=None):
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
    model_path = (config.get("BOT_INTENT_MODEL_PATH") or "").strip()
    if model_path and not Path(model_path).is_absolute():
        model_path = str(env_file.parent / model_path)
    model = IntentModel.load(model_path) if model_path else IntentModel.load()
    confidence = float(config.get("BOT_INTENT_CONFIDENCE_THRESHOLD") or "0.45")
    margin = float(config.get("BOT_INTENT_MARGIN_THRESHOLD") or "0.15")
    if commerce_provider is None and all((config.get("SUPABASE_URL"), config.get("SUPABASE_SERVICE_ROLE_KEY"))):
        def commerce_provider(days):
            from supabase import create_client

            client = create_client(config["SUPABASE_URL"], config["SUPABASE_SERVICE_ROLE_KEY"])
            return commerce_summary(client, tenant, days)
    cache = {}
    cache_lock = Lock()
    history_cache = {}
    history_lock = Lock()

    def cached_commerce(days):
        if commerce_provider is None:
            raise HTTPException(503, "No hay conexion de consulta comercial configurada.")
        with cache_lock:
            cached = cache.get(days)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            result = commerce_provider(days)
            cache[days] = (time.monotonic(), result)
            return result
    app = FastAPI(
        title="DadTvPlay analytics only", docs_url=None, redoc_url=None,
        openapi_url=None,
    )
    app.state.repository = repository

    def valid_cookie(value):
        try:
            expiry, signature = value.split(".", 1)
            if int(expiry) < int(time.time()) or int(expiry) > int(time.time()) + 604800:
                return False
            expected = hmac.new(admin_token.encode(), expiry.encode(), hashlib.sha256).hexdigest()
            return hmac.compare_digest(signature, expected)
        except (ValueError, AttributeError):
            return False

    def admin(request: Request):
        header = request.headers.get("Authorization", "")
        submitted = header[7:] if header.startswith("Bearer ") else ""
        bearer = bool(submitted and hmac.compare_digest(submitted, admin_token))
        cookie = valid_cookie(request.cookies.get("dadtv_dashboard", ""))
        if not bearer and not cookie:
            raise HTTPException(401, "Se requiere el token administrativo")

    @app.post("/admin/dashboard/login", dependencies=[Depends(admin)])
    def login(response: Response):
        expiry = str(int(time.time()) + 604800)
        signature = hmac.new(admin_token.encode(), expiry.encode(), hashlib.sha256).hexdigest()
        response.set_cookie(
            "dadtv_dashboard", f"{expiry}.{signature}", max_age=604800,
            httponly=True, secure=True, samesite="strict", path="/admin",
        )
        return {"ok": True, "expires_in_days": 7}

    @app.post("/admin/dashboard/logout")
    def logout(response: Response):
        response.delete_cookie("dadtv_dashboard", path="/admin", secure=True, httponly=True, samesite="strict")
        return {"ok": True}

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

    @app.get("/admin/analytics/commerce", dependencies=[Depends(admin)])
    def commerce(days: int = 90):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")
        try:
            result = dict(cached_commerce(days))
            result.pop("service_names", None)
            return result
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "No se pudieron consultar las ventas en este momento.") from None

    @app.get("/admin/analytics/history", dependencies=[Depends(admin)])
    def history(days: int = 90):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")
        with history_lock:
            cached = history_cache.get(days)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            try:
                names = cached_commerce(days).get("service_names", ()) if commerce_provider else ()
            except Exception:
                names = ()
            result = historical_summary(repository, model, days, names, confidence, margin)
            history_cache[days] = (time.monotonic(), result)
            return result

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
