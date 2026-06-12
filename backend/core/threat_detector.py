from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import uuid4

from elasticsearch import AsyncElasticsearch
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.es_utils import healthy_index_pattern
from core.event_translator import SUSPICIOUS_PROCESS_PATTERNS, translate_event
from core.notifications import notify_alert
from core.time_utils import KIGALI_TZ, make_aware, parse_any_datetime
from ws.realtime import manager

logger = logging.getLogger("uba.threat_detector")


async def get_app_settings(mongo: AsyncIOMotorDatabase) -> dict:
    return await mongo.settings.find_one({"_id": "app"}) or {}


async def insert_alert_once(mongo: AsyncIOMotorDatabase, alert: dict) -> None:
    suppressed = await mongo.alerts.find_one({
        "rule_name": alert["rule_name"],
        "affected_user": alert.get("affected_user"),
        "affected_host": alert.get("affected_host"),
        "status": "suppressed",
    })
    if suppressed and (suppress_until := make_aware(suppressed.get("suppress_until"))) and suppress_until > datetime.now(timezone.utc):
        return
    exists = await mongo.alerts.find_one({
        "rule_name": alert["rule_name"],
        "affected_user": alert.get("affected_user"),
        "affected_host": alert.get("affected_host"),
        "status": "open",
    })
    if exists:
        await mongo.alerts.update_one(
            {"_id": exists["_id"]},
            {
                "$inc": {"count": 1},
                "$set": {"last_triggered_at": datetime.now(timezone.utc), "description": alert.get("description", exists.get("description"))},
                "$push": {"raw_events": {"$each": alert.get("raw_events", []), "$slice": -25}},
            },
        )
        return
    alert["alert_id"] = str(uuid4())
    alert["triggered_at"] = datetime.now(timezone.utc)
    alert["last_triggered_at"] = alert["triggered_at"]
    alert["status"] = "open"
    alert["count"] = alert.get("count", 1)
    await mongo.alerts.insert_one(alert)
    await manager.broadcast({"type": "alert", "data": alert, "count": 1, "ts": datetime.now(timezone.utc).isoformat()})
    try:
        await notify_alert(mongo, alert)
    except Exception:
        pass


async def recent_events(es: AsyncElasticsearch, event_ids: list[int], minutes: int, size: int = 200) -> list[dict]:
    response = await es.search(
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": f"now-{minutes}m"}}}, {"terms": {"winlog.event_id": event_ids}}]}},
        size=size,
        sort=[{"@timestamp": "desc"}],
    )
    body = response.body if hasattr(response, "body") else response
    return body.get("hits", {}).get("hits", [])


async def detect_threats(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase) -> None:
    settings = await get_app_settings(mongo)
    brute_window = settings.get("brute_force_window_minutes", 5)
    brute_threshold = settings.get("brute_force_threshold", 5)

    failure_hits = await recent_events(es, [4625], brute_window, 1000)
    failures_by_user_host: dict[tuple[str, str], list[dict]] = {}
    for hit in failure_hits:
        event = translate_event(hit)
        if not event:
            continue
        key = (event["username"], event["host"])
        failures_by_user_host.setdefault(key, []).append(event)
    for (user, host), events in failures_by_user_host.items():
        count = len(events)
        logger.info("[ThreatDetector] Brute force check for %s@%s: found %s failed logins", user, host, count)
        logger.info("[ThreatDetector] Threshold: %s, Window: %smin", brute_threshold, brute_window)
        if count >= brute_threshold:
            logger.info("[ThreatDetector] Creating alert: BRUTE_FORCE_LOGIN for %s", user)
            await insert_alert_once(mongo, {"rule_name": "BRUTE_FORCE_LOGIN", "severity": "critical" if count >= 10 else "high", "affected_user": user, "affected_host": host, "description": f"{count} failed login attempts for {user} on {host} within {brute_window} minutes", "event_ids": [4625], "raw_events": [event["raw"] for event in events[:25]], "count": count})

    delete_threshold = settings.get("mass_file_deletion_threshold", 20)
    delete_window = settings.get("mass_file_window_minutes", 10)
    deletions = await es.search(
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": f"now-{delete_window}m"}}}, {"terms": {"winlog.event_id": [23, 4660]}}]}},
        size=0,
        aggs={"by_user": {"terms": {"field": "winlog.event_data.SubjectUserName", "size": 50}}},
    )
    deletions_body = deletions.body if hasattr(deletions, "body") else deletions
    for bucket in deletions_body.get("aggregations", {}).get("by_user", {}).get("buckets", []):
        if bucket["doc_count"] >= delete_threshold:
            await insert_alert_once(mongo, {"rule_name": "MASS_FILE_DELETION", "severity": "critical" if bucket["doc_count"] >= 50 else "high", "affected_user": bucket["key"], "affected_host": None, "description": f"{bucket['doc_count']} file deletions within {delete_window} minutes", "event_ids": [23, 4660], "raw_events": []})

    tz = ZoneInfo(settings.get("timezone", "Africa/Kigali")) if settings.get("timezone") else KIGALI_TZ
    now_local = datetime.now(tz)
    start_h, start_m = [int(x) for x in settings.get("off_hours_start", "18:00").split(":")]
    end_h, end_m = [int(x) for x in settings.get("off_hours_end", "08:00").split(":")]
    off_hours = await recent_events(es, [4624], 60, 100)
    for hit in off_hours:
        event = translate_event(hit)
        logon_type = str(event["raw"].get("winlog", {}).get("event_data", {}).get("LogonType", ""))
        if logon_type not in {"2", "7", "10"}:
            continue
        event_ts = parse_any_datetime(hit.get("_source", {}).get("@timestamp"))
        login_local = event_ts.astimezone(tz) if event_ts else now_local
        in_working_day = login_local.isoweekday() in settings.get("working_days", [1, 2, 3, 4, 5])
        in_off_hours = not in_working_day or login_local.time() >= login_local.replace(hour=start_h, minute=start_m).time() or login_local.time() < login_local.replace(hour=end_h, minute=end_m).time()
        if not in_off_hours:
            continue
        login_time = login_local.strftime("%I:%M %p")
        login_label = "RDP" if logon_type == "10" else ("Unlock" if logon_type == "7" else "Interactive (local console)")
        description = (
            f"OFF-HOURS ACCESS DETECTED: {event['username']} logged in to {event['host']} at {login_time} "
            f"(outside working hours {settings.get('off_hours_end', '08:00')}-{settings.get('off_hours_start', '18:00')}). "
            f"Login type: {login_label}."
        )
        await insert_alert_once(mongo, {"rule_name": "OFF_HOURS_ACCESS", "severity": "medium", "affected_user": event["username"], "affected_host": event["host"], "description": description, "event_ids": [4624], "raw_events": [event["raw"]]})

    immediate = await recent_events(es, [4624, 4672, 4720, 7045, 4740, 4103, 4104, 1, 4688, 23, 4660, 6416], 60)
    for hit in immediate:
        event = translate_event(hit)
        eid = event["event_id"]
        text = (event["description"] + " " + str(event["raw"])).lower()
        if eid == 4720:
            await insert_alert_once(mongo, {"rule_name": "NEW_USER_CREATION", "severity": "high", "affected_user": event["username"], "affected_host": event["host"], "description": event["description"], "event_ids": [eid], "raw_events": [event["raw"]]})
        elif eid == 7045:
            await insert_alert_once(mongo, {"rule_name": "SERVICE_INSTALLED", "severity": "critical", "affected_user": event["username"], "affected_host": event["host"], "description": event["description"], "event_ids": [eid], "raw_events": [event["raw"]]})
        elif eid == 4740:
            await insert_alert_once(mongo, {"rule_name": "ACCOUNT_LOCKOUT", "severity": "medium", "affected_user": event["username"], "affected_host": event["host"], "description": event["description"], "event_ids": [eid], "raw_events": [event["raw"]]})
        elif any(pattern in text for pattern in SUSPICIOUS_PROCESS_PATTERNS):
            sev = "critical" if any(p in text for p in ["mimikatz", "pwdump", "cachedump", "gsecdump"]) else "high"
            recent_admin = await mongo.alerts.find_one({"rule_name": "ADMIN_PRIVILEGE_USE", "affected_user": event["username"], "affected_host": event["host"], "triggered_at": {"$gte": datetime.now(timezone.utc) - timedelta(minutes=5)}})
            await insert_alert_once(mongo, {"rule_name": "SUSPICIOUS_COMMAND", "severity": sev, "affected_user": event["username"], "affected_host": event["host"], "description": event["description"], "event_ids": [eid], "raw_events": [event["raw"]]})
            if not recent_admin:
                await insert_alert_once(mongo, {"rule_name": "ADMIN_PRIVILEGE_USE", "severity": "critical", "affected_user": event["username"], "affected_host": event["host"], "description": f"Privileged user executed suspicious command: {event['description']}", "event_ids": [4672, eid], "raw_events": [event["raw"]]})
        if eid == 6416:
            transfer = await es.count(index=await healthy_index_pattern(es, get_settings().es_index_pattern), query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30m"}}}, {"terms": {"winlog.event_id": [11, 4663]}}, {"term": {"winlog.event_data.SubjectUserName": event["username"]}}]}})
            transfer_count = transfer.body.get("count", 0) if hasattr(transfer, "body") else transfer.get("count", 0)
            if transfer_count >= settings.get("usb_transfer_file_threshold", 10):
                await insert_alert_once(mongo, {"rule_name": "USB_MASS_TRANSFER", "severity": "high", "affected_user": event["username"], "affected_host": event["host"], "description": f"USB connection followed by {transfer_count} file operations", "event_ids": [6416, 11, 4663], "raw_events": [event["raw"]]})
        if eid == 4624:
            source_host = event["raw"].get("source", {}).get("domain") or event["ip"]
            target_host = event["host"]
            if source_host and not await mongo.host_access_history.find_one({"source_host": source_host, "target_host": target_host}):
                await mongo.host_access_history.insert_one({"source_host": source_host, "target_host": target_host, "first_seen": datetime.now(timezone.utc)})
                await insert_alert_once(mongo, {"rule_name": "FIRST_TIME_HOST_ACCESS", "severity": "medium", "affected_user": event["username"], "affected_host": target_host, "description": f"First observed access from {source_host} to {target_host}", "event_ids": [4624], "raw_events": [event["raw"]]})

    await asyncio.sleep(0)
