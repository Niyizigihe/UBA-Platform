from __future__ import annotations

import csv
import io
import time
import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse

from config import get_settings
from core.auth import current_user, validate_token
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.event_translator import translate_event
from core.time_utils import utc_now
from dependencies import get_es, get_mongo
from models.log_event import LogsResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

router = APIRouter(prefix="/api/logs", tags=["logs"])
logger = logging.getLogger("uba.logs")

SOURCE_FIELDS = [
    "@timestamp", "host", "agent", "user", "source", "destination", "process", "file", "dns", "network",
    "message", "event", "winlog", "uba",
]

EVENT_TYPE_IDS = {
    "Authentication": [4624, 4625, 4634, 4647, 4648, 4672, 4740, 4768, 4769, 4776],
    "Process Launch": [1, 4688],
    "Process Exit": [5, 4689],
    "File Created": [11],
    "File Deleted": [23, 4660],
    "File Accessed": [4663],
    "Network Connection": [3, 5156],
    "Website Visit": [22],
    "USB Device": [6416],
    "PowerShell": [4103, 4104, 400],
    "System": [6005, 6006, 6008, 1074, 42, 107, 4800, 4801, 4647, 4634],
}


def default_time_from() -> str:
    return (utc_now() - timedelta(hours=24)).isoformat()


def build_filters(params: dict) -> list[dict]:
    filters: list[dict] = []
    if not params.get("last_n"):
        time_filter = {"range": {"@timestamp": {"gte": params.get("time_from") or default_time_from()}}}
        if params.get("time_to"):
            time_filter["range"]["@timestamp"]["lte"] = params["time_to"]
        filters.append(time_filter)
    if params.get("host"):
        filters.append({"bool": {"should": [{"term": {"host.hostname.keyword": params["host"]}}, {"term": {"host.name.keyword": params["host"]}}, {"match_phrase": {"host.hostname": params["host"]}}, {"match_phrase": {"host.name": params["host"]}}], "minimum_should_match": 1}})
    if params.get("username"):
        filters.append({
            "bool": {
                "should": [
                    {"term": {"winlog.event_data.TargetUserName": params["username"]}},
                    {"term": {"winlog.event_data.SubjectUserName": params["username"]}},
                    {"term": {"winlog.event_data.User": params["username"]}},
                    {"term": {"user.name": params["username"]}},
                ],
                "minimum_should_match": 1,
            }
        })
    if params.get("event_id"):
        filters.append({"term": {"winlog.event_id": int(params["event_id"])}})
    elif params.get("event_type") in EVENT_TYPE_IDS:
        filters.append({"terms": {"winlog.event_id": EVENT_TYPE_IDS[params["event_type"]]}})
    if params.get("search"):
        filters.append({"multi_match": {"query": params["search"], "fields": ["uba.description", "message"]}})
    return filters


@router.get("", response_model=LogsResponse)
async def list_logs(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(current_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    host: str | None = None,
    username: str | None = None,
    event_type: str | None = None,
    severity: str | None = None,
    event_id: int | None = None,
    search: str | None = None,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
    last_n: int | None = Query(None, ge=1, le=50000),
    show_system_events: bool = False,
    show_background_processes: bool = False,
    show_loopback_network: bool = False,
) -> dict:
    started = time.perf_counter()
    size = min(last_n or max(page_size, 500), 500)
    params = {
        "host": host,
        "username": username,
        "event_id": event_id,
        "event_type": event_type,
        "search": search,
        "time_from": time_from.isoformat() if time_from else None,
        "time_to": time_to.isoformat() if time_to else None,
        "last_n": last_n,
    }
    settings = await get_cached_settings(mongo)
    query = {"bool": {"filter": build_filters(params), "must_not": build_detection_must_not(settings)}}
    if page > 1 and not last_n:
        # Avoid deep from/size use. Clients can pass last_n or narrow time filters for large historical searches.
        from_value = min((page - 1) * page_size, 9999)
    else:
        from_value = 0
    response = await es.search(
        index=get_settings().es_index_pattern,
        query=query,
        sort=[{"@timestamp": {"order": "desc"}}, {"_shard_doc": "desc"}],
        size=size,
        from_=from_value,
        source_includes=SOURCE_FIELDS,
        track_total_hits=True,
    )
    translated = [event for hit in response["hits"]["hits"] if (event := translate_event(hit)) is not None]
    visible_hidden_types = {"DNS Background", "Internal Connection", "Browser Connections", "App Network Activity"}
    if not (show_system_events or show_background_processes or show_loopback_network or event_type in visible_hidden_types):
        translated = [log for log in translated if not log.get("hidden_by_default")]
    translated = [log for log in translated if not should_hide_event(log, settings, event_type)]
    if event_type:
        translated = [log for log in translated if log["event_type"] == event_type]
    if severity:
        translated = [log for log in translated if log["severity"] == severity]
    translated = translated[:page_size if not last_n else size]
    total = response["hits"]["total"]["value"] if isinstance(response["hits"]["total"], dict) else response["hits"]["total"]
    return {
        "total": total,
        "page": 1 if last_n else page,
        "page_size": size,
        "logs": translated,
        "query_time_ms": int((time.perf_counter() - started) * 1000),
    }


@router.get("/export")
async def export_logs(
    request: Request,
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    token: str | None = Query(None),
    host: str | None = None,
    username: str | None = None,
    event_id: int | None = None,
    search: str | None = None,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
) -> StreamingResponse:
    try:
        auth_header = request.headers.get("authorization", "")
        bearer_token = auth_header.removeprefix("Bearer ").strip() if auth_header.lower().startswith("bearer ") else ""
        user = await validate_token(bearer_token or token or "", mongo)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        params = {
            "host": host,
            "username": username,
            "event_id": event_id,
            "event_type": None,
            "search": search,
            "time_from": time_from.isoformat() if time_from else None,
            "time_to": time_to.isoformat() if time_to else None,
        }
        settings = await get_cached_settings(mongo)
        response = await es.search(
            index=get_settings().es_index_pattern,
            query={"bool": {"filter": build_filters(params), "must_not": build_detection_must_not(settings)}},
            sort=[{"@timestamp": {"order": "desc"}}],
            size=5000,
            source_includes=SOURCE_FIELDS,
        )
        output = io.StringIO()
        fieldnames = ["timestamp", "host", "username", "event_id", "event_type", "severity", "description", "ip", "process_name", "file", "full_path"]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for hit in response["hits"]["hits"]:
            log = translate_event(hit)
            if log is None or should_hide_event(log, settings):
                continue
            writer.writerow({
                "timestamp": log.get("timestamp", ""),
                "host": log.get("host", ""),
                "username": log.get("username", ""),
                "event_id": log.get("event_id", ""),
                "event_type": log.get("event_type", ""),
                "severity": log.get("severity", ""),
                "description": log.get("description", ""),
                "ip": log.get("ip", ""),
                "process_name": log.get("process_name") or log.get("process", ""),
                "file": log.get("file", ""),
                "full_path": log.get("full_path") or log.get("path", ""),
            })
        filename = f"uba-logs-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.csv"
        return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("[Export] Error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
