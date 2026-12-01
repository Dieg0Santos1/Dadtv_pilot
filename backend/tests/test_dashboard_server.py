import sqlite3

from bot.repository import Repository
from dashboard_server import create_app
from fastapi.testclient import TestClient


def test_dashboard_only_reads_existing_events_and_ignores_webhook(tmp_path):
    db_path = tmp_path / "bot.sqlite3"
    account = "tenant:wasender:51900000000"
    repo = Repository(str(db_path), account)
    repo.enqueue("provider-1", "51911111111", "Quiero HBO")
    batch = repo.claim_batch()
    repo.complete(
        batch, "Estas son las opciones", {},
        model_event={
            "intent": "pedido", "confidence": 0.85, "margin": 0.7,
            "route": "options", "status": "ok", "model_sha256": "test-model",
            "products": [("hbo-max", "HBO Max")],
        },
    )
    env_path = tmp_path / ".env"
    env_path.write_text(
        "ADMIN_API_TOKEN=test-token\nBOT_DATABASE_PATH=bot.sqlite3\n"
        "BOT_PROVIDER=wasender\nTENANT_ID=tenant\nWASENDER_ACCOUNT_PHONE=51900000000\n",
        encoding="utf-8",
    )
    with TestClient(create_app(env_path)) as client:
        assert client.get("/health").json() == {
            "ok": True, "mode": "dashboard_only", "bot_active": False,
        }
        assert client.get("/admin/analytics").status_code == 401
        headers = {"Authorization": "Bearer test-token"}
        summary = client.get("/admin/analytics?days=7", headers=headers).json()
        assert summary["intent_conversations"]["pedido"] == 1
        assert summary["product_interest_conversations"][0]["name"] == "HBO Max"
        assert client.get("/admin/analytics/recent", headers=headers).json()[0]["model_sha256"] == "test-model"
        assert client.get("/admin/dashboard").status_code == 200
        assert client.post("/webhook/wasender", json={"event": "messages.received"}).json() == {
            "ok": True, "ignored": True, "bot_paused": True,
        }
        assert client.post("/admin/demo/chat", json={"message": "comprar"}).status_code == 404
        assert client.get("/admin/analytics?days=2", headers=headers).status_code == 422
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM model_events").fetchone()[0] == 1


def test_dashboard_only_handles_pre_proy_schema_without_writing(tmp_path):
    db_path = tmp_path / "old.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE sessions (account TEXT,phone TEXT,state TEXT)")
    env_path = tmp_path / ".env"
    env_path.write_text(
        f"ADMIN_API_TOKEN=test-token\nBOT_DATABASE_PATH={db_path}\n"
        "BOT_PROVIDER=wasender\nTENANT_ID=tenant\nWASENDER_ACCOUNT_PHONE=51900000000\n",
        encoding="utf-8",
    )
    with TestClient(create_app(env_path)) as client:
        headers = {"Authorization": "Bearer test-token"}
        assert client.get("/admin/analytics", headers=headers).json()["messages_classified"] == 0
        assert client.get("/admin/analytics/handovers", headers=headers).json() == []
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='model_events'").fetchone()[0] == 0


def test_dashboard_cookie_and_historical_inference_are_separate_from_live(tmp_path):
    db_path = tmp_path / "bot.sqlite3"
    account = "tenant:wasender:51900000000"
    repo = Repository(str(db_path), account)
    repo.enqueue("historical-1", "51911111111", "Quiero HBO")
    batch = repo.claim_batch()
    repo.complete(batch, "Opciones de HBO", {})
    env_path = tmp_path / ".env"
    env_path.write_text(
        "ADMIN_API_TOKEN=test-token\nBOT_DATABASE_PATH=bot.sqlite3\n"
        "BOT_PROVIDER=wasender\nTENANT_ID=tenant\nWASENDER_ACCOUNT_PHONE=51900000000\n",
        encoding="utf-8",
    )

    def commerce(days):
        return {
            "period_days": days, "confirmed_sales": 3, "recorded_renewals": 1,
            "platform_sales": [{"key": "hbo-max", "name": "HBO Max", "confirmed_sales": 3}],
            "observed_renewal": {"percent": 33.3}, "service_names": ["Hbo max"],
        }

    with TestClient(create_app(env_path, commerce), base_url="https://testserver") as client:
        assert client.get("/admin/analytics/history").status_code == 401
        result = client.post(
            "/admin/dashboard/login", headers={"Authorization": "Bearer test-token"}
        )
        assert result.status_code == 200
        assert "httponly" in result.headers["set-cookie"].lower()
        assert "secure" in result.headers["set-cookie"].lower()
        history = client.get("/admin/analytics/history?days=90").json()
        assert history["intent_conversations"]["pedido"] == 1
        assert history["product_interest_conversations"][0]["name"] == "HBO Max"
        assert client.get("/admin/analytics").json()["messages_classified"] == 0
        commercial = client.get("/admin/analytics/commerce").json()
        assert commercial["confirmed_sales"] == 3
        assert "service_names" not in commercial
        client.post("/admin/dashboard/logout")
        assert client.get("/admin/analytics").status_code == 401
