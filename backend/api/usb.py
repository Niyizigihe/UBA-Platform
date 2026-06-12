from __future__ import annotations

import re
from datetime import timedelta
from typing import Annotated, Any

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.es_utils import healthy_index_pattern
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


def time_range_to_gte(value: str) -> str:
    mapping = {
        "15m": "now-15m",
        "1h": "now-1h",
        "6h": "now-6h",
        "24h": "now-24h",
        "7d": "now-7d",
        "30d": "now-30d",
    }
    return mapping.get(value, "now-24h")


def likely_usb_message(text: str | None) -> bool:
    lower = str(text or "").lower()
    return any(token in lower for token in (
        "usb", "usbstor", "removable", "mass storage", "disk&ven_", "vid_", "pid_",
        "driverframeworks-usermode", "storahci", "diskdrive", "flash drive", "kingston",
        "sandisk", "datatraveler", "volume arrival", "device started", "device configured",
        "removable media", "storage volume", "mounted", "portable device", "usb mass",
    ))


def extract_usb_name(description: str | None, instance_id: str | None) -> str:
    if instance_id:
        # e.g., USBSTOR\Disk&Ven_SanDisk&Prod_Ultra_Fit&Rev_1.00\4C530001131103117491&0
        ven_match = re.search(r'Ven_([^&\\]+)', instance_id, re.IGNORECASE)
        prod_match = re.search(r'Prod_([^&\\]+)', instance_id, re.IGNORECASE)
        if ven_match and prod_match:
            ven = ven_match.group(1).replace('_', ' ')
            prod = prod_match.group(1).replace('_', ' ')
            return f"{ven} {prod}".strip()
    return str(description or "Unknown USB Device")


async def upsert_usb_device(mongo: AsyncIOMotorDatabase, event: dict, data: dict) -> None:
    instance_id = data.get("DeviceInstanceId") or data.get("DeviceInstanceID") or data.get("DeviceId") or data.get("DeviceID") or event.get("device_instance_id")
    if not instance_id:
        return
    ts = parse_any_datetime(event.get("timestamp")) or utc_now()
    
    await mongo.usb_devices.update_one(
        {"device_instance_id": instance_id},
        {
            "$max": {"last_seen": ts},
            "$min": {"first_seen": ts},
            "$set": {
                "device_instance_id": instance_id,
                "device_name": extract_usb_name(data.get("DeviceDescription") or event.get("description"), instance_id),
                "device_class": data.get("ClassName"),
            },
            "$addToSet": {
                "hosts": event.get("host"), 
                "users": event.get("username"),
                "connection_timestamps": ts.isoformat()
            },
        },
        upsert=True,
    )


@router.get("/events")
async def usb_events(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    host: str | None = None,
    user: str | None = None,
    time_range: str = "24h",
    page_size: int = Query(200, ge=1, le=1000),
) -> list[dict]:
    settings = await get_cached_settings(mongo)
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": time_range_to_gte(time_range)}}},
        {"bool": {"should": [
            {"term": {"winlog.event_id": 6416}},
            {"term": {"winlog.channel": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
            {"term": {"winlog.channel.keyword": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
            {"term": {"winlog.channel": "Microsoft-Windows-Kernel-PnP/Configuration"}},
            {"term": {"winlog.channel.keyword": "Microsoft-Windows-Kernel-PnP/Configuration"}},
            {"term": {"winlog.channel": "Microsoft-Windows-Partition/Diagnostic"}},
            {"term": {"winlog.channel.keyword": "Microsoft-Windows-Partition/Diagnostic"}},
        ], "minimum_should_match": 1}},
    ]
    if host:
        filters.append({"bool": {"should": [{"term": {"host.hostname.keyword": host}}, {"term": {"host.name.keyword": host}}, {"term": {"winlog.computer_name.keyword": host}}, {"match_phrase": {"host.hostname": host}}, {"match_phrase": {"host.name": host}}, {"match_phrase": {"winlog.computer_name": host}}], "minimum_should_match": 1}})
    if user:
        filters.append(user_filter(user))
    response = await es.search(
        index=index,
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=page_size,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_includes=["@timestamp", "host", "agent", "user", "winlog", "event", "message"],
    )
    body = response.body if hasattr(response, "body") else response
    rows = []
    for hit in body.get("hits", {}).get("hits", []):
        event = translate_event(hit)
        source = hit.get("_source", {})
        channel = str(source.get("winlog", {}).get("channel") or "")
        message = str(source.get("message") or "")
        if channel in {
            "Microsoft-Windows-DriverFrameworks-UserMode/Operational",
            "Microsoft-Windows-Kernel-PnP/Configuration",
            "Microsoft-Windows-Partition/Diagnostic",
        }:
            if not likely_usb_message(message):
                continue
            event = event or {}
            event.update({
                "timestamp": source.get("@timestamp"),
                "host": (source.get("host", {}).get("hostname") or source.get("host", {}).get("name") or source.get("winlog", {}).get("computer_name") or "UNKNOWN-HOST").upper(),
                "username": event.get("username") or "(system)",
                "event_id": source.get("winlog", {}).get("event_id"),
                "event_type": "USB Device",
                "activity_type": "usb_device",
                "description": source.get("message") or "USB/flash storage activity detected by Windows device logs",
                "severity": "medium",
                "explanation": "Windows device logs indicate USB or removable storage activity. Security Event 6416 provides richer device names and user attribution when Removable Storage auditing is enabled.",
                "hidden_by_default": False,
                "raw": source,
            })
        if not event or should_hide_event(event, settings):
            continue
        data = raw_event_data(hit)
        event.update({
            "device_name": data.get("DeviceDescription") or data.get("DeviceName") or event.get("device_name"),
            "device_type": data.get("ClassName") or data.get("DeviceClass") or event.get("device_class"),
            "device_class": data.get("ClassName") or data.get("DeviceClass") or event.get("device_class"),
            "device_instance_id": data.get("DeviceInstanceId") or data.get("DeviceInstanceID") or data.get("DeviceId") or data.get("DeviceID") or event.get("device_instance_id"),
        })
        if (event.get("device_type") or "").lower() in {"diskdrive", "disk", "usb"} or likely_usb_message(event.get("description")):
            event["severity"] = "medium"
        await upsert_usb_device(mongo, event, data)
        rows.append(event)
    return rows


@router.get("/transfers")
async def usb_transfers(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    host: str | None = None,
    time_range: str = "24h",
    page_size: int = Query(100, ge=1, le=500),
) -> list[dict]:
    usb_rows = await usb_events(es, mongo, host=host, time_range=time_range, page_size=page_size)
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
            h = host or usb.get("host")
            file_filters.append({"bool": {"should": [{"term": {"host.hostname.keyword": h}}, {"term": {"host.name.keyword": h}}, {"term": {"winlog.computer_name.keyword": h}}, {"match_phrase": {"host.hostname": h}}, {"match_phrase": {"host.name": h}}, {"match_phrase": {"winlog.computer_name": h}}], "minimum_should_match": 1}})
        if usb.get("username") and usb["username"] != "(system)":
            file_filters.append(user_filter(usb["username"]))
        response = await es.search(
            index=await healthy_index_pattern(es, get_settings().es_index_pattern),
            query={"bool": {"filter": file_filters}},
            size=200,
            sort=[{"@timestamp": {"order": "asc"}}],
            source_includes=["@timestamp", "host", "user", "winlog", "file", "event", "message"],
        )
        files = []
        body = response.body if hasattr(response, "body") else response
        for hit in body.get("hits", {}).get("hits", []):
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
        doc["times_connected"] = len(doc.get("connection_timestamps", [1]))
        rows.append(doc)
    if rows:
        return rows
    await usb_events(es, mongo, page_size=500)
    async for doc in mongo.usb_devices.find({}).sort("last_seen", -1):
        doc["id"] = str(doc.pop("_id"))
        doc["times_connected"] = len(doc.get("connection_timestamps", [1]))
        rows.append(doc)
    return rows


@router.get("/setup-status")
async def usb_setup_status(es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> dict:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [time_filter(7)]}},
        size=0,
        aggs={
            "counts": {
                "filters": {
                    "filters": {
                        "event_6416_count": {"term": {"winlog.event_id": 6416}},
                        "driver_events_count": {"bool": {"should": [
                            {"term": {"winlog.channel.keyword": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
                            {"term": {"winlog.channel": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
                            {"term": {"winlog.channel.keyword": "Microsoft-Windows-Kernel-PnP/Configuration"}},
                            {"term": {"winlog.channel": "Microsoft-Windows-Kernel-PnP/Configuration"}},
                            {"term": {"winlog.channel.keyword": "Microsoft-Windows-Partition/Diagnostic"}},
                            {"term": {"winlog.channel": "Microsoft-Windows-Partition/Diagnostic"}},
                        ], "minimum_should_match": 1}},
                    }
                }
            }
        },
    )
    buckets = response.body.get("aggregations", {}).get("counts", {}).get("buckets", {})
    event_count = buckets.get("event_6416_count", {}).get("doc_count", 0)
    driver_count = buckets.get("driver_events_count", {}).get("doc_count", 0)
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
