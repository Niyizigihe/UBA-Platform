from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends

from config import get_settings
from dependencies import get_es, get_mongo
from motor.motor_asyncio import AsyncIOMotorDatabase

router = APIRouter(prefix="/api", tags=["lookups"])


def clean_username(raw: str | None) -> str | None:
    if not raw:
        return None
    value = str(raw).strip()
    if "\\" in value:
        value = value.split("\\")[-1]
    lowered = value.lower()
    skip = {
        "",
        "-",
        "unknown",
        "system",
        "local service",
        "network service",
        "anonymous logon",
        "window manager",
        "font driver host",
        "defaultaccount",
        "guest",
    }
    if lowered in skip or lowered.startswith(("dwm-", "umfd-")) or value.endswith("$") or lowered.startswith("s-1-5-"):
        return None
    return value


@router.get("/users/list")
async def known_users(es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> list[dict]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}]}},
        size=0,
        aggs={
            "target_users": {
                "terms": {"field": "winlog.event_data.TargetUserName.keyword", "size": 1000, "missing": "unknown"},
                "aggs": {
                    "last_seen": {"max": {"field": "@timestamp"}},
                    "event_count": {"value_count": {"field": "@timestamp"}},
                    "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                },
            },
            "subject_users": {
                "terms": {"field": "winlog.event_data.SubjectUserName.keyword", "size": 1000, "missing": "unknown"},
                "aggs": {
                    "last_seen": {"max": {"field": "@timestamp"}},
                    "event_count": {"value_count": {"field": "@timestamp"}},
                    "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                },
            },
            "sysmon_users": {
                "terms": {"field": "winlog.event_data.User.keyword", "size": 1000, "missing": "unknown"},
                "aggs": {
                    "last_seen": {"max": {"field": "@timestamp"}},
                    "event_count": {"value_count": {"field": "@timestamp"}},
                    "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                },
            },
        },
    )
    users: dict[str, dict] = {}
    for agg_name in ("target_users", "subject_users", "sysmon_users"):
        for bucket in response["aggregations"][agg_name]["buckets"]:
            username = clean_username(bucket.get("key"))
            if not username:
                continue
            host_buckets = bucket.get("hosts", {}).get("buckets", [])
            current = users.get(username, {"username": username, "host": "", "event_count_today": 0, "last_seen": None})
            current["event_count_today"] += int(bucket.get("event_count", {}).get("value", bucket.get("doc_count", 0)))
            if host_buckets and not current.get("host"):
                current["host"] = str(host_buckets[0]["key"]).upper()
            seen = bucket.get("last_seen", {}).get("value_as_string")
            if seen and (not current.get("last_seen") or seen > current["last_seen"]):
                current["last_seen"] = seen
            users[username] = current
    return sorted(users.values(), key=lambda item: item["event_count_today"], reverse=True)


@router.get("/hosts/list")
async def known_hosts(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> list[dict]:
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
