from ipaddress import ip_address
from datetime import timedelta
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.es_utils import healthy_index_pattern
from core.event_translator import translate_event
from core.time_utils import utc_now
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/network", tags=["network"])


def external(value: str | None) -> bool:
    try:
        addr = ip_address(value or "")
    except ValueError:
        return False
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast)


def time_range_gte(time_range: str = "24h") -> str:
    return {
        "15m": "now-15m",
        "1h": "now-1h",
        "6h": "now-6h",
        "24h": "now-24h",
        "7d": "now-7d",
        "30d": "now-30d",
    }.get(time_range, "now-24h")


def host_filter(host: str | None) -> dict | None:
    if not host:
        return None
    return {"bool": {"should": [{"term": {"host.hostname.keyword": host}}, {"term": {"host.name.keyword": host}}, {"match_phrase": {"host.hostname": host}}, {"match_phrase": {"host.name": host}}], "minimum_should_match": 1}}


def mongo_time_from(time_range: str = "24h"):
    mapping = {
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "6h": timedelta(hours=6),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }
    return utc_now() - mapping.get(time_range, timedelta(hours=24))


@router.get("/external")
async def external_connections(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    size: int = 200,
    time_range: str = "24h",
    host: str | None = None,
) -> list[dict]:
    settings = await get_cached_settings(mongo)
    filters: list[dict] = [{"range": {"@timestamp": {"gte": time_range_gte(time_range)}}}, {"terms": {"winlog.event_id": [3, 5156]}}]
    if host_query := host_filter(host):
        filters.append(host_query)
    response = await es.search(
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=size,
        sort=[{"@timestamp": {"order": "desc"}}],
    )
    rows = []
    body = response.body if hasattr(response, "body") else response
    for hit in body.get("hits", {}).get("hits", []):
        event = translate_event(hit)
        if event and not should_hide_event(event, settings) and event.get("activity_type") in {"external_connection", "browser_connection", "dev_tool_connection"} and external(event.get("ip")):
            rows.append(event)
    return rows


@router.get("/dns")
async def dns_visits(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    size: int = 200,
    time_range: str = "24h",
    host: str | None = None,
) -> list[dict]:
    settings = await get_cached_settings(mongo)
    mongo_query: dict = {"visited_at": {"$gte": mongo_time_from(time_range)}}
    if host:
        mongo_query["host"] = host.upper()
    history_rows: list[dict] = []
    async for doc in mongo.browser_history.find(mongo_query).sort("@timestamp", -1).limit(size):
        doc.pop("_id", None)
        doc["timestamp"] = doc.get("timestamp") or doc.get("@timestamp")
        history_rows.append(doc)

    filters: list[dict] = [{"range": {"@timestamp": {"gte": time_range_gte(time_range)}}}, {"term": {"winlog.event_id": 22}}]
    if host_query := host_filter(host):
        filters.append(host_query)
    response = await es.search(
        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
        size=size,
        sort=[{"@timestamp": {"order": "desc"}}],
    )
    rows = []
    body = response.body if hasattr(response, "body") else response
    for hit in body.get("hits", {}).get("hits", []):
        event = translate_event(hit)
        if event and not should_hide_event(event, settings) and event.get("activity_type") == "website_visit":
            rows.append(event)
    return (history_rows + rows)[:size]
