"""Reproducible PROY comparison. External evaluation is optional and read last.

The 2026 APF3 control test and prior APF2 split were already inspected. They
cannot be relabeled as an untouched final test. Pass a separately authorized,
reviewed CSV through --external-test for a later independent evaluation.
"""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from bot.intent_model import INTENTS
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "training_data.csv"
DEPLOYED = ROOT / "bot" / "model" / "intent_apf3.json"
DEFAULT_REPORT = ROOT.parent / "evidence" / "proy_model_comparison.json"
CLASSES = sorted(INTENTS)


def normalized(text):
    text = "".join(
        char for char in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(char)
    )
    return " ".join(text.split())


def read_csv(path, require_origin=False):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"text", "label", "origin"} | ({"reviewed_label"} if require_origin else set())
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Faltan columnas requeridas en {path.name}")
        rows = list(reader)
    if not rows:
        raise ValueError("El CSV esta vacio")
    seen = {}
    for row in rows:
        text, label = row["text"].strip(), row["label"].strip()
        origin = row["origin"].strip()
        if not text or label not in INTENTS:
            raise ValueError("Texto o etiqueta invalida")
        if origin not in {"real", "simulated", "controlled", "unknown"}:
            raise ValueError("Origen de fila invalido")
        if re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://|\+?\d{8,}", text):
            raise ValueError("El CSV contiene un posible correo, enlace o telefono")
        key = normalized(text)
        if key in seen:
            raise ValueError("Hay frases duplicadas o contradictorias tras normalizar")
        seen[key] = label
        if require_origin and (origin != "real" or row["reviewed_label"] != "true"):
            raise ValueError("La evaluacion externa exige origen real y etiqueta revisada")
    return rows, seen


def candidate(ngram_range, c):
    return make_pipeline(
        TfidfVectorizer(
            ngram_range=ngram_range, strip_accents="unicode", sublinear_tf=True,
            token_pattern=r"(?u)\b\w\w+\b",
        ),
        LogisticRegression(max_iter=2000, C=c, class_weight="balanced"),
    )


def score(model, texts, labels):
    predicted = model.predict(texts)
    return {
        "count": len(labels),
        "accuracy": float(accuracy_score(labels, predicted)),
        "macro_f1": float(f1_score(labels, predicted, labels=CLASSES, average="macro", zero_division=0)),
        "per_class": {
            name: {metric: float(values[metric]) if metric != "support" else int(values[metric])
                   for metric in ("precision", "recall", "f1-score", "support")}
            for name, values in classification_report(
                labels, predicted, labels=CLASSES, output_dict=True, zero_division=0
            ).items() if name in CLASSES
        },
        "confusion_matrix": confusion_matrix(labels, predicted, labels=CLASSES).tolist(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--external-test", type=Path, help="CSV privado, revisado y autorizado")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    rows, normalized_training = read_csv(DATA)
    labels = [row["label"].strip() for row in rows]
    texts = [row["text"].strip() for row in rows]
    if set(labels) != INTENTS:
        raise ValueError("Falta alguna de las seis clases")

    # Reuse the documented APF3 development split for descriptive comparison.
    # The old APF2 holdout remains outside training, selection and reporting.
    development, old_inspected = train_test_split(
        list(range(len(rows))), test_size=0.2, stratify=labels, random_state=42
    )
    train, validation = train_test_split(
        development, test_size=0.25,
        stratify=[labels[i] for i in development], random_state=23,
    )
    # Search only the inner training partition. Validation and the inspected
    # APF2 holdout are never used by the hyperparameter search.
    search = GridSearchCV(
        candidate((1, 1), 1),
        param_grid={
            "tfidfvectorizer__ngram_range": [(1, 1), (1, 2)],
            "logisticregression__C": [0.5, 1, 2, 4],
        },
        scoring="f1_macro",
        cv=StratifiedKFold(n_splits=3, shuffle=True, random_state=73),
        refit=True,
        n_jobs=1,
    )
    search.fit([texts[i] for i in train], [labels[i] for i in train])
    proy_config = {
        "ngram_range": search.best_params_["tfidfvectorizer__ngram_range"],
        "c": search.best_params_["logisticregression__C"],
    }
    configs = {
        "apf3_delivered_reproduced": {"ngram_range": (1, 1), "c": 4},
        "apf3_corrected_integrity_checks": {"ngram_range": (1, 1), "c": 4},
        "proy_cv_selected": proy_config,
    }
    models = {}
    results = {}
    baseline = DummyClassifier(strategy="most_frequent")
    baseline.fit([texts[i] for i in train], [labels[i] for i in train])
    baseline_result = score(baseline, [texts[i] for i in validation], [labels[i] for i in validation])
    for name, config in configs.items():
        model = candidate(**config)
        model.fit([texts[i] for i in train], [labels[i] for i in train])
        models[name] = model
        results[name] = score(
            model, [texts[i] for i in validation], [labels[i] for i in validation]
        )
    selected = max(results, key=lambda name: (
        results[name]["macro_f1"], results[name]["accuracy"],
        name == "apf3_delivered_reproduced",
    ))
    report = {
        "protocol": "Validacion descriptiva; no hay prueba final nueva autorizada",
        "dataset": {"path": "backend/data/training_data.csv", "sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
                    "count": len(rows), "unique_normalized": len(normalized_training),
                    "class_counts": dict(Counter(labels)),
                    "origin_counts": dict(Counter(row["origin"].strip() for row in rows)),
                    "origin": "fuente primaria no documentada"},
        "split": {"train": len(train), "validation": len(validation),
                  "old_inspected_excluded": len(old_inspected),
                  "outer_test_size": 0.2, "outer_random_state": 42,
                  "inner_test_size": 0.25, "inner_random_state": 23,
                  "stratified": True, "vectorizer_fit_only_on_train": True},
        "preprocessing": {"strip_accents": "unicode", "sublinear_tf": True,
                          "token_pattern": r"(?u)\b\w\w+\b", "word_ngrams_per_model": {
                              key: list(value["ngram_range"]) for key, value in configs.items()}},
        "proy_search": {
            "method": "GridSearchCV on inner training only",
            "grid": {"word_ngrams": [[1, 1], [1, 2]], "C": [0.5, 1, 2, 4]},
            "cv": "StratifiedKFold(n_splits=3, shuffle=True, random_state=73)",
            "scoring": "f1_macro", "best_params": {
                "ngram_range": list(proy_config["ngram_range"]), "C": proy_config["c"]},
            "best_cv_macro_f1": float(search.best_score_),
        },
        "classes_order": CLASSES,
        "baseline": {"strategy": "most_frequent", "validation_metrics": baseline_result},
        "validation_metrics": results,
        "selection_rule": "macro_f1, luego accuracy; empate conserva APF3 entregado",
        "selected_on_validation": selected,
        "deployed_model_sha256": hashlib.sha256(DEPLOYED.read_bytes()).hexdigest(),
        "model_change": "none" if selected == "apf3_delivered_reproduced" else "candidate_wins_validation_only",
        "external_test": None,
        "coherence_seven_criteria": {
            "business_scale": {"status": "unverified", "reason": "No se dispone de volumen real comparable de la MiPYME; corpus de 180 filas."},
            "ranges_and_units": {"status": "pass", "reason": "180 textos no vacios; todas las etiquetas pertenecen a las seis clases."},
            "logical_and_temporal": {"status": "unverified", "reason": "El CSV no conserva fecha, secuencia ni conversacion de origen."},
            "plausible_relationships": {"status": "unverified", "reason": "Sin origen por fila ni segunda anotacion no puede auditarse contra el negocio."},
            "signal_not_null_or_perfect": {"status": "pass" if baseline_result["macro_f1"] < results[selected]["macro_f1"] < 1 else "fail",
                                           "reason": "Comparacion con DummyClassifier en la validacion descriptiva."},
            "apf2_data_contract": {"status": "incomplete", "reason": "Texto, etiqueta y columna origin presentes; los 180 valores origin=unknown no acreditan procedencia y faltan fecha e identificador de conversacion."},
            "real_and_simulated_mix": {"status": "fail", "reason": "Las 180 filas originales tienen origen no documentado; no hay 30 casos reales autorizados y revisados para evaluacion externa."},
        },
        "improvement_eligibility": "exploratory_only; the seven coherence criteria do not all pass",
        "limitations": [
            "La fuente primaria de las 180 frases no fue documentada.",
            "La prueba APF3 previa y el holdout APF2 ya fueron vistos; no son finales independientes.",
            "APF3 corregido agrega control de integridad, no cambia la configuracion entrenada.",
            "La confianza del clasificador no es una probabilidad calibrada de acierto.",
        ],
    }
    # Do not open the external set until every configuration and selection is fixed.
    if args.external_test:
        external, normalized_external = read_csv(args.external_test, require_origin=True)
        if len(external) < 30:
            raise ValueError("Se requieren al menos 30 mensajes reales revisados")
        if set(normalized_external) & set(normalized_training):
            raise ValueError("La prueba externa comparte frases con el entrenamiento")
        x_external = [row["text"].strip() for row in external]
        y_external = [row["label"].strip() for row in external]
        report["external_test"] = {
            "count": len(external), "origin": "real declarado y etiqueta revisada; verificar autorizacion fuera del script",
            "sha256": hashlib.sha256(args.external_test.read_bytes()).hexdigest(),
            "class_counts": dict(Counter(y_external)),
            "classes_order": CLASSES,
            "metrics": {
                "baseline_most_frequent": score(baseline, x_external, y_external),
                **{name: score(model, x_external, y_external) for name, model in models.items()},
            },
        }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"selected": selected, "validation": {
        name: {"accuracy": value["accuracy"], "macro_f1": value["macro_f1"]}
        for name, value in results.items()}, "external_test_count":
        report["external_test"]["count"] if report["external_test"] else 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
