"""Run an isolated PROY demo and save evidence without real contacts or keys."""

import json
import sqlite3
import tempfile
from pathlib import Path

from bot.assistant import RuleAssistant
from bot.catalog import DemoCatalog
from bot.commerce import DemoCommerce
from bot.engine import Engine
from bot.intent_model import IntentModel
from bot.repository import Repository
from bot.service import BotService
from bot.settings import Settings
from fastapi.testclient import TestClient
from main import create_app


def main():
    with tempfile.TemporaryDirectory(prefix="dadtv-proy-") as temp:
        settings = Settings(database_path=str(Path(temp) / "demo.sqlite3"), admin_token="local-demo")
        repository = Repository(settings.database_path)
        service = BotService(
            settings, repository,
            Engine(settings, DemoCatalog(), DemoCommerce(), RuleAssistant(), IntentModel.load()),
            object(),
        )
        headers = {"Authorization": "Bearer local-demo"}
        with TestClient(create_app(settings, service)) as client:
            before = client.get("/admin/analytics?days=7", headers=headers).json()
            sent = client.post(
                "/admin/demo/chat", headers=headers,
                json={"phone": "51900000000", "message": "Quiero Netflix", "message_id": "proy-demo-1"},
            )
            sent.raise_for_status()
            after = client.get("/admin/analytics?days=7", headers=headers).json()
            invalid = client.post("/admin/model/predict", headers=headers, json={"text": " "})
        db = sqlite3.connect(settings.database_path)
        try:
            row = db.execute(
                "SELECT intent,confidence,margin,route,status,model_sha256,input_sha256 "
                "FROM model_events WHERE event_key='proy-demo-1'"
            ).fetchone()
        finally:
            db.close()
        report = {
            "environment": "isolated demo; synthetic contact; no external sends or sales",
            "input": "Quiero Netflix",
            "before_messages": before["messages_classified"],
            "http_chat": sent.status_code,
            "stored_prediction": dict(zip(
                ("intent", "confidence", "margin", "route", "status", "model_sha256", "input_sha256"), row
            )),
            "after_messages": after["messages_classified"],
            "product_interest_conversations": after["product_interest_conversations"],
            "invalid_input_http": invalid.status_code,
            "invalid_input_detail": invalid.json()["detail"],
        }
    target = Path(__file__).resolve().parents[2] / "evidence" / "proy_dashboard_demo.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Evidence: {target}")


if __name__ == "__main__":
    main()
