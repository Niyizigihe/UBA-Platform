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
from core.es_utils import healthy_index_pattern
from core.event_translator import friendly_app
from core.ml_detector import feature_template, score_user_features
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
    group_or_builtin = {
        "unknown", "-", "administrator", "administrators", "backup operators",
        "users", "autres", "defaultaccount", "codexsandboxoffline",
        "codexsandboxonline", "guest",
    }
    if not user or lower in group_or_builtin or lower in SYSTEM_ACCOUNTS:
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
                {"term": {"winlog.event_data.SubjectUserName.keyword": username}},
                {"term": {"winlog.event_data.TargetUserName.keyword": username}},
                {"term": {"winlog.event_data.User.keyword": username}},
            ],
            "minimum_should_match": 1,
        }
    }


def event_count_value(response: dict) -> int:
    body = response.body if hasattr(response, "body") else response
    return int(body.get("count", 0))


async def _unique_users(es: AsyncElasticsearch) -> list[dict[str, Any]]:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}]}},
        size=0,
        runtime_mappings={
            "uba_target_user": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.TargetUserName.keyword') && !doc['winlog.event_data.TargetUserName.keyword'].empty) emit(doc['winlog.event_data.TargetUserName.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.TargetUserName') && !doc['winlog.event_data.TargetUserName'].empty) emit(doc['winlog.event_data.TargetUserName'].value);
                """,
            },
            "uba_subject_user": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.SubjectUserName.keyword') && !doc['winlog.event_data.SubjectUserName.keyword'].empty) emit(doc['winlog.event_data.SubjectUserName.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.SubjectUserName') && !doc['winlog.event_data.SubjectUserName'].empty) emit(doc['winlog.event_data.SubjectUserName'].value);
                """,
            },
            "uba_sysmon_user": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.User.keyword') && !doc['winlog.event_data.User.keyword'].empty) emit(doc['winlog.event_data.User.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.User') && !doc['winlog.event_data.User'].empty) emit(doc['winlog.event_data.User'].value);
                    else if (doc.containsKey('winlog.user.name.keyword') && !doc['winlog.user.name.keyword'].empty) emit(doc['winlog.user.name.keyword'].value);
                """,
            },
        },
        aggs={
            "target_users": {"terms": {"field": "uba_target_user", "size": 200}},
            "subject_users": {"terms": {"field": "uba_subject_user", "size": 200}},
            "sysmon_users": {"terms": {"field": "uba_sysmon_user", "size": 200}},
        },
    )
    body = response.body if hasattr(response, "body") else response
    usernames: set[str] = set()
    for agg_name in ("target_users", "subject_users", "sysmon_users"):
        for bucket in body.get("aggregations", {}).get(agg_name, {}).get("buckets", []):
            if user := clean_username(bucket.get("key")):
                usernames.add(user)
    if not usernames:
        fallback = await es.search(
            index=index,
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}]}},
            size=2000,
            sort=[{"@timestamp": {"order": "desc"}}],
            source_includes=[
                "@timestamp",
                "host.hostname",
                "host.name",
                "winlog.event_data.TargetUserName",
                "winlog.event_data.SubjectUserName",
                "winlog.event_data.User",
            ],
        )
        fallback_body = fallback.body if hasattr(fallback, "body") else fallback
        for hit in fallback_body.get("hits", {}).get("hits", []):
            src = hit.get("_source", {})
            event_data = (src.get("winlog", {}) or {}).get("event_data", {}) or {}
            for raw_user in (
                event_data.get("TargetUserName"),
                event_data.get("SubjectUserName"),
                event_data.get("User"),
            ):
                if user := clean_username(raw_user):
                    usernames.add(user)

    users: list[dict[str, Any]] = []
    for username in sorted(usernames):
        latest, count = await asyncio.gather(
            es.search(
                index=index,
                query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, user_filter(username)]}},
                size=1,
                sort=[{"@timestamp": {"order": "desc"}}],
                source_includes=["@timestamp", "host"],
            ),
            es.count(
                index=index,
                query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, user_filter(username)]}},
            ),
        )
        latest_body = latest.body if hasattr(latest, "body") else latest
        hit = latest_body.get("hits", {}).get("hits", [{}])[0].get("_source", {}) if latest_body.get("hits", {}).get("hits") else {}
        host = (hit.get("host", {}) or {}).get("name") or (hit.get("host", {}) or {}).get("hostname")
        users.append({
            "username": username,
            "host": host.upper() if host else None,
            "last_seen": hit.get("@timestamp"),
            "events_today": event_count_value(count),
        })
    return users


async def login_hour_profile(es: AsyncElasticsearch, username: str) -> tuple[dict[str, int], int, int, list[dict]]:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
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
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, {"term": {"winlog.event_id": 1}}, user_filter(username)]}},
        size=0,
        runtime_mappings={
            "uba_image": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.Image.keyword') && !doc['winlog.event_data.Image.keyword'].empty) emit(doc['winlog.event_data.Image.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.Image') && !doc['winlog.event_data.Image'].empty) emit(doc['winlog.event_data.Image'].value);
                    else if (doc.containsKey('process.executable.keyword') && !doc['process.executable.keyword'].empty) emit(doc['process.executable.keyword'].value);
                """,
            }
        },
        aggs={"apps": {"terms": {"field": "uba_image", "size": 50}}},
    )
    counts: Counter[str] = Counter()
    body = response.body if hasattr(response, "body") else response
    for bucket in body.get("aggregations", {}).get("apps", {}).get("buckets", []):
        name = PureWindowsPath(str(bucket["key"])).name.lower()
        if name and name not in WINDOWS_SYSTEM_PROCESSES:
            counts[friendly_app(name)] += bucket["doc_count"]
    return [{"app_name": app, "count": count} for app, count in counts.most_common(20)]


async def top_domains(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase, username: str) -> list[dict]:
    rows = await mongo.browser_history.aggregate([
        {"$match": {"username": username, "visited_at": {"$gte": utc_now() - timedelta(days=30)}}},
        {"$group": {"_id": "$website", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 20},
    ]).to_list(length=20)
    if rows:
        return [{"domain": str(row.get("_id")), "count": int(row.get("count") or 0)} for row in rows if row.get("_id")]
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, {"term": {"winlog.event_id": 22}}, user_filter(username)]}},
        size=0,
        runtime_mappings={
            "uba_domain": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.QueryName.keyword') && !doc['winlog.event_data.QueryName.keyword'].empty) emit(doc['winlog.event_data.QueryName.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.QueryName') && !doc['winlog.event_data.QueryName'].empty) emit(doc['winlog.event_data.QueryName'].value);
                """,
            }
        },
        aggs={"domains": {"terms": {"field": "uba_domain", "size": 50}}},
    )
    body = response.body if hasattr(response, "body") else response
    return [{"domain": str(b["key"]).rstrip(".").lower(), "count": b["doc_count"]} for b in body.get("aggregations", {}).get("domains", {}).get("buckets", [])[:20]]


async def ml_feature_set(
    es: AsyncElasticsearch,
    mongo: AsyncIOMotorDatabase,
    username: str,
    login_events: list[dict],
) -> dict[str, float]:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    after_hours_logins = sum(1 for event in login_events if event["hour"] < 7 or event["hour"] > 19)
    weekend_logins = sum(1 for event in login_events if event["timestamp"].astimezone(KIGALI_TZ).weekday() >= 5)
    host_search, usb_summary, user_doc = await asyncio.gather(
        es.search(
            index=index,
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, user_filter(username)]}},
            size=0,
            aggs={"hosts": {"terms": {"field": "host.hostname.keyword", "size": 50}}},
        ),
        es.search(
            index=index,
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-30d"}}}, user_filter(username), {"term": {"winlog.event_id": 6416}}]}},
            size=0,
            aggs={"devices": {"terms": {"field": "winlog.event_data.DeviceInstanceId.keyword", "size": 100}}},
        ),
        mongo.users.find_one({"username": username}),
    )
    host_body = host_search.body if hasattr(host_search, "body") else host_search
    usb_body = usb_summary.body if hasattr(usb_summary, "body") else usb_summary
    unique_pcs = len(host_body.get("aggregations", {}).get("hosts", {}).get("buckets", []))
    unique_devices = len(usb_body.get("aggregations", {}).get("devices", {}).get("buckets", []))
    usb_events = sum(int(bucket.get("doc_count") or 0) for bucket in usb_body.get("aggregations", {}).get("devices", {}).get("buckets", []))
    is_admin = 1.0 if str((user_doc or {}).get("role") or "").lower() == "admin" else 0.0
    department = str((user_doc or {}).get("department") or (user_doc or {}).get("functional_unit") or "")
    is_finance = 1.0 if "finance" in department.lower() else 0.0

    features = feature_template({
        "total_logins": len(login_events),
        "after_hours_logins": after_hours_logins,
        "weekend_logins": weekend_logins,
        "unique_pcs": unique_pcs,
        "after_hours_ratio": (after_hours_logins / len(login_events)) if login_events else 0.0,
        "usb_events": usb_events,
        "unique_devices": unique_devices,
        "total_emails": 0,
        "external_emails": 0,
        "avg_email_size": 0,
        "emails_with_attachments": 0,
        "external_ratio": 0,
        "is_admin": is_admin,
        "is_finance": is_finance,
    })
    return features


async def risk_components(
    es: AsyncElasticsearch,
    mongo: AsyncIOMotorDatabase,
    username: str,
    login_events: list[dict],
) -> tuple[int, list[str], dict[str, int]]:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    today_filter = [{"range": {"@timestamp": {"gte": "now-24h"}}}, user_filter(username)]
    failed, usb, suspicious, alerts = await asyncio.gather(
        es.count(index=index, query={"bool": {"filter": today_filter + [{"term": {"winlog.event_id": 4625}}]}}),
        es.count(index=index, query={"bool": {"filter": today_filter + [{"term": {"winlog.event_id": 6416}}]}}),
        es.count(index=index, query={"bool": {"filter": today_filter + [{"terms": {"winlog.event_id": [4103, 4104, 4688, 1]}}], "must": [{"query_string": {"query": " OR ".join(f'"{kw}"' for kw in SUSPICIOUS_KEYWORDS)}}]}}),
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


async def get_app_settings(mongo: AsyncIOMotorDatabase) -> dict[str, Any]:
    return await mongo.settings.find_one({"_id": "app"}) or {}


def combine_risk_scores(rule_score: int, ml_score_percent: int, settings: dict[str, Any]) -> int:
    ml_weight = max(0, min(100, int(settings.get("ml_score_weight", 30) or 30)))
    rule_weight = 100 - ml_weight
    combined = round((rule_score * rule_weight + ml_score_percent * ml_weight) / 100)
    return max(0, min(100, combined))


async def append_ml_history(mongo: AsyncIOMotorDatabase, username: str, result: dict[str, Any]) -> None:
    history_entry = {
        "timestamp": utc_now(),
        "ml_score": round(float(result.get("final_score", 0)) * 100, 1),
        "ml_score_raw": float(result.get("final_score", 0)),
        "ml_status": result.get("status"),
        "features": result.get("features", {}),
    }
    await mongo.ml_score_history.update_one(
        {"username": username},
        {"$push": {"history": {"$each": [history_entry], "$slice": -30}}},
        upsert=True,
    )


async def build_user_profile(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase, user: dict[str, Any]) -> dict[str, Any]:
    username = user["username"]
    hour_hist, typical_start, typical_end, login_events = await login_hour_profile(es, username)
    apps, domains, risk, ml_features, settings = await asyncio.gather(
        top_apps(es, username),
        top_domains(es, mongo, username),
        risk_components(es, mongo, username, login_events),
        ml_feature_set(es, mongo, username, login_events),
        get_app_settings(mongo),
    )
    score, reasons, counters = risk
    ml_enabled = bool(settings.get("ml_enabled", False))
    ml_result = score_user_features(username, ml_features) if ml_enabled else None
    existing = await mongo.user_profiles.find_one({"username": username})
    reset = bool(existing and existing.get("risk_score_reset"))
    normal_activities = (existing or {}).get("normal_activities") or {}
    combined_score = 0 if reset else combine_risk_scores(score, round(float((ml_result or {}).get("final_score", 0)) * 100), settings) if ml_enabled else score
    profile = {
        "username": username,
        "host": user.get("host"),
        "last_active": parse_any_datetime(user.get("last_seen")),
        "risk_score": combined_score,
        "risk_level": risk_level(combined_score),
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
        "ml_enabled": ml_enabled,
        "ml_features": (ml_result or {}).get("features", {}),
        "ml_feature_names": (ml_result or {}).get("feature_names", []),
        "ml_model_score": (ml_result or {}).get("supervised_score"),
        "ml_anomaly_score": (ml_result or {}).get("anomaly_score"),
        "ml_score": round(float((ml_result or {}).get("final_score", 0)) * 100, 1) if ml_enabled else None,
        "ml_score_raw": float((ml_result or {}).get("final_score", 0)) if ml_enabled else None,
        "ml_risk_score": round(float((ml_result or {}).get("final_score", 0)) * 100) if ml_enabled else 0,
        "ml_status": (ml_result or {}).get("status"),
        "ml_explanations": (ml_result or {}).get("explanations", []),
        "ml_paths": (ml_result or {}).get("paths", {}),
        "ml_anomaly": bool(ml_enabled and round(float((ml_result or {}).get("final_score", 0)) * 100, 1) >= float(settings.get("ml_alert_threshold", 70) or 70)),
        "last_ml_update": utc_now() if ml_enabled else None,
        "combined_rule_score": score,
    }
    await mongo.user_profiles.update_one({"username": username}, {"$set": profile}, upsert=True)
    if ml_enabled and ml_result:
        await append_ml_history(mongo, username, ml_result)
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


async def rescore_user_immediately(username: str, es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase) -> None:
    settings = await get_app_settings(mongo)
    if not settings.get("ml_enabled", False):
        return
    user = await mongo.user_profiles.find_one({"username": username})
    if not user:
        latest = await _unique_users(es)
        user = next((row for row in latest if row.get("username") == username), None)
    if not user:
        return
    profile = await build_user_profile(es, mongo, user)
    logger.info("[ML] Immediate rescore %s: %.1f%% %s", username, float(profile.get("ml_score") or 0), profile.get("ml_status") or "NORMAL")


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
