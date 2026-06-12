from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import current_user, require_roles
from dependencies import get_mongo
from models.alert import AlertAction
from ws.realtime import manager

router = APIRouter(prefix="/api/threats", tags=["threats"])


def clean(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc


@router.get("")
async def list_alerts(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    status: str | None = None,
    severity: str | None = None,
    host: str | None = None,
    user: str | None = None,
) -> list[dict]:
    query = {}
    if status:
        query["status"] = status
    if severity:
        query["severity"] = severity
    if host:
        query["affected_host"] = host
    if user:
        query["affected_user"] = user
    return [clean(doc) async for doc in mongo.alerts.find(query).sort("triggered_at", -1).limit(500)]


@router.get("/stats")
async def threat_stats(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = await mongo.alerts.aggregate([
        {
            "$facet": {
                "open": [{"$match": {"status": "open"}}, {"$count": "count"}],
                "critical": [{"$match": {"status": "open", "severity": "critical"}}, {"$count": "count"}],
                "high": [{"$match": {"status": "open", "severity": "high"}}, {"$count": "count"}],
                "medium": [{"$match": {"status": "open", "severity": "medium"}}, {"$count": "count"}],
                "acknowledged": [{"$match": {"status": "acknowledged"}}, {"$count": "count"}],
                "resolved_today": [{"$match": {"status": "resolved", "resolved_at": {"$gte": today_start}}}, {"$count": "count"}],
                "suppressed": [{"$match": {"status": "suppressed"}}, {"$count": "count"}],
                "ml_anomalies_open": [{"$match": {"status": "open", "rule_name": "ML_ANOMALY_DETECTED"}}, {"$count": "count"}],
                "total_ever": [{"$count": "count"}],
            }
        }
    ]).to_list(length=1)
    row = rows[0] if rows else {}

    def count(name: str) -> int:
        values = row.get(name) or []
        return int(values[0]["count"]) if values else 0

    return {
        "open": count("open"),
        "critical": count("critical"),
        "high": count("high"),
        "medium": count("medium"),
        "acknowledged": count("acknowledged"),
        "resolved_today": count("resolved_today"),
        "suppressed": count("suppressed"),
        "ml_anomalies_open": count("ml_anomalies_open"),
        "total_ever": count("total_ever"),
    }


async def broadcast_alert_update(alert_id: str, mongo: AsyncIOMotorDatabase) -> None:
    doc = await mongo.alerts.find_one({"alert_id": alert_id})
    if doc:
        payload = clean(doc)
        await manager.broadcast({
            "type": "alert_status_change",
            "alert_id": payload.get("alert_id"),
            "new_status": payload.get("status"),
            "updated_by": payload.get("acknowledged_by") or payload.get("resolved_by") or payload.get("suppressed_by"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "data": payload,
            "count": 1,
            "ts": datetime.now(timezone.utc).isoformat(),
        })


@router.post("/{alert_id}/acknowledge")
async def acknowledge(alert_id: str, action: AlertAction, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    note = action.note or ""
    update = {"status": "acknowledged", "acknowledged_by": user["username"], "acknowledged_at": datetime.now(timezone.utc), "notes": note}
    op = {"$set": update}
    result = await mongo.alerts.update_one({"alert_id": alert_id}, op)
    if not result.matched_count:
        raise HTTPException(404, "Alert not found")
    await broadcast_alert_update(alert_id, mongo)
    return {"ok": True}


@router.post("/{alert_id}/resolve")
async def resolve(alert_id: str, action: AlertAction, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    update = {"status": "resolved", "resolved_by": user["username"], "resolved_at": datetime.now(timezone.utc), "resolved_notes": action.note or ""}
    op = {"$set": update}
    if action.note:
        op["$push"] = {"notes": action.note}
    result = await mongo.alerts.update_one({"alert_id": alert_id}, op)
    if not result.matched_count:
        raise HTTPException(404, "Alert not found")
    await broadcast_alert_update(alert_id, mongo)
    return {"ok": True}


@router.post("/{alert_id}/suppress")
async def suppress(alert_id: str, payload: dict, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    minutes = int(payload.get("duration_minutes", 60))
    update = {"status": "suppressed", "suppressed_by": user["username"], "suppressed_until": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    result = await mongo.alerts.update_one({"alert_id": alert_id}, {"$set": update})
    if not result.matched_count:
        raise HTTPException(404, "Alert not found")
    await broadcast_alert_update(alert_id, mongo)
    return {"ok": True}


@router.post("/{alert_id}/notes")
async def add_note(alert_id: str, action: AlertAction, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], _: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    result = await mongo.alerts.update_one({"alert_id": alert_id}, {"$push": {"notes": action.note or ""}})
    if not result.matched_count:
        raise HTTPException(404, "Alert not found")
    return {"ok": True}
