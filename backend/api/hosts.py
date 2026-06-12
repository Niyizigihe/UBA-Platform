from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.event_translator import translate_event
from core.host_tracker import get_all_hosts, get_host_status, latest_host_presence, refresh_host_statuses
from core.time_utils import utc_now
from dependencies import get_es, get_mongo
from elasticsearch import AsyncElasticsearch

router = APIRouter(prefix="/api/hosts", tags=["hosts"])


@router.get("")
async def hosts(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
) -> list[dict]:
    await refresh_host_statuses(mongo, es)
    rows = await get_all_hosts(mongo)
    presence = await latest_host_presence(es)
    cutoff = utc_now() - timedelta(seconds=get_settings().host_offline_after_seconds)
    if not rows and presence:
        rows = [
            {
                "hostname": hostname,
                "status": "online" if info["last_seen"] >= cutoff else "offline",
                "last_seen": info["last_seen"],
                "offline_since": None if info["last_seen"] >= cutoff else info["last_seen"],
                "event_count_today": info["events_today"],
                "total_events_today": info["events_today"],
            }
            for hostname, info in presence.items()
        ]
    for row in rows:
        fresh = presence.get(str(row.get("hostname") or "").upper())
        if not fresh:
            continue
        row["last_seen"] = fresh["last_seen"]
        row["event_count_today"] = fresh["events_today"]
        row["total_events_today"] = fresh["events_today"]
        row["status"] = "online" if fresh["last_seen"] >= cutoff else "offline"
        row["offline_since"] = None if row["status"] == "online" else fresh["last_seen"]
    return rows


@router.get("/list")
async def hosts_list(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
) -> list[dict]:
    from core.host_tracker import _public_host

    await refresh_host_statuses(mongo, es)
    presence = await latest_host_presence(es)
    cutoff = utc_now() - timedelta(seconds=get_settings().host_offline_after_seconds)

    ml_rows = await mongo.user_profiles.aggregate([
        {"$match": {"host": {"$ne": None}, "ml_score": {"$ne": None}}},
        {"$group": {"_id": "$host", "max_ml_score": {"$max": "$ml_score"}, "max_ml_score_raw": {"$max": "$ml_score_raw"}}},
    ]).to_list(length=1000)
    ml_map = {str(row.get("_id") or "").upper(): row for row in ml_rows}
    rows = []
    async for doc in mongo.hosts.find({}).sort("hostname", 1):
        public = _public_host(doc)
        fresh = presence.get(str(public.get("hostname") or "").upper())
        if fresh:
            public["last_seen"] = fresh["last_seen"]
            public["event_count_today"] = fresh["events_today"]
            public["total_events_today"] = fresh["events_today"]
            public["status"] = "online" if fresh["last_seen"] >= cutoff else "offline"
        ml = ml_map.get(str(public.get("hostname") or "").upper(), {})
        raw = float(ml.get("max_ml_score_raw") or 0)
        if raw >= 0.75:
            ml_status = "CRITICAL"
        elif raw >= 0.50:
            ml_status = "HIGH RISK"
        elif raw >= 0.30:
            ml_status = "MEDIUM"
        else:
            ml_status = "NORMAL" if ml else None
        rows.append({
            "hostname": public.get("hostname"),
            "status": public.get("status", "offline"),
            "last_seen": public.get("last_seen"),
            "event_count_today": public.get("event_count_today", 0),
            "max_ml_score": ml.get("max_ml_score"),
            "ml_status": ml_status,
        })
    if not rows and presence:
        for hostname, fresh in sorted(presence.items()):
            rows.append({
                "hostname": hostname,
                "status": "online" if fresh["last_seen"] >= cutoff else "offline",
                "last_seen": fresh["last_seen"],
                "event_count_today": fresh["events_today"],
                "max_ml_score": None,
                "ml_status": None,
            })
    return rows


@router.get("/{hostname}")
async def host(hostname: str, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> dict:
    item = await get_host_status(mongo, hostname)
    if not item:
        raise HTTPException(status_code=404, detail="Host not found")
    recent_alerts = [doc async for doc in mongo.alerts.find({"affected_host": hostname}).sort("triggered_at", -1).limit(10)]
    host_filter = {"bool": {"should": [{"term": {"host.hostname.keyword": hostname}}, {"term": {"host.name.keyword": hostname}}, {"match_phrase": {"host.hostname": hostname}}, {"match_phrase": {"host.name": hostname}}], "minimum_should_match": 1}}
    recent = await es.search(index="winlogbeat-*", query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, host_filter]}}, size=50, sort=[{"@timestamp": "desc"}])
    users = await es.search(index="winlogbeat-*", query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, host_filter]}}, size=0, aggs={"users": {"terms": {"field": "winlog.event_data.SubjectUserName.keyword", "size": 10}}, "processes": {"terms": {"field": "winlog.event_data.Image.keyword", "size": 10}}})
    item["recent_alerts"] = [{**{k: v for k, v in alert.items() if k != "_id"}, "id": str(alert["_id"])} for alert in recent_alerts]
    item["recent_activity"] = [event for hit in recent["hits"]["hits"] if (event := translate_event(hit)) is not None]
    item["active_users"] = [{"username": b["key"], "count": b["doc_count"]} for b in users["aggregations"]["users"]["buckets"]]
    item["top_processes"] = [{"process": b["key"].split("\\")[-1], "count": b["doc_count"]} for b in users["aggregations"]["processes"]["buckets"]]
    item["event_breakdown"] = item.get("top_event_types_today", [])
    return item
