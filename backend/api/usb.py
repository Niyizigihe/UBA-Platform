from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.event_translator import translate_event
from core.time_utils import parse_any_datetime, utc_now
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/usb", tags=["usb"])


def raw_event_data(hit: dict) -> dict[str, Any]:
    return hit.get("_source", {}).get("winlog", {}).get("event_data", {}) or {}


def user_filter(username: str) -> dict:
    return {
        "bool": {
            "should": [
                {"term": {"winlog.event_data.SubjectUserName": username}},
                {"term": {"winlog.event_data.TargetUserName": username}},
                {"term": {"winlog.event_data.User": username}},
            ],
            "minimum_should_match": 1,
        }
    }


def non_system_drive(path: str | None) -> bool:
    if not path or len(path) < 3 or path[1:3] != ":\\":
        return False
    return path[0].upper() not in {"C", "D"}


def time_filter(days: int = 7) -> dict:
    return {"range": {"@timestamp": {"gte": f"now-{days}d"}}}


async def upsert_usb_device(mongo: AsyncIOMotorDatabase, event: dict, data: dict) -> None:
    instance_id = data.get("DeviceInstanceId") or data.get("DeviceInstanceID") or data.get("DeviceId")
    if not instance_id:
        return
    await mongo.usb_devices.update_one(
        {"device_instance_id": instance_id},
        {
            "$set": {
                "device_instance_id": instance_id,
                "device_name": data.get("DeviceDescription") or event.get("description"),
                "device_class": data.get("ClassName"),
                "last_seen": parse_any_datetime(event.get("timestamp")) or utc_now(),
            },
            "$setOnInsert": {"first_seen": parse_any_datetime(event.get("timestamp")) or utc_now()},
            "$addToSet": {"hosts": event.get("host"), "users": event.get("username")},
            "$inc": {"times_connected": 1},
        },
        upsert=True,
    )


@router.get("/events")
async def usb_events(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    host: str | None = None,
    user: str | None = None,
    page_size: int = Query(200, ge=1, le=1000),
) -> list[dict]:
    settings = await get_cached_settings(mongo)
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": "now-30d"}}},
        {"bool": {"should": [
            {"term": {"winlog.event_id": 6416}},
            {"term": {"winlog.channel": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
        ], "minimum_should_match": 1}},
    ]
    if host:
        filters.append({"term": {"host.name": host}})
    if user:
        filters.append(user_filter(user))
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=page_size,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_includes=["@timestamp", "host", "agent", "user", "winlog", "event", "message"],
    )
    rows = []
    for hit in response["hits"]["hits"]:
        event = translate_event(hit)
        source = hit.get("_source", {})
        if source.get("winlog", {}).get("channel") == "Microsoft-Windows-DriverFrameworks-UserMode/Operational":
            event = event or {}
            event.update({
                "timestamp": source.get("@timestamp"),
                "host": (source.get("host", {}).get("hostname") or source.get("host", {}).get("name") or source.get("winlog", {}).get("computer_name") or "UNKNOWN-HOST").upper(),
                "username": event.get("username") or "(system)",
                "event_id": source.get("winlog", {}).get("event_id"),
                "event_type": "USB Device",
                "activity_type": "usb_device",
                "description": source.get("message") or "USB device activity detected by DriverFrameworks",
                "severity": "medium",
                "hidden_by_default": False,
                "raw": source,
            })
        if not event or should_hide_event(event, settings):
            continue
        data = raw_event_data(hit)
        event.update({
            "device_name": data.get("DeviceDescription"),
            "device_type": data.get("ClassName") or data.get("DeviceClass"),
            "device_class": data.get("ClassName"),
            "device_instance_id": data.get("DeviceInstanceId") or data.get("DeviceInstanceID"),
        })
        if (event.get("device_type") or "").lower() in {"diskdrive", "disk", "usb"}:
            event["severity"] = "medium"
        await upsert_usb_device(mongo, event, data)
        rows.append(event)
    return rows


@router.get("/transfers")
async def usb_transfers(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    host: str | None = None,
    page_size: int = Query(100, ge=1, le=500),
) -> list[dict]:
    usb_rows = await usb_events(es, mongo, host=host, page_size=page_size)
    results: list[dict] = []
    for usb in usb_rows:
        ts = parse_any_datetime(usb.get("timestamp"))
        if not ts:
            continue
        file_filters: list[dict] = [
            {"range": {"@timestamp": {"gte": ts.isoformat(), "lte": (ts + timedelta(minutes=30)).isoformat()}}},
            {"terms": {"winlog.event_id": [11, 4663]}},
        ]
        if host or usb.get("host"):
            file_filters.append({"term": {"host.name": host or usb.get("host")}})
        if usb.get("username") and usb["username"] != "(system)":
            file_filters.append(user_filter(usb["username"]))
        response = await es.search(
            index=get_settings().es_index_pattern,
            query={"bool": {"filter": file_filters}},
            size=200,
            sort=[{"@timestamp": {"order": "asc"}}],
            source_includes=["@timestamp", "host", "user", "winlog", "file", "event", "message"],
        )
        files = []
        for hit in response["hits"]["hits"]:
            event = translate_event(hit)
            if event and non_system_drive(event.get("path")):
                files.append(event)
        if files:
            results.append({
                "timestamp": usb.get("timestamp"),
                "host": usb.get("host"),
                "username": usb.get("username"),
                "device_name": usb.get("device_name"),
                "device_instance_id": usb.get("device_instance_id"),
                "files_transferred": len(files),
                "severity": "high" if len(files) >= 5 else "medium",
                "description": f"Possible data transfer: {usb.get('username')} connected USB ({usb.get('device_name') or 'USB device'}) and created/modified {len(files)} files",
                "files": files[:50],
            })
    return results


@router.get("/devices")
async def usb_devices(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
) -> list[dict]:
    rows = []
    async for doc in mongo.usb_devices.find({}).sort("last_seen", -1):
        doc["id"] = str(doc.pop("_id"))
        rows.append(doc)
    if rows:
        return rows
    await usb_events(es, mongo, page_size=500)
    async for doc in mongo.usb_devices.find({}).sort("last_seen", -1):
        doc["id"] = str(doc.pop("_id"))
        rows.append(doc)
    return rows


@router.get("/setup-status")
async def usb_setup_status(es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> dict:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [time_filter(7)]}},
        size=0,
        aggs={
            "counts": {
                "filters": {
                    "filters": {
                        "event_6416_count": {"term": {"winlog.event_id": 6416}},
                        "driver_events_count": {"bool": {"should": [{"term": {"winlog.channel.keyword": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}}, {"term": {"winlog.channel": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}}], "minimum_should_match": 1}},
                    }
                }
            }
        },
    )
    buckets = response["aggregations"]["counts"]["buckets"]
    event_count = buckets["event_6416_count"]["doc_count"]
    driver_count = buckets["driver_events_count"]["doc_count"]
    if event_count:
        message = f"{event_count} removable storage audit events found in the last 7 days."
    elif driver_count:
        message = f"{driver_count} DriverFrameworks USB events found, but Security 6416 audit events are missing."
    else:
        message = "No USB events found. Enable Removable Storage auditing and ensure DriverFrameworks events are shipped."
    return {
        "event_6416_count": event_count,
        "driver_events_count": driver_count,
        "audit_policy_status": "unknown",
        "message": message,
    }
