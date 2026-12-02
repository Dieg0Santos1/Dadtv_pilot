import asyncio
import time

from bot.analytics import catalog_interests
from bot.assistant import RuleAssistant
from bot.catalog import DemoCatalog
from bot.commerce import DemoCommerce
from bot.engine import Engine
from bot.intent_model import IntentModel, IntentPrediction
from bot.repository import Repository
from bot.service import BotService
from bot.settings import Settings
from fastapi.testclient import TestClient
from main import create_app


def test_catalog_matching_uses_real_names_and_groups_variants():
    products = DemoCatalog().products()
    interest = catalog_interests("Quiero Netflix", products)
    assert interest == [("netflix", "Netflix")]
    assert catalog_interests("No quiero Netflix", products) == []
    assert catalog_interests("Venden ropa?", products) == []


def test_model_event_is_persisted_and_product_count_deduplicates_conversation(tmp_path):
    settings = Settings(database_path=str(tmp_path / "analytics.sqlite3"), test_contacts_only=False)
    repository = Repository(settings.database_path)
    service = BotService(
        settings, repository,
        Engine(settings, DemoCatalog(), DemoCommerce(), RuleAssistant(), IntentModel.load()),
        object(),
    )

    async def run():
        for provider_id in ("first", "second"):
            assert repository.enqueue(provider_id, "51911111111", "Quiero Netflix")
            await service.process_once()
            while row := repository.claim_outbox():
                repository.finish_outbox(row["id"], True)
        assert repository.enqueue("third", "51922222222", "Quiero Netflix")
        await service.process_once()

    asyncio.run(run())
    summary = repository.dashboard_summary(7)
    assert summary["messages_classified"] == 3
    assert summary["conversations"] == 2
    assert summary["intent_conversations"]["pedido"] == 2
    assert summary["product_interest_conversations"] == [
        {"key": "netflix", "name": "Netflix", "conversations": 2}
    ]
    assert summary["sales_included"] is False
    recent = repository.recent_model_events()
    assert len(recent) == 3
    assert all(len(row["input_sha256"]) == 64 for row in recent)
    assert all(row["model_sha256"] for row in recent)
    assert repository.stats()["inbox"] == {"done": 3}


def test_dashboard_endpoint_requires_admin_and_rejects_invalid_period(tmp_path):
    settings = Settings(database_path=str(tmp_path / "db"), admin_token="secret")
    repo = Repository(settings.database_path)
    service = BotService(
        settings, repo, Engine(settings, DemoCatalog(), DemoCommerce(), RuleAssistant()), object()
    )
    with TestClient(create_app(settings, service)) as client:
        assert client.get("/admin/analytics").status_code == 401
        headers = {"Authorization": "Bearer secret"}
        wrong = client.get("/admin/analytics?days=2", headers=headers)
        assert wrong.status_code == 422
        assert "1, 7, 30 o 90" in wrong.json()["detail"]
        good = client.get("/admin/analytics?days=7", headers=headers)
        assert good.status_code == 200
        assert good.json()["messages_classified"] == 0
        assert client.get("/admin/analytics/recent", headers=headers).json() == []
        assert client.get("/admin/dashboard").status_code == 200
        assert client.get("/admin/dashboard.js").status_code == 200


def test_live_dashboard_can_read_commerce_and_history_with_cookie_without_mutation(tmp_path):
    settings = Settings(database_path=str(tmp_path / "db"), admin_token="secret")
    repo = Repository(settings.database_path)
    repo.enqueue("old", "51911111111", "Quiero HBO")
    batch = repo.claim_batch()
    repo.complete(batch, "Opciones de HBO", {})
    service = BotService(
        settings, repo,
        Engine(settings, DemoCatalog(), DemoCommerce(), RuleAssistant(), IntentModel.load()),
        object(),
    )

    def commerce(days):
        return {
            "period_days": days, "confirmed_sales": 2, "recorded_renewals": 1,
            "platform_sales": [{"key": "hbo-max", "name": "HBO Max", "confirmed_sales": 2}],
            "service_names": ["Hbo max"],
        }

    with TestClient(create_app(settings, service, commerce), base_url="https://testserver") as client:
        assert client.get("/admin/analytics/commerce").status_code == 401
        assert client.post(
            "/admin/dashboard/login", headers={"Authorization": "Bearer secret"}
        ).status_code == 200
        sales = client.get("/admin/analytics/commerce?days=90").json()
        assert sales["confirmed_sales"] == 2
        assert "service_names" not in sales
        history = client.get("/admin/analytics/history?days=90").json()
        assert history["product_interest_conversations"][0]["name"] == "HBO Max"
        assert client.get("/admin/analytics").status_code == 200
        assert client.post(
            "/admin/conversations/pause", json={"phone": "51911111111", "paused": True}
        ).status_code == 401
        assert client.post("/admin/dashboard/logout").status_code == 200
        assert client.get("/admin/analytics").status_code == 401


def test_model_inference_contract_is_read_only_and_validated(tmp_path):
    settings = Settings(database_path=str(tmp_path / "db"), admin_token="secret")
    repo = Repository(settings.database_path)
    service = BotService(
        settings, repo,
        Engine(settings, DemoCatalog(), DemoCommerce(), RuleAssistant(), IntentModel.load()),
        object(),
    )
    with TestClient(create_app(settings, service)) as client:
        url = "/admin/model/predict"
        headers = {"Authorization": "Bearer secret"}
        assert client.post(url, json={"text": "Quiero Netflix"}).status_code == 401
        assert client.post(url, json={"text": " "}, headers=headers).status_code == 422
        assert client.post(url, json={"text": "x" * 4097}, headers=headers).status_code == 422
        result = client.post(url, json={"text": "Quiero Netflix"}, headers=headers)
        assert result.status_code == 200
        assert result.json()["intent"] in {"consulta", "pedido"}
        assert result.json()["action"] == "read_only"
        assert result.json()["model_sha256"]
        assert repo.dashboard_summary()["messages_classified"] == 0

    service.engine.intent_model = None
    with TestClient(create_app(settings, service)) as client:
        unavailable = client.post(url, json={"text": "Quiero Netflix"}, headers=headers)
        assert unavailable.status_code == 503


def test_dashboard_handoffs_exclude_manual_bot_off(tmp_path):
    repo = Repository(str(tmp_path / "db"))
    repo.pause("51911111111", True)
    with repo.transaction() as db:
        db.execute(
            "INSERT INTO sessions(account,phone,state) VALUES (?,?,?)",
            ("demo", "51922222222", '{"human_paused":true,"manual_paused":false}'),
        )
    assert repo.pending_handoffs() == [{"phone": "51922222222"}]


def test_model_failure_timeout_and_invalid_output_have_safe_reply_and_record(tmp_path):
    class BrokenModel:
        artifact_sha256 = "test-hash"

        def __init__(self, mode):
            self.mode = mode

        def predict(self, text):
            if self.mode == "slow":
                time.sleep(0.9)
            elif self.mode == "invalid":
                return IntentPrediction("unsupported", 0.9, 0.8, True)
            else:
                raise RuntimeError("model unavailable")

    for mode, expected_status in (("slow", "timeout"), ("invalid", "invalid"), ("error", "error")):
        settings = Settings(database_path=str(tmp_path / f"{mode}.sqlite3"))
        repo = Repository(settings.database_path)
        commerce = DemoCommerce()
        service = BotService(
            settings, repo,
            Engine(settings, DemoCatalog(), commerce, RuleAssistant(), BrokenModel(mode)),
            object(),
        )
        repo.enqueue(f"id-{mode}", "51911111111", "Quiero Netflix")
        asyncio.run(service.process_once())
        summary = repo.dashboard_summary()
        assert summary["messages_classified"] == 1
        assert summary["model_failures"] == 1
        with repo.transaction() as db:
            event = db.execute("SELECT status,route,intent FROM model_events").fetchone()
            reply = db.execute("SELECT body FROM outbox").fetchone()[0]
        assert event["status"] == expected_status
        assert event["route"] == "safe_fallback"
        assert event["intent"] is None
        assert "No pude interpretar" in reply
        assert not commerce.results
