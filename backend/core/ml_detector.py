from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from config import ROOT_DIR

logger = logging.getLogger("uba.ml")

REFERENCE_MODEL_DIR = ROOT_DIR / "reference" / "insider-threat" / "models"
FALLBACK_MODEL_DIR = ROOT_DIR / "reference" / "insider-threat" / "data" / "processed"

FEATURE_NAMES = [
    "total_logins",
    "after_hours_logins",
    "weekend_logins",
    "unique_pcs",
    "after_hours_ratio",
    "usb_events",
    "unique_devices",
    "total_emails",
    "external_emails",
    "avg_email_size",
    "emails_with_attachments",
    "external_ratio",
    "is_admin",
    "is_finance",
]


@dataclass(frozen=True)
class MLArtifacts:
    supervised_model: Any
    anomaly_model: Any
    metadata: dict[str, Any]
    feature_names: list[str]
    source_paths: dict[str, str]
    model_type: str


def _first_existing(*paths: Path) -> Path:
    for path in paths:
        if path.exists():
            return path
    raise FileNotFoundError(", ".join(str(path) for path in paths))


def _load_pickle(path: Path) -> Any:
    return joblib.load(path)


@lru_cache(maxsize=1)
def load_ml_artifacts() -> MLArtifacts:
    rf_path = _first_existing(
        REFERENCE_MODEL_DIR / "random_forest_model.pkl",
        FALLBACK_MODEL_DIR / "threat_model.pkl",
    )
    iso_path = _first_existing(
        REFERENCE_MODEL_DIR / "isolation_forest_model.pkl",
        FALLBACK_MODEL_DIR / "anomaly_model.pkl",
    )
    meta_path = _first_existing(
        REFERENCE_MODEL_DIR / "model_metadata.json",
        FALLBACK_MODEL_DIR / "model_metadata.json",
    )
    names_path = _first_existing(
        REFERENCE_MODEL_DIR / "feature_names.pkl",
        FALLBACK_MODEL_DIR / "feature_cols.pkl",
    )

    with meta_path.open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)
    feature_names = list(_load_pickle(names_path))
    if feature_names != FEATURE_NAMES:
        logger.warning("[ML] Reference feature names differ from built-in defaults: %s", feature_names)

    return MLArtifacts(
        supervised_model=_load_pickle(rf_path),
        anomaly_model=_load_pickle(iso_path),
        metadata=metadata,
        feature_names=feature_names,
        model_type="RandomForest + IsolationForest",
        source_paths={
            "supervised_model": str(rf_path),
            "anomaly_model": str(iso_path),
            "metadata": str(meta_path),
            "feature_names": str(names_path),
        },
    )


def feature_template(overrides: dict[str, Any] | None = None) -> dict[str, float]:
    data = {name: 0.0 for name in FEATURE_NAMES}
    if overrides:
        for key, value in overrides.items():
            if key in data:
                try:
                    data[key] = float(value or 0)
                except (TypeError, ValueError):
                    data[key] = 0.0
    return data


def ml_status(score_0_to_1: float) -> str:
    if score_0_to_1 >= 0.75:
        return "CRITICAL"
    if score_0_to_1 >= 0.50:
        return "HIGH RISK"
    if score_0_to_1 >= 0.30:
        return "MEDIUM"
    return "NORMAL"


def _scale_anomaly(raw_score: float, metadata: dict[str, Any]) -> float:
    min_value = float(metadata.get("anomaly_scale_min", raw_score))
    max_value = float(metadata.get("anomaly_scale_max", raw_score))
    if max_value <= min_value:
        return 0.0
    return max(0.0, min(1.0, (raw_score - min_value) / (max_value - min_value)))


def score_user_features(username: str, features: dict[str, Any]) -> dict[str, Any]:
    artifacts = load_ml_artifacts()
    ordered = artifacts.feature_names or FEATURE_NAMES
    prepared = feature_template(features)
    vector = np.array([[prepared[name] for name in ordered]], dtype=float)
    vector = np.nan_to_num(vector, nan=0.0, posinf=0.0, neginf=0.0)

    supervised_score = float(artifacts.supervised_model.predict_proba(vector)[0][1])
    anomaly_raw = float(-artifacts.anomaly_model.score_samples(vector)[0])
    anomaly_score = _scale_anomaly(anomaly_raw, artifacts.metadata)
    final_score = max(0.0, min(1.0, 0.80 * supervised_score + 0.20 * anomaly_score))
    status = ml_status(final_score)
    baseline = {name: float(artifacts.metadata.get("feature_baselines", {}).get(name, 0.0) or 0.0) for name in ordered}
    weighted_deltas = sorted(
        (
            {
                "feature": name,
                "value": prepared[name],
                "baseline": baseline.get(name, 0.0),
                "delta": prepared[name] - baseline.get(name, 0.0),
            }
            for name in ordered
        ),
        key=lambda item: abs(item["delta"]),
        reverse=True,
    )
    explanations = [
        f"{item['feature']}: value={item['value']:.2f}, baseline={item['baseline']:.2f}, delta={item['delta']:+.2f}"
        for item in weighted_deltas[:5]
        if abs(item["delta"]) > 0
    ]
    if supervised_score >= 0.7:
        explanations.insert(0, f"Supervised model classified this behavior as risky ({supervised_score * 100:.1f}%).")
    if anomaly_score >= 0.5:
        explanations.insert(0, f"Isolation forest detected deviation from baseline ({anomaly_score * 100:.1f}%).")

    logger.info(
        "[ML] user=%s features=%s supervised=%.4f anomaly_raw=%.4f anomaly_scaled=%.4f final=%.4f status=%s explanations=%s",
        username,
        {name: prepared[name] for name in ordered},
        supervised_score,
        anomaly_raw,
        anomaly_score,
        final_score,
        status,
        explanations,
    )
    return {
        "feature_names": ordered,
        "features": {name: prepared[name] for name in ordered},
        "supervised_score": supervised_score,
        "anomaly_raw": anomaly_raw,
        "anomaly_score": anomaly_score,
        "final_score": final_score,
        "status": status,
        "explanations": explanations,
        "paths": artifacts.source_paths,
        "model_type": artifacts.model_type,
    }


def ml_runtime_status() -> dict[str, Any]:
    try:
        artifacts = load_ml_artifacts()
        return {
            "is_loaded": True,
            "model_type": artifacts.model_type,
            "feature_names": artifacts.feature_names,
            "paths": artifacts.source_paths,
        }
    except Exception as exc:
        logger.error("[ML] Failed to load model artifacts: %s", exc)
        return {"is_loaded": False, "model_type": None, "error": str(exc), "feature_names": FEATURE_NAMES, "paths": {}}
