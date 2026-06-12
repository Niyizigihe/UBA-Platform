from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Annotated

from elasticsearch import AsyncElasticsearch, BadRequestError
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.cache import TTLCache
from core.es_utils import healthy_index_pattern
from core.host_tracker import _public_host, latest_host_presence, refresh_host_statuses
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/overview", tags=["overview"])
cache = TTLCache()

EVENT_TYPE_FILTERS = {
    "Authentication": {"terms": {"winlog.event_id": [4624, 4625, 4634, 4647, 4648, 4672, 4740, 4768, 4776]}},
    "Process": {"terms": {"winlog.event_id": [4688, 4689, 1, 5, 8, 10, 25]}},
    "File": {"terms": {"winlog.event_id": [4663, 4660, 4670, 11, 15, 23, 2]}},
    "Network": {"terms": {"winlog.event_id": [3, 5140, 5145, 22]}},
    "Registry": {"terms": {"winlog.event_id": [4657, 12, 13]}},
    "USB": {"term": {"winlog.event_id": 6416}},
    "PowerShell": {"terms": {"winlog.event_id": [400, 4103, 4104]}},
    "System": {"terms": {"winlog.event_id": [6005, 6006, 6008, 1074, 7034, 7036, 7045]}},
    "Threat": {"terms": {"winlog.event_id": [1116, 1117]}},
}

SEVERITY_FILTERS = {
    "critical": {"terms": {"winlog.event_id": [1116, 1117, 25, 4726, 4740, 7045, 8]}},
    "high": {"terms": {"winlog.event_id": [4625, 4672, 4698, 4728, 6008]}},
    "medium": {"terms": {"winlog.event_id": [6416, 4660, 4720, 4722, 4723, 4724, 4725, 5140]}},
    "low": {"terms": {"winlog.event_id": [4624, 4634, 4663, 5145, 11, 22]}},
    "info": {"bool": {"must_not": [{"terms": {"winlog.event_id": [1116, 1117, 25, 4726, 4740, 7045, 8, 4625, 4672, 4698, 4728, 6008, 6416, 4660, 4720, 4722, 4723, 4724, 4725, 5140, 4624, 4634, 4663, 5145, 11, 22]}}]}},
}


def time_range_filter(time_range: str = "24h") -> dict:
    amount = int(time_range[:-1]) if time_range[:-1].isdigit() else 24
    unit = time_range[-1]
    delta = timedelta(hours=amount) if unit == "h" else timedelta(days=amount)
    return {"range": {"@timestamp": {"gte": (datetime.now(timezone.utc) - delta).isoformat()}}}


async def count(es: AsyncElasticsearch, filters: list[dict]) -> int:
    try:
        index = await healthy_index_pattern(es, get_settings().es_index_pattern)
        response = await es.count(index=index, query={"bool": {"filter": filters}})
        return int(response["count"])
    except Exception:
        return 0


@router.get("/stats")
async def stats(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    time_range: str = "24h",
) -> dict:
    key = f"stats:{time_range}"
    cached = cache.get(key, 10)
    if cached:
        return cached
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    total_today, total_period, host_docs, open_alerts, critical_alerts, latest, settings_doc = await asyncio.gather(
        count(es, [{"range": {"@timestamp": {"gte": today.isoformat()}}}]),
        count(es, [time_range_filter(time_range)]),
        mongo.hosts.find({}).to_list(length=2000),
        mongo.alerts.count_documents({"status": "open"}),
        mongo.alerts.count_documents({"status": "open", "severity": "critical"}),
        es.search(index=index, query={"bool": {"filter": [time_range_filter("24h")]}}, size=1, sort=[{"@timestamp": "desc"}], source_includes=["@timestamp"]),
        mongo.settings.find_one({"_id": "app"}),
    )
    public_hosts = [_public_host(host) for host in host_docs]
    active_hosts = sum(1 for host in public_hosts if host["status"] == "online")
    total_hosts = len(public_hosts)
    last_log = None
    latest_hits = latest.body.get("hits", {}).get("hits", []) if hasattr(latest, "body") else latest.get("hits", {}).get("hits", [])
    if latest_hits:
        last_log = latest_hits[0].get("_source", {}).get("@timestamp")
    ml_enabled = bool((settings_doc or {}).get("ml_enabled", False))
    ml_anomaly_count = await mongo.user_profiles.count_documents({"ml_anomaly": True}) if ml_enabled else 0
    response = {
        "total_logs_today": total_today,
        "total_logs_period": total_period,
        "active_hosts": active_hosts,
        "total_hosts": total_hosts,
        "open_alerts": open_alerts,
        "critical_alerts": critical_alerts,
        "logs_per_minute": round(total_period / max(1, 24 * 60), 2),
        "last_log_received": last_log,
        "last_updated": now.isoformat(),
        "ml_enabled": ml_enabled,
        "ml_anomaly_count": ml_anomaly_count,
    }
    return cache.set(key, response)


@router.get("/charts")
async def charts(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    chart_type: str = Query(...),
    time_range: str = "24h",
    host: str | None = None,
) -> dict:
    key = f"chart:{chart_type}:{time_range}:{host or '*'}"
    cached = cache.get(key, 30)
    if cached:
        return cached
    filters = [time_range_filter(time_range)]
    if host:
        filters.append({"bool": {"should": [{"term": {"host.hostname.keyword": host}}, {"term": {"host.name.keyword": host}}, {"match_phrase": {"host.hostname": host}}, {"match_phrase": {"host.name": host}}], "minimum_should_match": 1}})
    base = {"bool": {"filter": filters}}

    if chart_type == "events_over_time":
        aggs = {"timeline": {"date_histogram": {"field": "@timestamp", "fixed_interval": "1h"}, "aggs": {"severity": {"filters": {"filters": SEVERITY_FILTERS}}}}}
    elif chart_type == "events_by_type":
        aggs = {"items": {"filters": {"filters": EVENT_TYPE_FILTERS}}}
    elif chart_type == "events_by_host":
        aggs = {"items": {"terms": {"field": "host.hostname.keyword", "size": 20, "missing": "unknown-host"}}}
    elif chart_type == "top_users":
        aggs = {"items": {"terms": {"field": "winlog.event_data.SubjectUserName.keyword", "size": 10, "missing": "unknown"}}}
    elif chart_type == "top_processes":
        filters.append({"terms": {"winlog.event_id": [1, 4688]}})
        aggs = {"items": {"terms": {"field": "winlog.event_data.Image.keyword", "size": 10, "missing": "unknown"}}}
    elif chart_type == "severity_distribution":
        aggs = {"items": {"filters": {"filters": SEVERITY_FILTERS}}}
    elif chart_type == "login_activity":
        aggs = {
            "hours": {
                "date_histogram": {"field": "@timestamp", "calendar_interval": "1h"},
                "aggs": {"logins": {"filter": {"term": {"winlog.event_id": 4624}}}},
            }
        }
    elif chart_type == "threat_timeline":
        cursor = mongo.alerts.aggregate([{"$match": {"triggered_at": {"$gte": datetime.now(timezone.utc) - timedelta(days=7)}}}, {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$triggered_at"}}, "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}])
        rows = [row async for row in cursor]
        return cache.set(key, {"labels": [r["_id"] for r in rows], "datasets": [{"name": "alerts", "data": [r["count"] for r in rows]}], "metadata": {}})
    else:
        aggs = {"items": {"terms": {"field": "winlog.event_id.keyword", "size": 10}}}

    try:
        index = await healthy_index_pattern(es, get_settings().es_index_pattern)
        response = await es.search(index=index, query=base, size=0, aggs=aggs)
    except BadRequestError as exc:
        return {"labels": [], "datasets": [{"name": chart_type, "data": []}], "metadata": {"error": str(exc)}}
    except Exception as exc:
        return {"labels": [], "datasets": [{"name": chart_type, "data": []}], "metadata": {"error": str(exc)}}
    if "timeline" in response["aggregations"]:
        buckets = response["aggregations"]["timeline"]["buckets"]
        data = [{"label": b["key_as_string"], "count": b["doc_count"], "severity": b.get("severity", {}).get("buckets", {})} for b in buckets]
    elif "hours" in response["aggregations"]:
        buckets = response["aggregations"]["hours"]["buckets"]
        data = [{"label": b["key_as_string"], "count": b["logins"]["doc_count"]} for b in buckets]
    else:
        raw_buckets = response["aggregations"]["items"]["buckets"]
        if isinstance(raw_buckets, dict):
            data = [{"label": key, "count": value["doc_count"]} for key, value in raw_buckets.items()]
        else:
            data = [{"label": str(b["key"]), "count": b["doc_count"]} for b in raw_buckets]
    return cache.set(key, {"labels": [d["label"] for d in data], "datasets": [{"name": chart_type, "data": [d["count"] for d in data]}], "metadata": {"chart_type": chart_type}})


@router.get("/hosts")
async def overview_hosts(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> list[dict]:
    from core.host_tracker import get_all_hosts

    return await get_all_hosts(mongo)


@router.get("/badge-counts")
async def badge_counts(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
) -> dict:
    cached = cache.get("badge-counts", 30)
    if cached:
        return cached
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    one_hour = (now - timedelta(hours=1)).isoformat()
    es_response, open_threats, host_docs = await asyncio.gather(
        # The search index is resolved first to avoid red shards causing missing aggregations.
        asyncio.create_task(healthy_index_pattern(es, get_settings().es_index_pattern)),
        mongo.alerts.count_documents({"status": "open"}),
        mongo.hosts.find({}).to_list(length=2000),
    )
    index, open_threats, host_docs = es_response, open_threats, host_docs
    try:
        es_response = await es.search(
            index=index,
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": today}}}]}},
            size=0,
            aggs={
                "badges": {
                    "filters": {
                        "filters": {
                            "failed_logins_1h": {"bool": {"filter": [{"range": {"@timestamp": {"gte": one_hour}}}, {"term": {"winlog.event_id": 4625}}]}},
                            "file_deletions_today": {"terms": {"winlog.event_id": [23, 4660]}},
                            "external_connections_today": {"terms": {"winlog.event_id": [3, 5156]}},
                            "usb_connections_today": {"term": {"winlog.event_id": 6416}},
                        }
                    }
                }
            },
        )
        es_body = es_response.body if hasattr(es_response, "body") else es_response
    except Exception:
        es_body = {}
    offline_hosts = 0
    for host in host_docs:
        public = _public_host(host)
        if public["status"] == "offline":
            offline_hosts += 1
    buckets = es_body.get("aggregations", {}).get("badges", {}).get("buckets", {})
    result = {
        "open_threats": open_threats,
        "failed_logins_1h": buckets.get("failed_logins_1h", {}).get("doc_count", 0),
        "file_deletions_today": buckets.get("file_deletions_today", {}).get("doc_count", 0),
        "external_connections_today": buckets.get("external_connections_today", {}).get("doc_count", 0),
        "usb_connections_today": buckets.get("usb_connections_today", {}).get("doc_count", 0),
        "offline_hosts": offline_hosts,
    }
    return cache.set("badge-counts", result)


@router.get("/sparklines")
async def sparklines(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
) -> dict:
    cached = cache.get("sparklines", 30)
    if cached:
        return cached
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d/d"}}}]}},
        size=0,
        aggs={
            "days": {
                "date_histogram": {"field": "@timestamp", "calendar_interval": "1d"},
                "aggs": {
                    "failed_logins": {"filter": {"term": {"winlog.event_id": 4625}}},
                    "usb_connections": {"filter": {"term": {"winlog.event_id": 6416}}},
                },
            }
        },
    )
    buckets = response.body.get("aggregations", {}).get("days", {}).get("buckets", [])
    labels = [bucket["key_as_string"][:10] for bucket in buckets]
    threat_rows = await mongo.alerts.aggregate([
        {"$match": {"triggered_at": {"$gte": datetime.now(timezone.utc) - timedelta(days=7)}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$triggered_at"}}, "count": {"$sum": 1}}},
    ]).to_list(length=20)
    threat_map = {row["_id"]: row["count"] for row in threat_rows}
    result = {
        "labels": labels,
        "events": [bucket["doc_count"] for bucket in buckets],
        "failed_logins": [bucket["failed_logins"]["doc_count"] for bucket in buckets],
        "threats": [threat_map.get(label, 0) for label in labels],
        "usb_connections": [bucket["usb_connections"]["doc_count"] for bucket in buckets],
    }
    return cache.set("sparklines", result)
