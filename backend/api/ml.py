from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import require_roles
from core.ml_detector import ml_runtime_status
from dependencies import get_mongo

router = APIRouter(prefix="/api/ml", tags=["ml"])


async def _app_settings(mongo: AsyncIOMotorDatabase) -> dict[str, Any]:
    return await mongo.settings.find_one({"_id": "app"}) or {}


@router.get("/status")
async def ml_status(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin", "analyst"))],
) -> dict:
    settings = await _app_settings(mongo)
    return {
        **ml_runtime_status(),
        "ml_enabled": bool(settings.get("ml_enabled", False)),
        "ml_score_weight": int(settings.get("ml_score_weight", 30) or 30),
        "ml_alert_threshold": int(settings.get("ml_alert_threshold", 70) or 70),
    }


@router.get("/predictions")
async def ml_predictions(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin", "analyst"))],
) -> dict:
    settings = await _app_settings(mongo)
    rows = []
    async for doc in mongo.user_profiles.find({}).sort("ml_score", -1):
        rows.append({
            "username": doc.get("username"),
            "host": doc.get("host"),
            "ml_score": doc.get("ml_score"),
            "ml_score_raw": doc.get("ml_score_raw"),
            "ml_status": doc.get("ml_status"),
            "ml_anomaly": doc.get("ml_anomaly", False),
            "risk_score": doc.get("risk_score", 0),
            "last_ml_update": doc.get("last_ml_update"),
            "features": doc.get("ml_features", {}),
        })
    return {"ml_enabled": bool(settings.get("ml_enabled", False)), "predictions": rows}


@router.get("/user/{username}/history")
async def ml_user_history(
    username: str,
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin", "analyst"))],
) -> dict:
    doc = await mongo.ml_score_history.find_one({"username": username}) or {}
    return {"username": username, "history": doc.get("history", [])}


@router.get("/analytics")
async def ml_analytics(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin", "analyst"))],
) -> dict:
    settings = await _app_settings(mongo)
    rows = [doc async for doc in mongo.user_profiles.find({"ml_score": {"$ne": None}}).sort("ml_score", -1)]
    distribution = {"NORMAL": 0, "MEDIUM": 0, "HIGH RISK": 0, "CRITICAL": 0}
    scatter_data = []
    feature_matrix = []
    top_flagged = []
    for doc in rows:
        status = str(doc.get("ml_status") or "NORMAL")
        distribution[status] = distribution.get(status, 0) + 1
        scatter_data.append({
            "username": doc.get("username"),
            "rule_score": int(doc.get("combined_rule_score") or 0),
            "ml_score": float(doc.get("ml_score") or 0),
            "status": status,
        })
        top_flagged.append({
            "username": doc.get("username"),
            "host": doc.get("host"),
            "ml_score": float(doc.get("ml_score") or 0),
            "status": status,
            "rule_score": int(doc.get("combined_rule_score") or 0),
            "combined": int(doc.get("risk_score") or 0),
            "features": doc.get("ml_features", {}),
            "last_updated": doc.get("last_ml_update"),
        })
        feature_matrix.append({"username": doc.get("username"), "features": doc.get("ml_features", {})})
    return {
        "ml_enabled": bool(settings.get("ml_enabled", False)),
        "distribution": distribution,
        "scatter_data": scatter_data,
        "top_flagged": top_flagged,
        "feature_matrix": feature_matrix,
    }
