from __future__ import annotations

import asyncio
from email.message import EmailMessage
import smtplib

from motor.motor_asyncio import AsyncIOMotorDatabase


def _send_email_sync(settings: dict, subject: str, body: str) -> None:
    recipients = [item for item in settings.get("alert_email_recipients", []) if item]
    if not recipients:
        return
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.get("smtp_from") or settings.get("smtp_username")
    message["To"] = ", ".join(recipients)
    message.set_content(body)
    with smtplib.SMTP(settings.get("smtp_host", "smtp.gmail.com"), int(settings.get("smtp_port", 587)), timeout=15) as smtp:
        smtp.starttls()
        smtp.login(settings.get("smtp_username", ""), settings.get("smtp_app_password", ""))
        smtp.send_message(message)


async def notify_alert(mongo: AsyncIOMotorDatabase, alert: dict) -> None:
    settings = await mongo.settings.find_one({"_id": "app"}) or {}
    if not settings.get("alert_email_enabled"):
        return
    subject = f"UBA {alert.get('severity', '').upper()} alert: {alert.get('rule_name')}"
    body = "\n".join(
        [
            f"Rule: {alert.get('rule_name')}",
            f"Severity: {alert.get('severity')}",
            f"User: {alert.get('affected_user') or '-'}",
            f"Host: {alert.get('affected_host') or '-'}",
            f"Description: {alert.get('description')}",
        ]
    )
    await asyncio.to_thread(_send_email_sync, settings, subject, body)
