from datetime import datetime, timedelta, timezone
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends

from config import get_settings
from core.es_utils import healthy_index_pattern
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
async def known_users(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
) -> list[dict]:
    cached_profiles = []
    async for doc in mongo.user_profiles.find(
        {},
        {
            "username": 1,
            "host": 1,
            "events_today": 1,
            "event_count_today": 1,
            "last_active": 1,
            "last_seen": 1,
        },
    ):
        username = clean_username(doc.get("username"))
        if not username:
            continue
        cached_profiles.append({
            "username": username,
            "host": str(doc.get("host") or "").upper(),
            "event_count_today": int(doc.get("events_today") or doc.get("event_count_today") or 0),
            "last_seen": doc.get("last_active") or doc.get("last_seen"),
        })
    if cached_profiles:
        return sorted(cached_profiles, key=lambda item: item["event_count_today"], reverse=True)

    browser_users = []
    telemetry_rows = await mongo.browser_history.aggregate([
        {"$match": {"visited_at": {"$gte": datetime.now(timezone.utc) - timedelta(days=7)}}},
        {
            "$group": {
                "_id": {"username": "$username", "host": "$host"},
                "event_count_today": {"$sum": 1},
                "last_seen": {"$max": "$visited_at"},
            }
        },
    ]).to_list(length=300)
    for row in telemetry_rows:
        username = clean_username(row.get("_id", {}).get("username"))
        if not username:
            continue
        browser_users.append({
            "username": username,
            "host": str(row.get("_id", {}).get("host") or "").upper(),
            "event_count_today": int(row.get("event_count_today") or 0),
            "last_seen": row.get("last_seen"),
        })
    if browser_users:
        return sorted(browser_users, key=lambda item: item["event_count_today"], reverse=True)

    try:
        response = await es.search(
            index=await healthy_index_pattern(es, get_settings().es_index_pattern),
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}]}},
            size=0,
            aggs={
                "target_users": {
                    "terms": {"field": "winlog.event_data.TargetUserName.keyword", "size": 200, "missing": "unknown"},
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "event_count": {"value_count": {"field": "@timestamp"}},
                        "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                    },
                },
                "subject_users": {
                    "terms": {"field": "winlog.event_data.SubjectUserName.keyword", "size": 200, "missing": "unknown"},
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "event_count": {"value_count": {"field": "@timestamp"}},
                        "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                    },
                },
                "sysmon_users": {
                    "terms": {"field": "winlog.event_data.User.keyword", "size": 200, "missing": "unknown"},
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "event_count": {"value_count": {"field": "@timestamp"}},
                        "hosts": {"terms": {"field": "host.hostname.keyword", "size": 5}},
                    },
                },
            },
        )
        body = response.body if hasattr(response, "body") else response
    except Exception:
        body = {}
    users: dict[str, dict] = {}
    for agg_name in ("target_users", "subject_users", "sysmon_users"):
        for bucket in body.get("aggregations", {}).get(agg_name, {}).get("buckets", []):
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
    telemetry_rows = await mongo.browser_history.aggregate([
        {"$match": {"visited_at": {"$gte": datetime.now(timezone.utc) - timedelta(days=30)}}},
        {
            "$group": {
                "_id": {"username": "$username", "host": "$host"},
                "event_count_today": {"$sum": 1},
                "last_seen": {"$max": "$visited_at"},
            }
        },
    ]).to_list(length=1000)
    for row in telemetry_rows:
        username = clean_username(row.get("_id", {}).get("username"))
        if not username:
            continue
        current = users.get(username, {"username": username, "host": "", "event_count_today": 0, "last_seen": None})
        current["event_count_today"] += int(row.get("event_count_today") or 0)
        if not current.get("host"):
            current["host"] = str(row.get("_id", {}).get("host") or "").upper()
        last_seen = row.get("last_seen")
        if last_seen:
            iso = last_seen.isoformat()
            if not current.get("last_seen") or iso > current["last_seen"]:
                current["last_seen"] = iso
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
