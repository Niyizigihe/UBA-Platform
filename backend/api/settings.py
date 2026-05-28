import asyncio
import smtplib
from email.message import EmailMessage
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import require_roles
from dependencies import default_settings, get_mongo

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def get_app_settings(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    doc = await mongo.settings.find_one({"_id": "app"}) or default_settings()
    doc.pop("_id", None)
    return doc


@router.put("")
async def update_app_settings(
    payload: dict[str, Any],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin"))],
) -> dict:
    allowed = set(default_settings()) - {"_id"}
    update = {k: v for k, v in payload.items() if k in allowed}
    await mongo.settings.update_one({"_id": "app"}, {"$set": update}, upsert=True)
    return await get_app_settings(mongo)


def _send_smtp_test(settings: dict, recipient: str) -> None:
    message = EmailMessage()
    sender = settings.get("smtp_from") or settings.get("smtp_username")
    message["Subject"] = "UBA Platform test notification"
    message["From"] = sender
    message["To"] = recipient
    message.set_content("UBA Platform email notifications are configured correctly.")

    with smtplib.SMTP(settings.get("smtp_host") or "smtp.gmail.com", int(settings.get("smtp_port") or 587), timeout=15) as smtp:
        smtp.starttls()
        smtp.login(settings.get("smtp_username") or "", settings.get("smtp_app_password") or "")
        smtp.send_message(message)


@router.post("/test-email")
async def test_email(
    payload: dict[str, Any],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin"))],
) -> dict:
    settings = await get_app_settings(mongo)
    recipient = payload.get("recipient") or (settings.get("alert_email_recipients") or [None])[0]
    if not recipient:
        raise HTTPException(status_code=400, detail="No email recipient configured")
    if not settings.get("smtp_username") or not settings.get("smtp_app_password"):
        raise HTTPException(status_code=400, detail="Gmail address and Google app password are required")
    try:
        await asyncio.to_thread(_send_smtp_test, settings, recipient)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SMTP test failed: {exc}") from exc
    return {"ok": True, "recipient": recipient}
