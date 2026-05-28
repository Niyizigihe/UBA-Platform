from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.event_translator import translate_event
from core.host_tracker import get_all_hosts, get_host_status
from dependencies import get_es, get_mongo
from elasticsearch import AsyncElasticsearch

router = APIRouter(prefix="/api/hosts", tags=["hosts"])


@router.get("")
async def hosts(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> list[dict]:
    return await get_all_hosts(mongo)


@router.get("/list")
async def hosts_list(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> list[dict]:
    from core.host_tracker import _public_host

    rows = []
    async for doc in mongo.hosts.find({}).sort("hostname", 1):
        public = _public_host(doc)
        rows.append({
            "hostname": public.get("hostname"),
            "status": public.get("status", "offline"),
            "last_seen": public.get("last_seen"),
            "event_count_today": public.get("event_count_today", 0),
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
