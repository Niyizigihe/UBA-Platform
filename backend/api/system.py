from datetime import timedelta
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, HTTPException, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.es_utils import healthy_index_pattern
from core.event_translator import translate_event
from core.time_utils import make_aware, parse_any_datetime, utc_now
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/system", tags=["system"])
STARTED_AT = utc_now()


def host_filter(host: str | None) -> dict | None:
    if not host:
        return None
    return {
        "bool": {
            "should": [
                {"term": {"host.hostname.keyword": host}},
                {"term": {"host.hostname.keyword": host.upper()}},
                {"term": {"host.name.keyword": host}},
                {"term": {"winlog.computer_name.keyword": host}},
                {"match_phrase": {"host.hostname": host}},
                {"match_phrase": {"host.name": host}},
                {"match_phrase": {"winlog.computer_name": host}},
            ],
            "minimum_should_match": 1,
        }
    }


@router.get("/status")
async def status(es: Annotated[AsyncElasticsearch, Depends(get_es)], mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    health = await es.cluster.health()
    info = await es.info()
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    latest = await es.search(index=index, query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}]}}, size=1, sort=[{"@timestamp": "desc"}], source_includes=["@timestamp"])
    count = await es.count(index=index, query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}})
    mongo_stats = await mongo.command("dbStats")
    browser_latest = await mongo.browser_history.find_one({}, sort=[("visited_at", -1)])
    browser_today = await mongo.browser_history.count_documents({"visited_at": {"$gte": utc_now() - timedelta(hours=24)}})
    es_latest = parse_any_datetime(latest["hits"]["hits"][0]["_source"].get("@timestamp")) if latest["hits"]["hits"] else None
    browser_latest_ts = make_aware(browser_latest.get("visited_at")) if browser_latest else None
    latest_received = max([value for value in (es_latest, browser_latest_ts) if value], default=None)
    return {
        "elasticsearch": {"status": health.get("status"), "version": info.get("version", {}).get("number"), "cluster": health.get("cluster_name")},
        "mongodb": {"ok": True, "db_size": mongo_stats.get("dataSize")},
        "backend": {"ok": True, "uptime_seconds": int((utc_now() - STARTED_AT).total_seconds())},
        "ingestion": {
            "events_today": int(count["count"]) + int(browser_today),
            "es_events_today": int(count["count"]),
            "browser_history_today": int(browser_today),
            "last_event_received": latest_received,
            "last_es_event_received": es_latest,
            "last_browser_history_received": browser_latest_ts,
        },
    }


@router.get("/index-info")
async def index_info(es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> dict:
    pattern = get_settings().es_index_pattern
    stats = await es.indices.stats(index=pattern, metric=["docs", "store"])
    rows: list[dict] = []
    for index_name, index_stats in sorted(stats.get("indices", {}).items()):
        docs = index_stats.get("primaries", {}).get("docs", {}).get("count", 0)
        store_bytes = index_stats.get("primaries", {}).get("store", {}).get("size_in_bytes", 0)
        bounds = await es.search(
            index=index_name,
            query={"match_all": {}},
            size=0,
            aggs={
                "oldest": {"min": {"field": "@timestamp"}},
                "newest": {"max": {"field": "@timestamp"}},
            },
        )
        aggs = bounds.get("aggregations", {})
        rows.append({
            "index_name": index_name,
            "size_bytes": store_bytes,
            "event_count": docs,
            "oldest_event": aggs.get("oldest", {}).get("value_as_string"),
            "newest_event": aggs.get("newest", {}).get("value_as_string"),
        })
    return {"indices": rows, "generated_at": utc_now()}


@router.delete("/logs")
async def delete_logs(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    older_than: str = Query(..., description="ISO timestamp/date. Deletes logs older than this value."),
    confirm: bool = Query(False),
) -> dict:
    cutoff = parse_any_datetime(older_than)
    if not cutoff:
        raise HTTPException(400, "older_than must be a valid ISO timestamp or date")
    query = {"bool": {"filter": [{"range": {"@timestamp": {"lt": cutoff.isoformat()}}}]}}
    count = await es.count(index=get_settings().es_index_pattern, query=query)
    if not confirm:
        return {"would_delete": count["count"], "older_than": cutoff, "confirm_required": True}
    result = await es.delete_by_query(
        index=get_settings().es_index_pattern,
        query=query,
        conflicts="proceed",
        refresh=True,
        wait_for_completion=True,
    )
    return {"deleted": result.get("deleted", 0), "older_than": cutoff, "completed_at": utc_now()}


@router.get("/boot-history")
async def boot_history(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    host: str | None = None,
    limit: int = 10,
) -> dict:
    filters: list[dict] = [
        {"range": {"@timestamp": {"gte": "now-30d"}}},
        {"terms": {"winlog.event_id": [6005, 6006, 6008, 1074, 42, 107, 4800, 4801, 4647, 4634]}},
    ]
    if host:
        filters.append(host_filter(host))
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": filters}},
        size=max(limit * 4, 40),
        sort=[{"@timestamp": {"order": "asc"}}],
        source_includes=["@timestamp", "host", "winlog", "event", "message"],
    )
    sessions: list[dict] = []
    last_boot: dict | None = None
    initiator: str | None = None
    reason: str | None = None
    for hit in response["hits"]["hits"]:
        event = translate_event(hit)
        if not event:
            continue
        ts = parse_any_datetime(hit["_source"].get("@timestamp"))
        if event["event_id"] == 1074:
            raw = hit["_source"].get("winlog", {}).get("event_data", {})
            initiator = raw.get("User") or raw.get("SubjectUserName") or event.get("username")
            reason = raw.get("Reason") or raw.get("ReasonCode") or event.get("description")
            sessions.append({"time": ts, "type": "user_power", "event": "User Shutdown/Restart", "host": event["host"], "initiated_by": initiator, "reason": reason, "duration_seconds": None})
        elif event["event_id"] == 6005:
            last_boot = {"time": ts, "host": event["host"]}
            sessions.append({"time": ts, "type": "startup", "event": "System Started", "host": event["host"], "initiated_by": None, "reason": None, "duration_seconds": None})
        elif event["event_id"] in {6006, 6008}:
            duration = int((ts - last_boot["time"]).total_seconds()) if ts and last_boot and last_boot.get("time") else None
            sessions.append({
                "time": ts,
                "type": "shutdown" if event["event_id"] == 6006 else "crash",
                "event": "Clean Shutdown" if event["event_id"] == 6006 else "Unexpected Shutdown",
                "host": event["host"],
                "initiated_by": initiator,
                "reason": reason,
                "duration_seconds": duration,
            })
            last_boot = None
            initiator = None
            reason = None
        elif event["event_id"] in {42, 107, 4800, 4801, 4647, 4634}:
            labels = {
                42: ("sleep", "Sleep/Hibernate"),
                107: ("wake", "Wakeup from Sleep"),
                4800: ("lock", "Workstation Locked"),
                4801: ("unlock", "Workstation Unlocked"),
                4647: ("logoff", "User Logged Off"),
                4634: ("logoff", "Session Logoff"),
            }
            typ, label = labels[event["event_id"]]
            sessions.append({"time": ts, "type": typ, "event": label, "host": event["host"], "initiated_by": event.get("username"), "reason": event.get("description"), "duration_seconds": None})
    return {"items": list(reversed(sessions))[:limit]}


@router.get("/host-stats")
async def host_stats(es: Annotated[AsyncElasticsearch, Depends(get_es)], host: str | None = None) -> dict:
    base: list[dict] = [{"range": {"@timestamp": {"gte": "now-7d"}}}]
    if host:
        base.append(host_filter(host))
    type_filters = {
        "authentication": {"terms": {"winlog.event_id": [4624, 4625, 4634, 4647, 4648, 4672, 4740, 4768, 4769, 4776]}},
        "process": {"terms": {"winlog.event_id": [1, 4688]}},
        "file": {"terms": {"winlog.event_id": [2, 11, 23, 4656, 4660, 4663]}},
        "network": {"terms": {"winlog.event_id": [3, 5156, 22]}},
        "usb": {"terms": {"winlog.event_id": [6416]}},
        "powershell": {"terms": {"winlog.event_id": [4103, 4104]}},
        "system": {"terms": {"winlog.event_id": [6005, 6006, 6008, 1074, 42, 107, 4800, 4801]}},
    }
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": base}},
        size=0,
        aggs={
            "last_hour": {"filter": {"range": {"@timestamp": {"gte": "now-1h"}}}},
            "last_24h": {"filter": {"range": {"@timestamp": {"gte": "now-24h"}}}},
            "per_hour": {
                "filter": {"range": {"@timestamp": {"gte": "now-24h"}}},
                "aggs": {
                    "buckets": {
                        "date_histogram": {
                            "field": "@timestamp",
                            "fixed_interval": "1h",
                            "time_zone": "Africa/Kigali",
                            "min_doc_count": 0,
                        }
                    }
                },
            },
            "by_type": {"filters": {"filters": type_filters}},
            "by_event": {"terms": {"field": "winlog.event_id.keyword", "size": 30}},
            "target_users": {"terms": {"field": "winlog.event_data.TargetUserName.keyword", "size": 10}},
            "subject_users": {"terms": {"field": "winlog.event_data.SubjectUserName.keyword", "size": 10}},
            "top_processes": {"terms": {"field": "winlog.event_data.Image.keyword", "size": 20}},
        },
    )
    buckets = response["aggregations"]["by_event"]["buckets"]
    event_counts = [{"event_id": b["key"], "count_this_week": b["doc_count"]} for b in buckets]
    per_hour = [
        {"time": b["key_as_string"], "hour": b["key_as_string"], "count": b["doc_count"]}
        for b in response["aggregations"]["per_hour"]["buckets"]["buckets"]
    ]
    events_by_type = {name: data["doc_count"] for name, data in response["aggregations"]["by_type"]["buckets"].items()}
    users: dict[str, int] = {}
    skip_users = {"", "-", "system", "local service", "network service", "anonymous logon"}
    for agg_name in ("target_users", "subject_users"):
        for bucket in response["aggregations"].get(agg_name, {}).get("buckets", []):
            username = str(bucket.get("key") or "").split("\\")[-1].strip()
            lower = username.lower()
            if lower in skip_users or lower.startswith(("dwm-", "umfd-", "s-1-5-")) or username.endswith("$"):
                continue
            users[username] = users.get(username, 0) + int(bucket.get("doc_count") or 0)
    top_users = [{"username": username, "count": count} for username, count in sorted(users.items(), key=lambda item: item[1], reverse=True)[:5]]
    top_processes = [
        {"app": str(bucket["key"]).split("\\")[-1], "count": bucket["doc_count"]}
        for bucket in response["aggregations"]["top_processes"]["buckets"][:5]
    ]
    return {
        "host": host,
        "events_today": response["aggregations"]["last_24h"]["doc_count"],
        "events_last_hour": response["aggregations"]["last_hour"]["doc_count"],
        "events_this_week": response["hits"]["total"]["value"] if isinstance(response["hits"]["total"], dict) else response["hits"]["total"],
        "avg_events_per_hour": round(response["aggregations"]["last_24h"]["doc_count"] / 24, 2),
        "events_by_type": events_by_type,
        "events_per_hour": per_hour,
        "per_hour": per_hour,
        "top_users": top_users,
        "top_processes": top_processes,
        "event_counts": event_counts,
        "generated_at": utc_now(),
    }
