from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.auth import require_roles
from core.behavior_profiler import behavior_debug_status
from core.host_tracker import _public_host
from core.time_utils import make_aware, utc_now
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/debug", tags=["debug"])


@router.get("/behavior-status")
async def behavior_status(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin"))],
) -> dict:
    return await behavior_debug_status(es, mongo)


@router.get("/host-status")
async def host_status(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin"))],
) -> dict:
    cutoff = utc_now() - timedelta(seconds=get_settings().host_offline_after_seconds)
    mongo_hosts = []
    async for host in mongo.hosts.find({}).sort("hostname", 1):
        last_seen = make_aware(host.get("last_seen"))
        mongo_hosts.append({
            "hostname": host.get("hostname"),
            "stored_status": host.get("status"),
            "calculated_status": "online" if last_seen and last_seen >= cutoff else "offline",
            "last_seen": last_seen,
            "cutoff": cutoff,
            "public": _public_host(host),
        })
    es_response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}},
        size=0,
        aggs={
            "hosts": {
                "terms": {"field": "host.hostname.keyword", "size": 1000, "missing": "unknown-host"},
                "aggs": {"last_seen": {"max": {"field": "@timestamp"}}},
            }
        },
    )
    es_hosts = [
        {
            "hostname": bucket["key"],
            "event_count": bucket["doc_count"],
            "last_seen": bucket["last_seen"].get("value_as_string"),
        }
        for bucket in es_response["aggregations"]["hosts"]["buckets"]
    ]
    return {"cutoff": cutoff, "mongo_hosts": mongo_hosts, "es_hosts": es_hosts}


@router.get("/event-count")
async def event_count(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    _: Annotated[dict, Depends(require_roles("admin"))],
) -> dict:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}]}},
        size=0,
        aggs={
            "events": {
                "filters": {
                    "filters": {
                        "4624_count": {"term": {"winlog.event_id": 4624}},
                        "4625_count": {"term": {"winlog.event_id": 4625}},
                        "sysmon_1_count": {"term": {"winlog.event_id": 1}},
                        "sysmon_22_count": {"term": {"winlog.event_id": 22}},
                        "sysmon_23_count": {"term": {"winlog.event_id": 23}},
                        "6416_count": {"term": {"winlog.event_id": 6416}},
                        "usb_driver_count": {"term": {"winlog.channel": "Microsoft-Windows-DriverFrameworks-UserMode/Operational"}},
                    }
                }
            }
        },
        track_total_hits=True,
    )
    buckets = response["aggregations"]["events"]["buckets"]
    total = response["hits"]["total"]["value"] if isinstance(response["hits"]["total"], dict) else response["hits"]["total"]
    return {**{key: value["doc_count"] for key, value in buckets.items()}, "total_events": total}
