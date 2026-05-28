from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.event_translator import translate_event
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/files", tags=["files"])


SENSITIVE_PATTERNS = [
    "password",
    "credential",
    "secret",
    "\\.ssh\\",
    "id_rsa",
    "\\.aws\\",
    "wallet",
    "\\windows\\system32\\config\\",
    "ntuser.dat",
]


@router.get("/recent")
async def recent_files(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    size: int = 300,
    page: int = 1,
    page_size: int = 300,
    host: str | None = None,
    time_range: str = "24h",
) -> list[dict]:
    gte = {"15m": "now-15m", "1h": "now-1h", "6h": "now-6h", "24h": "now-24h", "7d": "now-7d", "30d": "now-30d"}.get(time_range, "now-24h")
    settings = await get_cached_settings(mongo)
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": gte}}},
        {"terms": {"winlog.event_id": [11, 23, 4660, 4663]}},
    ]
    if host:
        filters.append({
            "bool": {
                "should": [
                    {"term": {"host.hostname.keyword": host}},
                    {"term": {"winlog.computer_name.keyword": host}},
                    {"match_phrase": {"host.hostname": host}},
                    {"match_phrase": {"winlog.computer_name": host}},
                ],
                "minimum_should_match": 1,
            }
        })
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        from_=max(page - 1, 0) * page_size,
        size=min(page_size or size, 500),
        sort=[{"@timestamp": {"order": "desc"}}],
    )
    return [event for hit in response["hits"]["hits"] if (event := translate_event(hit)) is not None and not should_hide_event(event, settings)]


@router.get("/stats")
async def file_stats(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    time_range: str = "24h",
    host: str | None = None,
) -> dict:
    gte = {"1h": "now-1h", "6h": "now-6h", "24h": "now-24h", "7d": "now-7d", "30d": "now-30d"}.get(time_range, "now-24h")
    settings = await get_cached_settings(mongo)
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": gte}}},
        {"terms": {"winlog.event_id": [11, 23, 4660, 4663]}},
    ]
    if host:
        filters.append({
            "bool": {
                "should": [
                    {"term": {"host.hostname.keyword": host}},
                    {"term": {"winlog.computer_name.keyword": host}},
                    {"match_phrase": {"host.hostname": host}},
                    {"match_phrase": {"winlog.computer_name": host}},
                ],
                "minimum_should_match": 1,
            }
        })
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=1000,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_includes=["@timestamp", "host", "winlog", "event", "message", "file", "process"],
    )
    events = [event for hit in response["hits"]["hits"] if (event := translate_event(hit)) is not None and not should_hide_event(event, settings)]
    created = sum(1 for event in events if event.get("activity_type") == "file_created" and "." in str(event.get("file", "")))
    folders = sum(1 for event in events if event.get("activity_type") == "file_created" and "." not in str(event.get("file", "")))
    deleted = sum(1 for event in events if event.get("activity_type") == "file_deleted")
    sensitive = sum(1 for event in events if any(pattern in str(event.get("path") or event.get("full_path") or event.get("file") or "").lower() for pattern in SENSITIVE_PATTERNS))
    by_user: dict[str, int] = {}
    for event in events:
        if event.get("activity_type") in {"file_created", "file_deleted", "file_accessed"}:
            by_user[event.get("username") or "unknown"] = by_user.get(event.get("username") or "unknown", 0) + 1
    bulk = sum(1 for count in by_user.values() if count > 20)
    return {
        "files_created": created,
        "files_deleted": deleted,
        "folders_created": folders,
        "files_accessed": sum(1 for event in events if event.get("activity_type") == "file_accessed"),
        "sensitive_access": sensitive,
        "bulk_operations": bulk,
        "total": len(events),
    }
