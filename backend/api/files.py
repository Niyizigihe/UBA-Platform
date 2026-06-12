from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.es_utils import healthy_index_pattern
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
    fetch_size = min(max((page_size or size) * 10, 250), 10000)
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": gte}}},
        {"terms": {"winlog.event_id": [2, 11, 23, 4660, 4663, 4656]}},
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
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        from_=0,
        size=fetch_size,
        sort=[{"@timestamp": {"order": "desc"}}],
    )
    body = response.body if hasattr(response, "body") else response
    rows = []
    for hit in body.get("hits", {}).get("hits", []):
        event = translate_event(hit)
        if not event or should_hide_event(event, settings):
            continue
        if ":Zone.Identifier" in str(event.get("path") or ""):
            continue
            
        act = event.get("activity_type", "")
        if act == "file_deleted":
            event["file_action"] = "Deleted"
        elif act in ("file_created", "file_installed"):
            event["file_action"] = "Installed" if act == "file_installed" else "Created"
        elif act == "folder_created":
            event["file_action"] = "Folder Created"
        elif act == "file_modified":
            event["file_action"] = "Modified"
        else:
            event["file_action"] = "Accessed"
            
        rows.append(event)
        
    start = max(page - 1, 0) * page_size
    end = start + page_size
    return rows[start:end]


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
        {"terms": {"winlog.event_id": [2, 11, 23, 4660, 4663, 4656]}},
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
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=10000,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_includes=["@timestamp", "host", "winlog", "event", "message", "file", "process"],
    )
    body = response.body if hasattr(response, "body") else response
    events = [
        event for hit in body.get("hits", {}).get("hits", [])
        if (event := translate_event(hit)) is not None
        and not should_hide_event(event, settings)
        and ":Zone.Identifier" not in str(event.get("path") or "")
    ]
    created = sum(1 for event in events if event.get("activity_type") in {"file_created", "file_installed"} and "." in str(event.get("file", "")))
    folders = sum(1 for event in events if event.get("activity_type") == "folder_created" or (event.get("activity_type") == "file_created" and "." not in str(event.get("file", ""))))
    deleted = sum(1 for event in events if event.get("activity_type") == "file_deleted")
    accessed = sum(1 for event in events if event.get("activity_type") in {"file_accessed", "file_executed"})
    sensitive = sum(1 for event in events if any(pattern in str(event.get("path") or event.get("file") or "").lower() for pattern in SENSITIVE_PATTERNS))
    by_user: dict[str, int] = {}
    for event in events:
        if event.get("activity_type") in {"file_created", "file_installed", "folder_created", "file_deleted", "file_accessed", "file_modified"}:
            by_user[event.get("username") or "unknown"] = by_user.get(event.get("username") or "unknown", 0) + 1
    bulk = sum(1 for count in by_user.values() if count > 20)
    return {
        "files_created": created,
        "files_deleted": deleted,
        "folders_created": folders,
        "files_accessed": accessed,
        "sensitive_access": sensitive,
        "bulk_operations": bulk,
        "total": len(events),
    }
