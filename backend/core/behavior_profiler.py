from __future__ import annotations

import asyncio
import logging
from collections import Counter
from datetime import timedelta
from pathlib import PureWindowsPath
from typing import Any

from elasticsearch import AsyncElasticsearch
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import SYSTEM_ACCOUNTS, WINDOWS_SYSTEM_PROCESSES
from core.event_translator import friendly_app
from core.time_utils import KIGALI_TZ, parse_any_datetime, utc_now

logger = logging.getLogger("uba.behavior_profiler")

SUSPICIOUS_KEYWORDS = [
    "mimikatz", "powershell -enc", "whoami /all", "vssadmin", "psexec",
    "net user /add", "net localgroup", "reg.exe export hklm\\sam",
]

BEHAVIOR_STATUS: dict[str, Any] = {
    "last_run": None,
    "profiles_count": 0,
    "es_users_found": [],
    "errors": [],
}


def risk_level(score: int) -> str:
    if score <= 25:
        return "low"
    if score <= 50:
        return "medium"
    if score <= 75:
        return "high"
    return "critical"


def clean_username(value: str | None) -> str | None:
    if not value:
        return None
    user = str(value).split("\\")[-1].strip()
    lower = user.lower()
    if not user or lower in {"unknown", "-", *SYSTEM_ACCOUNTS}:
        return None
    if lower.startswith("s-1-5-") or lower.startswith("dwm-") or lower.startswith("umfd-") or user.endswith("$"):
        return None
    return user


def user_filter(username: str) -> dict:
    return {
        "bool": {
            "should": [
                {"term": {"winlog.event_data.SubjectUserName": username}},
                {"term": {"winlog.event_data.TargetUserName": username}},
                {"term": {"winlog.event_data.User": username}},
                {"term": {"winlog.user.name": username}},
            ],
            "minimum_should_match": 1,
        }
    }


def event_count_value(response: dict) -> int:
    return int(response.get("count", 0))


async def _unique_users(es: AsyncElasticsearch) -> list[dict[str, Any]]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}},
        size=0,
        aggs={
            "target_users": {"terms": {"field": "winlog.event_data.TargetUserName", "size": 200}},
            "subject_users": {"terms": {"field": "winlog.event_data.SubjectUserName", "size": 200}},
            "sysmon_users": {"terms": {"field": "winlog.event_data.User", "size": 200}},
        },
    )
    usernames: set[str] = set()
    for agg_name in ("target_users", "subject_users", "sysmon_users"):
        for bucket in response.get("aggregations", {}).get(agg_name, {}).get("buckets", []):
            if user := clean_username(bucket.get("key")):
                usernames.add(user)

    users: list[dict[str, Any]] = []
    for username in sorted(usernames):
        latest, count = await asyncio.gather(
            es.search(
                index=get_settings().es_index_pattern,
                query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, user_filter(username)]}},
                size=1,
                sort=[{"@timestamp": {"order": "desc"}}],
                source_includes=["@timestamp", "host"],
            ),
            es.count(
                index=get_settings().es_index_pattern,
                query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, user_filter(username)]}},
            ),
        )
        hit = latest["hits"]["hits"][0]["_source"] if latest["hits"]["hits"] else {}
        host = (hit.get("host", {}) or {}).get("name") or (hit.get("host", {}) or {}).get("hostname")
        users.append({
            "username": username,
            "host": host.upper() if host else None,
            "last_seen": hit.get("@timestamp"),
            "events_today": event_count_value(count),
        })
    return users


async def login_hour_profile(es: AsyncElasticsearch, username: str) -> tuple[dict[str, int], int, int, list[dict]]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [
            {"range": {"@timestamp": {"gte": "now-30d"}}},
            {"term": {"winlog.event_id": 4624}},
            {"terms": {"winlog.event_data.LogonType": ["2", "7", "10"]}},
            user_filter(username),
        ]}},
        size=500,
        sort=[{"@timestamp": {"order": "desc"}}],
        source_includes=["@timestamp", "host", "winlog.event_data.LogonType"],
    )
    hours = Counter()
    login_events: list[dict] = []
    for hit in response["hits"]["hits"]:
        ts = parse_any_datetime(hit["_source"].get("@timestamp"))
        if not ts:
            continue
        local = ts.astimezone(KIGALI_TZ)
        hours[local.hour] += 1
        login_events.append({"timestamp": ts, "hour": local.hour})
    histogram = {str(hour): hours.get(hour, 0) for hour in range(24)}
    nonzero = [hour for hour, count in hours.items() if count]
    if not nonzero:
        return histogram, 8, 18, login_events
    return histogram, min(nonzero), max(nonzero) + 1, login_events


async def top_apps(es: AsyncElasticsearch, username: str) -> list[dict]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, {"term": {"winlog.event_id": 1}}, user_filter(username)]}},
        size=0,
        aggs={"apps": {"terms": {"field": "winlog.event_data.Image", "size": 50}}},
    )
    counts: Counter[str] = Counter()
    for bucket in response["aggregations"]["apps"]["buckets"]:
        name = PureWindowsPath(str(bucket["key"])).name.lower()
        if name and name not in WINDOWS_SYSTEM_PROCESSES:
            counts[friendly_app(name)] += bucket["doc_count"]
    return [{"app_name": app, "count": count} for app, count in counts.most_common(20)]


async def top_domains(es: AsyncElasticsearch, username: str) -> list[dict]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, {"term": {"winlog.event_id": 22}}, user_filter(username)]}},
        size=0,
        aggs={"domains": {"terms": {"field": "winlog.event_data.QueryName", "size": 50}}},
    )
    return [{"domain": str(b["key"]).rstrip(".").lower(), "count": b["doc_count"]} for b in response["aggregations"]["domains"]["buckets"][:20]]


async def risk_components(
    es: AsyncElasticsearch,
    mongo: AsyncIOMotorDatabase,
    username: str,
    login_events: list[dict],
) -> tuple[int, list[str], dict[str, int]]:
    today_filter = [{"range": {"@timestamp": {"gte": "now-24h"}}}, user_filter(username)]
    failed, usb, suspicious, alerts = await asyncio.gather(
        es.count(index=get_settings().es_index_pattern, query={"bool": {"filter": today_filter + [{"term": {"winlog.event_id": 4625}}]}}),
        es.count(index=get_settings().es_index_pattern, query={"bool": {"filter": today_filter + [{"term": {"winlog.event_id": 6416}}]}}),
        es.count(index=get_settings().es_index_pattern, query={"bool": {"filter": today_filter + [{"terms": {"winlog.event_id": [4103, 4104, 4688, 1]}}], "must": [{"query_string": {"query": " OR ".join(f'"{kw}"' for kw in SUSPICIOUS_KEYWORDS)}}]}}),
        mongo.alerts.find({"affected_user": username, "status": "open"}).to_list(length=100),
    )
    score = 0
    reasons: list[str] = []
    if any(a.get("severity") == "critical" for a in alerts):
        score += 20
        reasons.append("+20 pts: open critical alert")
    if any(a.get("severity") == "high" for a in alerts):
        score += 15
        reasons.append("+15 pts: open high alert")
    failed_count = event_count_value(failed)
    if failed_count:
        points = min(20, failed_count * 3)
        score += points
        reasons.append(f"+{points} pts: {failed_count} failed login attempts")
    off_hours = [e for e in login_events if e["timestamp"] >= utc_now() - timedelta(hours=24) and (e["hour"] < 8 or e["hour"] >= 18)]
    if off_hours:
        score += 12
        reasons.append(f"+12 pts: {len(off_hours)} off-hours login event(s)")
    usb_count = event_count_value(usb)
    if usb_count:
        score += 5
        reasons.append(f"+5 pts: {usb_count} USB connection event(s)")
    suspicious_count = event_count_value(suspicious)
    if suspicious_count:
        score += 15
        reasons.append(f"+15 pts: {suspicious_count} suspicious command event(s)")
    return min(100, score), reasons, {
        "failed_logins_today": failed_count,
        "usb_connections_today": usb_count,
        "open_alerts": len(alerts),
    }


async def build_user_profile(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase, user: dict[str, Any]) -> dict[str, Any]:
    username = user["username"]
    hour_hist, typical_start, typical_end, login_events = await login_hour_profile(es, username)
    apps, domains, risk = await asyncio.gather(
        top_apps(es, username),
        top_domains(es, username),
        risk_components(es, mongo, username, login_events),
    )
    score, reasons, counters = risk
    existing = await mongo.user_profiles.find_one({"username": username})
    reset = bool(existing and existing.get("risk_score_reset"))
    normal_activities = (existing or {}).get("normal_activities") or {}
    profile = {
        "username": username,
        "host": user.get("host"),
        "last_active": parse_any_datetime(user.get("last_seen")),
        "risk_score": 0 if reset else score,
        "risk_level": risk_level(0 if reset else score),
        "risk_reasons": [] if reset else reasons,
        "login_hour_histogram": hour_hist,
        "typical_login_start": typical_start,
        "typical_login_end": typical_end,
        "usual_applications": apps,
        "usual_domains": domains,
        "normal_activities": {
            "applications": normal_activities.get("applications", []),
            "domains": normal_activities.get("domains", []),
            "login_hours": normal_activities.get("login_hours", {"start": 8, "end": 18}),
            "file_paths": normal_activities.get("file_paths", []),
            "network_destinations": normal_activities.get("network_destinations", []),
            "notes": normal_activities.get("notes", ""),
        },
        "last_calculated": utc_now(),
        "events_today": int(user.get("events_today") or 0),
        "failed_logins_today": counters["failed_logins_today"],
        "usb_connections_today": counters["usb_connections_today"],
        "open_alerts": counters["open_alerts"],
        "is_on_watchlist": bool(existing.get("is_on_watchlist")) if existing else False,
    }
    await mongo.user_profiles.update_one({"username": username}, {"$set": profile}, upsert=True)
    logger.info("[BehaviorProfiler] Updated profile for %s: score=%s", username, profile["risk_score"])
    return profile


async def build_behavior_profiles(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase) -> None:
    logger.info("[BehaviorProfiler] Starting profile update...")
    BEHAVIOR_STATUS["last_run"] = utc_now()
    BEHAVIOR_STATUS["errors"] = []
    users = await _unique_users(es)
    BEHAVIOR_STATUS["es_users_found"] = [u["username"] for u in users]
    logger.info("[BehaviorProfiler] Found %s unique users in ES", len(users))
    count = 0
    for user in users:
        try:
            await build_user_profile(es, mongo, user)
            count += 1
        except Exception as exc:
            message = f"{user.get('username')}: {exc}"
            BEHAVIOR_STATUS["errors"].append(message)
            logger.error("[BehaviorProfiler] Error for %s: %s", user.get("username"), exc)
    BEHAVIOR_STATUS["profiles_count"] = count
    logger.info("[BehaviorProfiler] Updated %s user profiles", count)


async def behavior_debug_status(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase) -> dict[str, Any]:
    profiles_count = await mongo.user_profiles.count_documents({})
    sample = await mongo.user_profiles.find_one({})
    users = BEHAVIOR_STATUS.get("es_users_found") or [u["username"] for u in await _unique_users(es)]
    return {
        "profiles_count": profiles_count,
        "last_run": BEHAVIOR_STATUS.get("last_run"),
        "sample_profile": sample,
        "es_users_found": users,
        "errors": BEHAVIOR_STATUS.get("errors", []),
    }
