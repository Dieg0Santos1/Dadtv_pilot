"""Retrospective, non-persisted ML aggregates from existing bot inbox messages."""

import math
import time
from collections import Counter

from bot.analytics import canonical_platform, historical_interests
from bot.intent_model import INTENTS, IntentPrediction


def historical_summary(repository, model, days, service_names=(), confidence=0.45, margin=0.15, now=None):
    if days not in {1, 7, 30, 90}:
        raise ValueError("Periodo no permitido")
    now = time.time() if now is None else now
    since = now - days * 86400
    with repository.transaction() as db:
        tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('inbox','model_events')"
            )
        }
        if "inbox" not in tables:
            rows = []
        else:
            first_live = None
            if "model_events" in tables:
                first_live = db.execute(
                    "SELECT MIN(occurred_at) FROM model_events WHERE account=?",
                    (repository.account,),
                ).fetchone()[0]
            query = (
                "SELECT phone,message,received_at FROM inbox WHERE account=? AND status='done' "
                "AND attachment=0 AND message<>'' AND received_at>=? "
            )
            args = [repository.account, since]
            if first_live is not None:
                query += "AND received_at<? "
                args.append(first_live)
            query += "ORDER BY phone,received_at,id"
            rows = db.execute(query, args).fetchall()
    prior = {}
    conversations = set()
    intents = {intent: set() for intent in INTENTS}
    products = {}
    clarifications = 0
    failures = 0
    for row in rows:
        phone, message, occurred_at = row["phone"], row["message"], row["received_at"]
        previous = prior.get(phone)
        sequence = previous[1] if previous and occurred_at - previous[0] <= 1800 else (
            previous[1] + 1 if previous else 1
        )
        prior[phone] = (occurred_at, sequence)
        conversation = (phone, sequence)
        conversations.add(conversation)
        try:
            prediction = model.predict(message)
            if not (
                isinstance(prediction, IntentPrediction)
                and prediction.intent in INTENTS
                and isinstance(prediction.in_vocabulary, bool)
                and math.isfinite(prediction.confidence)
                and math.isfinite(prediction.margin)
                and 0 <= prediction.confidence <= 1
                and 0 <= prediction.margin <= 1
            ):
                raise ValueError("Prediccion invalida")
        except Exception:
            failures += 1
            continue
        if (
            not prediction.in_vocabulary
            or prediction.confidence < confidence
            or prediction.margin < margin
        ):
            clarifications += 1
            continue
        intents[prediction.intent].add(conversation)
        if prediction.intent in {"consulta", "pedido"}:
            for key, label in historical_interests(message, service_names):
                products.setdefault((key, label), set()).add(conversation)
    interest = [
        {"key": key, "name": label, "conversations": len(chats)}
        for (key, label), chats in products.items()
    ]
    seen_platforms = {item["key"] for item in interest}
    for name in service_names:
        key, label = canonical_platform(name)
        if key and key not in seen_platforms:
            interest.append({"key": key, "name": label, "conversations": 0})
            seen_platforms.add(key)
    interest.sort(key=lambda row: (-row["conversations"], row["name"]))
    return {
        "period_days": days,
        "messages_classified": len(rows),
        "conversations": len(conversations),
        "intent_conversations": {key: len(value) for key, value in intents.items()},
        "product_interest_conversations": interest,
        "model_failures": failures,
        "clarifications": clarifications,
        "counting_rule": "Reclasificacion retrospectiva de mensajes guardados; una mencion por plataforma "
                         "y conversacion separada por 30 minutos de inactividad.",
        "source": "historical_inference_includes_controlled_tests",
        "warning": "Incluye pruebas del bot y etiquetas automaticas sin revision humana. "
                   "No representa por si sola demanda de clientes ni rutas que se tomaron en el pasado.",
    }
