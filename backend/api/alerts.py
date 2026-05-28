from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import require_roles
from dependencies import get_mongo
from models.alert import AlertAction
from ws.realtime import manager

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


async def _update(alert_id: str, mongo: AsyncIOMotorDatabase, update: dict) -> dict:
    result = await mongo.alerts.update_one({"alert_id": alert_id}, update)
    if not result.matched_count:
        raise HTTPException(404, "Alert not found")
    doc = await mongo.alerts.find_one({"alert_id": alert_id})
    payload = {**{k: v for k, v in doc.items() if k != "_id"}, "id": str(doc["_id"])}
    await manager.broadcast({"type": "alert_status_change", "data": payload, "count": 1, "ts": datetime.now(timezone.utc).isoformat()})
    return {"ok": True}


@router.post("/{alert_id}/acknowledge")
async def acknowledge(alert_id: str, action: AlertAction, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    op = {
        "$set": {
            "status": "acknowledged",
            "acknowledged_by": user["username"],
            "acknowledged_at": datetime.now(timezone.utc),
            "notes": action.note or "",
        }
    }
    return await _update(alert_id, mongo, op)


@router.post("/{alert_id}/resolve")
async def resolve(alert_id: str, action: AlertAction, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    op = {
        "$set": {
            "status": "resolved",
            "resolved_by": user["username"],
            "resolved_at": datetime.now(timezone.utc),
            "resolved_notes": action.note or "",
        }
    }
    return await _update(alert_id, mongo, op)


@router.post("/{alert_id}/suppress")
async def suppress(alert_id: str, payload: dict, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    minutes = int(payload.get("duration_minutes", 60))
    return await _update(alert_id, mongo, {"$set": {"status": "suppressed", "suppressed_by": user["username"], "suppressed_until": datetime.now(timezone.utc) + timedelta(minutes=minutes)}})
