import asyncio
import logging
import math
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from bot.assistant import OpenAIAssistant, RuleAssistant
from bot.catalog import DemoCatalog, StoreCatalog
from bot.commerce import DemoCommerce, StoreCommerce
from bot.commerce_analytics import commerce_summary
from bot.dashboard_session import DashboardSession
from bot.domain import BusinessError, phone_number
from bot.engine import Engine
from bot.historical_analytics import historical_summary
from bot.intent_model import INTENTS, IntentModel, IntentPrediction
from bot.repository import Repository
from bot.service import BotService
from bot.settings import Settings
from bot.transport import Wamundo, contact_allowed, incoming_webhook, valid_secret
from bot.wasender import WaSender, outgoing_control
from bot.wasender import incoming_webhook as incoming_wasender_webhook
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

# Uvicorn configura sus propios loggers, pero no emite INFO de dadtv.bot por
# defecto. Mantener un handler propio hace visibles intención, confianza y
# ruta en la salida de error capturada por el servicio Windows.
bot_logger = logging.getLogger("dadtv.bot")
bot_logger.setLevel(logging.INFO)
if not bot_logger.handlers:
    bot_handler = logging.StreamHandler()
    bot_formatter = logging.Formatter(
        "%(asctime)sZ %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    bot_formatter.converter = time.gmtime
    bot_handler.setFormatter(bot_formatter)
    bot_logger.addHandler(bot_handler)


def build_service(settings):
    settings.validate()
    if settings.mode == "demo":
        catalog, commerce = DemoCatalog(), DemoCommerce()
    else:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.supabase_key)
        catalog, commerce = (
            StoreCatalog(client, settings.tenant_id),
            StoreCommerce(client, settings.tenant_id),
        )
    assistant = (
        OpenAIAssistant(settings.openai_key, settings.openai_model)
        if settings.engine == "openai"
        else RuleAssistant()
    )
    intent_model = IntentModel.load(settings.intent_model_path) if settings.intent_model_enabled else None
    account = "demo"
    if settings.mode == "live":
        provider_account = (
            settings.wasender_account_phone
            if settings.provider == "wasender"
            else settings.wamundo_account
        )
        account = f"{settings.tenant_id}:{settings.provider}:{provider_account}"
    repository = Repository(settings.database_path, account, settings.max_attempts)
    transport = WaSender(settings) if settings.provider == "wasender" else Wamundo(settings)
    return BotService(
        settings, repository, Engine(settings, catalog, commerce, assistant, intent_model), transport
    )


class DemoMessage(BaseModel):
    phone: str = "51900000000"
    message: str = Field(default="", max_length=4096)
    attachment: bool = False
    message_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=200)


class PauseRequest(BaseModel):
    phone: str
    paused: bool


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4096)


class PredictResponse(BaseModel):
    intent: Literal["consulta", "pedido", "reclamo", "fuera_de_tema", "ofensivo", "spam"]
    confidence: float = Field(ge=0, le=1)
    margin: float = Field(ge=0, le=1)
    in_vocabulary: bool
    model_sha256: str
    action: Literal["read_only"]


def create_app(settings=None, service=None, commerce_provider=None):
    settings = settings or Settings.from_env()
    dashboard_session = DashboardSession(settings.admin_token)
    commerce_cache = {}
    commerce_lock = Lock()
    history_cache = {}
    history_lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        active = service or build_service(settings)
        app.state.bot = active
        tasks = []
        if settings.mode == "live":
            tasks.append(asyncio.create_task(active.worker()))
            if (
                settings.provider == "wamundo"
                and settings.poll_seconds > 0
                and settings.wamundo_secret
                and settings.wamundo_account
            ):
                tasks.append(asyncio.create_task(active.poller()))
        logging.getLogger("dadtv.bot").info(
            "Bot iniciado: modo=%s engine=%s envío=%s comercio=%s",
            settings.mode,
            settings.engine,
            settings.send_enabled,
            settings.commerce_enabled,
        )
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="DadTvPlay Chatbot", lifespan=lifespan)
    app.state.webhook_diagnostics = {"last_at": None, "last_result": None, "counts": {}}

    def record_webhook(result):
        diagnostics = app.state.webhook_diagnostics
        diagnostics["last_at"] = datetime.now(timezone.utc).isoformat()
        diagnostics["last_result"] = result
        diagnostics["counts"][result] = diagnostics["counts"].get(result, 0) + 1

    async def admin(request: Request):
        auth = request.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        if not valid_secret(token, settings.admin_token):
            raise HTTPException(401, "Se requiere el token administrativo")

    def dashboard_admin(request: Request):
        if not dashboard_session.authorized(request):
            raise HTTPException(401, "Se requiere el token administrativo")

    def cached_commerce(days):
        with commerce_lock:
            cached = commerce_cache.get(days)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1]
            if commerce_provider is not None:
                result = commerce_provider(days)
            else:
                catalog = app.state.bot.engine.catalog
                if not isinstance(catalog, StoreCatalog):
                    raise HTTPException(503, "No hay datos comerciales en modo demo.")
                result = commerce_summary(catalog.client, settings.tenant_id, days)
            commerce_cache[days] = (time.monotonic(), result)
            return result

    @app.get("/health")
    def health():
        return {"ok": True, "mode": settings.mode,
                "default_paused": settings.default_paused}

    @app.get("/admin/status", dependencies=[Depends(admin)])
    async def status(request: Request):
        return {
            "mode": settings.mode,
            "engine": settings.engine,
            "provider": settings.provider,
            "send_enabled": settings.send_enabled,
            "commerce_enabled": settings.commerce_enabled,
            "intent_model_enabled": settings.intent_model_enabled,
            "intent_model_classes": list(app.state.bot.engine.intent_model.classes)
            if app.state.bot.engine.intent_model else [],
            "intent_model_sha256": getattr(app.state.bot.engine.intent_model, "artifact_sha256", ""),
            "test_contacts_only": settings.test_contacts_only,
            "default_paused": settings.default_paused,
            "allowed_contact_count": len(settings.allowed_phones),
            "queue": await asyncio.to_thread(request.app.state.bot.repository.stats),
            "wasender_webhook": app.state.webhook_diagnostics if settings.provider == "wasender" else None,
        }

    @app.get("/admin/analytics", dependencies=[Depends(dashboard_admin)])
    async def analytics(request: Request, days: int = 7):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")
        return await asyncio.to_thread(request.app.state.bot.repository.dashboard_summary, days)

    @app.get("/admin/analytics/handovers", dependencies=[Depends(dashboard_admin)])
    async def analytics_handovers(request: Request):
        return await asyncio.to_thread(request.app.state.bot.repository.pending_handoffs)

    @app.get("/admin/analytics/recent", dependencies=[Depends(dashboard_admin)])
    async def analytics_recent(request: Request):
        return await asyncio.to_thread(request.app.state.bot.repository.recent_model_events)

    @app.get("/admin/analytics/commerce", dependencies=[Depends(dashboard_admin)])
    async def analytics_commerce(days: int = 90):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")
        try:
            result = dict(await asyncio.to_thread(cached_commerce, days))
            result.pop("service_names", None)
            return result
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "No se pudieron consultar las ventas en este momento.") from None

    @app.get("/admin/analytics/history", dependencies=[Depends(dashboard_admin)])
    async def analytics_history(request: Request, days: int = 90):
        if days not in {1, 7, 30, 90}:
            raise HTTPException(422, "El periodo debe ser 1, 7, 30 o 90 dias.")

        def summary():
            with history_lock:
                cached = history_cache.get(days)
                if cached and time.monotonic() - cached[0] < 300:
                    return cached[1]
                try:
                    names = cached_commerce(days).get("service_names", ())
                except Exception:
                    names = ()
                model = request.app.state.bot.engine.intent_model
                if model is None:
                    raise HTTPException(503, "El clasificador no esta disponible.")
                result = historical_summary(
                    request.app.state.bot.repository, model, days, names,
                    settings.intent_confidence_threshold, settings.intent_margin_threshold,
                )
                history_cache[days] = (time.monotonic(), result)
                return result

        return await asyncio.to_thread(summary)

    @app.post("/admin/model/predict", dependencies=[Depends(admin)], response_model=PredictResponse)
    async def predict_intent(body: PredictRequest, request: Request):
        """Read-only inference contract. It does not enqueue, reply or verify payments."""
        if not body.text.strip():
            raise HTTPException(422, "El texto no puede estar vacio.")
        model = request.app.state.bot.engine.intent_model
        if model is None:
            raise HTTPException(503, "El clasificador no esta disponible.")
        try:
            prediction = await asyncio.wait_for(
                asyncio.to_thread(model.predict, body.text), timeout=0.75
            )
            if not (
                isinstance(prediction, IntentPrediction)
                and prediction.intent in INTENTS
                and isinstance(prediction.in_vocabulary, bool)
                and 0 <= prediction.confidence <= 1
                and 0 <= prediction.margin <= 1
                and all(map(math.isfinite, (prediction.confidence, prediction.margin)))
            ):
                raise ValueError("Invalid model output")
        except Exception:
            raise HTTPException(503, "No se pudo obtener una prediccion valida.") from None
        return {
            "intent": prediction.intent,
            "confidence": prediction.confidence,
            "margin": prediction.margin,
            "in_vocabulary": prediction.in_vocabulary,
            "model_sha256": getattr(model, "artifact_sha256", ""),
            "action": "read_only",
        }

    dashboard_dir = Path(__file__).resolve().parent / "dashboard"

    @app.post("/admin/dashboard/login", dependencies=[Depends(admin)])
    def dashboard_login(response: Response):
        return dashboard_session.login(response)

    @app.post("/admin/dashboard/logout")
    def dashboard_logout(response: Response):
        return dashboard_session.logout(response)

    @app.get("/admin/dashboard")
    def dashboard_page():
        return FileResponse(
            dashboard_dir / "index.html", media_type="text/html",
            headers={"Cache-Control": "no-store", "Content-Security-Policy":
                     "default-src 'self'; connect-src 'self'; style-src 'self'; "
                     "script-src 'self'; img-src 'self' data:; base-uri 'none'; object-src 'none'"},
        )

    @app.get("/admin/dashboard.css")
    def dashboard_css():
        return FileResponse(dashboard_dir / "dashboard.css", media_type="text/css")

    @app.get("/admin/dashboard.js")
    def dashboard_js():
        return FileResponse(dashboard_dir / "dashboard.js", media_type="text/javascript")

    @app.post("/admin/demo/chat", dependencies=[Depends(admin)])
    async def demo_chat(body: DemoMessage, request: Request):
        if settings.mode != "demo":
            raise HTTPException(403, "Disponible solo en modo demo")
        try:
            phone = phone_number(body.phone)
        except BusinessError as error:
            raise HTTPException(422, str(error)) from None
        if not body.message.strip() and not body.attachment:
            raise HTTPException(422, "Envía texto o un adjunto de prueba")
        active = request.app.state.bot
        async with active.demo_lock:
            inserted = await asyncio.to_thread(
                active.repository.enqueue, body.message_id, phone, body.message, body.attachment
            )
            if not inserted:
                return {"duplicate": True, "reply": None}
            await active.process_once()
            replies = []
            while row := await asyncio.to_thread(active.repository.claim_outbox):
                replies.append(row["body"])
                await asyncio.to_thread(active.repository.finish_outbox, row["id"], True)
            return {
                "duplicate": False,
                "reply": "\n".join(replies) or None,
                "state": await asyncio.to_thread(active.repository.session, phone),
            }

    @app.post("/admin/conversations/pause", dependencies=[Depends(admin)])
    async def pause(body: PauseRequest, request: Request):
        try:
            phone = phone_number(body.phone)
        except BusinessError as error:
            raise HTTPException(422, str(error)) from None
        await asyncio.to_thread(request.app.state.bot.repository.pause, phone, body.paused)
        return {"ok": True, "paused": body.paused}

    @app.get("/admin/conversations/paused", dependencies=[Depends(admin)])
    async def paused(request: Request):
        return await asyncio.to_thread(request.app.state.bot.repository.paused_conversations)

    @app.get("/admin/conversations/{phone}/history", dependencies=[Depends(admin)])
    async def history(phone: str, request: Request):
        try:
            phone = phone_number(phone)
        except BusinessError as error:
            raise HTTPException(422, str(error)) from None
        return await asyncio.to_thread(request.app.state.bot.repository.recent_history, phone, 30)

    @app.post("/admin/queue/retry", dependencies=[Depends(admin)])
    async def retry(request: Request):
        await asyncio.to_thread(request.app.state.bot.repository.retry_failed)
        return {"ok": True}

    @app.get("/admin/conversations/{phone}/state", dependencies=[Depends(admin)])
    async def conversation_state(phone: str, request: Request):
        try:
            phone = phone_number(phone)
        except BusinessError as error:
            raise HTTPException(422, str(error)) from None
        return await asyncio.to_thread(request.app.state.bot.repository.session, phone)

    @app.get("/webhook/wamundo-hook")
    async def hook(request: Request):
        if (
            settings.mode != "live"
            or settings.provider != "wamundo"
            or not valid_secret(request.query_params.get("token"), settings.wamundo_hook_token)
        ):
            raise HTTPException(401, "Hook no autorizado")
        try:
            await request.app.state.bot.poll_once()
        except Exception:
            raise HTTPException(503, "No pudimos consultar los mensajes") from None
        return {"ok": True}

    @app.post("/webhook/wamundo")
    async def webhook(request: Request):
        if settings.mode != "live" or settings.provider != "wamundo":
            raise HTTPException(401, "Webhook desactivado en demo")
        body = await request.body()
        if len(body) > 65536:
            raise HTTPException(413, "Payload demasiado grande")
        try:
            import json

            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError
            message = incoming_webhook(payload, settings)
        except PermissionError:
            raise HTTPException(401, "Webhook no autorizado") from None
        except (ValueError, BusinessError):
            raise HTTPException(422, "Payload inválido") from None
        if not message:
            return {"ok": True, "ignored": True}
        inserted = await asyncio.to_thread(
            request.app.state.bot.repository.enqueue, **message, delay=settings.debounce_seconds
        )
        return {"ok": True, "duplicate": not inserted}

    @app.post("/webhook/wasender")
    async def wasender_webhook(request: Request):
        if settings.mode != "live" or settings.provider != "wasender":
            raise HTTPException(401, "Webhook desactivado")
        body = await request.body()
        if len(body) > 65536:
            record_webhook("payload_too_large")
            raise HTTPException(413, "Payload demasiado grande")
        try:
            import json

            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError
            if payload.get("event") in {"message.sent", "messages.upsert"}:
                ignored_reasons = []
                control = outgoing_control(
                    payload, request.headers.get("X-Webhook-Signature"), settings,
                    on_ignored=ignored_reasons.append,
                )
                if not control and payload.get("event") == "message.sent":
                    record_webhook("outgoing_" + (ignored_reasons[0] if ignored_reasons else "ignored"))
                    return {"ok": True, "ignored": True}
                if control:
                    phone, paused = control
                    if phone.endswith("@lid"):
                        try:
                            phone = await request.app.state.bot.transport.resolve_lid(phone)
                        except BusinessError:
                            record_webhook("owner_lid_resolution_failed")
                            raise HTTPException(503, "No se pudo identificar el chat saliente") from None
                    await asyncio.to_thread(request.app.state.bot.repository.pause, phone, paused)
                    record_webhook("manual_pause" if paused else "manual_resume")
                    return {"ok": True, "manual_control": "paused" if paused else "resumed"}
                # messages.upsert includes incoming messages as well. Let the
                # incoming parser inspect fromMe; the inbox deduplicates by ID.
            message = incoming_wasender_webhook(
                payload,
                request.headers.get("X-Webhook-Signature"),
                settings,
                on_ignored=record_webhook,
            )
        except PermissionError:
            record_webhook("unauthorized")
            raise HTTPException(401, "Webhook no autorizado") from None
        except (ValueError, BusinessError):
            record_webhook("invalid_payload")
            raise HTTPException(422, "Payload inválido") from None
        if not message:
            return {"ok": True, "ignored": True}
        if message["phone"].endswith("@lid"):
            try:
                message["phone"] = await request.app.state.bot.transport.resolve_lid(message["phone"])
            except BusinessError:
                record_webhook("incoming_lid_resolution_failed")
                raise HTTPException(503, "No se pudo identificar al remitente") from None
            if not contact_allowed(message["phone"], settings):
                record_webhook("phone_not_allowed")
                return {"ok": True, "ignored": True}
        inserted = await asyncio.to_thread(
            request.app.state.bot.repository.enqueue, **message, delay=settings.debounce_seconds
        )
        record_webhook("accepted" if inserted else "duplicate")
        return {"ok": True, "duplicate": not inserted}

    return app


app = create_app()
