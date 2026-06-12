import asyncio
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import create_access_token, current_user, hash_password, require_roles, verify_password
from dependencies import get_es, get_mongo
from elasticsearch import AsyncElasticsearch
from config import get_settings
from models.user import Token, UserCreate, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


def public_user(doc: dict) -> dict:
    return {"id": str(doc["_id"]), "username": doc["username"], "email": doc.get("email"), "role": doc["role"], "disabled": doc.get("disabled", False), "created_at": doc["created_at"]}


def profile_defaults(doc: dict | None) -> dict:
    doc = dict(doc or {})
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    histogram = {str(hour): 0 for hour in range(24)}
    histogram.update(doc.get("login_hour_histogram") or {})
    return {
        **doc,
        "username": doc.get("username") or "",
        "host": doc.get("host") or "",
        "risk_score": int(doc.get("risk_score") or 0),
        "risk_level": doc.get("risk_level") or "low",
        "risk_reasons": doc.get("risk_reasons") or [],
        "login_hour_histogram": histogram,
        "usual_applications": doc.get("usual_applications") or [],
        "usual_domains": doc.get("usual_domains") or [],
        "normal_activities": doc.get("normal_activities") or {
            "applications": [],
            "domains": [],
            "login_hours": {"start": 8, "end": 18},
            "file_paths": [],
            "network_destinations": [],
            "notes": "",
        },
        "events_today": int(doc.get("events_today") or doc.get("event_count_today") or 0),
        "event_count_today": int(doc.get("events_today") or doc.get("event_count_today") or 0),
        "failed_logins_today": int(doc.get("failed_logins_today") or 0),
        "usb_connections_today": int(doc.get("usb_connections_today") or 0),
        "open_alerts": int(doc.get("open_alerts") or 0),
        "is_on_watchlist": bool(doc.get("is_on_watchlist", False)),
        "last_active": doc.get("last_active") or doc.get("last_seen"),
        "last_calculated": doc.get("last_calculated"),
        "alerts": doc.get("alerts") or [],
        "ml_features": doc.get("ml_features") or {},
        "ml_feature_names": doc.get("ml_feature_names") or [],
        "ml_model_score": float(doc.get("ml_model_score") or 0),
        "ml_anomaly_score": float(doc.get("ml_anomaly_score") or 0),
        "ml_score": doc.get("ml_score"),
        "combined_rule_score": int(doc.get("combined_rule_score") or 0),
        "ml_score_raw": float(doc.get("ml_score_raw") or 0),
        "ml_risk_score": int(doc.get("ml_risk_score") or 0),
        "ml_status": doc.get("ml_status") or "NORMAL",
        "ml_paths": doc.get("ml_paths") or {},
        "ml_explanations": doc.get("ml_explanations") or [],
        "ml_enabled": bool(doc.get("ml_enabled", False)),
    }


async def fallback_profiles_from_es(es: AsyncElasticsearch) -> list[dict]:
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}},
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
                """,
            },
        },
        aggs={
            "target_users": {"terms": {"field": "uba_target_user", "size": 100}},
            "subject_users": {"terms": {"field": "uba_subject_user", "size": 100}},
            "sysmon_users": {"terms": {"field": "uba_sysmon_user", "size": 100}},
        },
    )
    body = response.body if hasattr(response, "body") else response
    seen: dict[str, int] = {}
    skip = {
        "system", "local service", "network service", "anonymous logon", "window manager",
        "font driver host", "guest", "administrator", "administrators", "defaultaccount",
        "codexsandboxoffline", "codexsandboxonline", "autres", "users", "none", "-", "",
    }
    for agg in ("target_users", "subject_users", "sysmon_users"):
        for bucket in body.get("aggregations", {}).get(agg, {}).get("buckets", []):
            raw = str(bucket.get("key") or "").split("\\")[-1].strip()
            lower = raw.lower()
            if lower in skip or lower.startswith(("dwm-", "umfd-", "s-1-5-")) or raw.endswith("$"):
                continue
            seen[raw] = seen.get(raw, 0) + int(bucket.get("doc_count") or 0)
    if not seen:
        fallback = await es.search(
            index=get_settings().es_index_pattern,
            query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}]}},
            size=2000,
            sort=[{"@timestamp": {"order": "desc"}}],
            source_includes=[
                "winlog.event_data.TargetUserName",
                "winlog.event_data.SubjectUserName",
                "winlog.event_data.User",
            ],
        )
        fallback_body = fallback.body if hasattr(fallback, "body") else fallback
        for hit in fallback_body.get("hits", {}).get("hits", []):
            event_data = (hit.get("_source", {}).get("winlog", {}) or {}).get("event_data", {}) or {}
            for raw_user in (
                event_data.get("TargetUserName"),
                event_data.get("SubjectUserName"),
                event_data.get("User"),
            ):
                raw = str(raw_user or "").split("\\")[-1].strip()
                lower = raw.lower()
                if lower in skip or lower.startswith(("dwm-", "umfd-", "s-1-5-")) or raw.endswith("$") or not raw:
                    continue
                seen[raw] = seen.get(raw, 0) + 1
    return [profile_defaults({"username": username, "events_today": count, "risk_reasons": ["Profile being built from recent ES activity."]}) for username, count in sorted(seen.items())]


@router.get("/list")
async def users_list(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
) -> list[dict]:
    rows: list[dict] = []
    async for doc in mongo.user_profiles.find({}, {"username": 1, "host": 1, "events_today": 1, "event_count_today": 1, "last_active": 1, "last_calculated": 1, "risk_score": 1, "risk_level": 1}).sort("risk_score", -1):
        rows.append(profile_defaults(doc))
    if not rows:
        rows = await fallback_profiles_from_es(es)
    return [
        {
            "username": row.get("username", ""),
            "host": row.get("host", ""),
            "event_count_today": int(row.get("event_count_today") or row.get("events_today") or 0),
            "last_seen": row.get("last_active") or row.get("last_calculated"),
            "risk_score": int(row.get("risk_score") or 0),
            "risk_level": row.get("risk_level") or "low",
        }
        for row in rows
        if row.get("username")
    ]


@router.post("/login", response_model=Token)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    user = await mongo.users.find_one({"username": form.username})
    if not user or not verify_password(form.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return {"access_token": create_access_token({"sub": user["username"], "role": user["role"]})}


@router.get("/me")
async def me(user: Annotated[dict, Depends(current_user)]) -> dict:
    return public_user(user)


@router.get("")
async def list_users(mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], _: Annotated[dict, Depends(require_roles("admin"))]) -> list[dict]:
    return [public_user(doc) async for doc in mongo.users.find({}).sort("username", 1)]


@router.get("/profiles")
async def user_profiles(
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
) -> list[dict]:
    rows = []
    async for doc in mongo.user_profiles.find({}).sort("risk_score", -1):
        rows.append(profile_defaults(doc))
    if not rows:
        return await fallback_profiles_from_es(es)
    return rows


@router.get("/{username}/profile")
async def user_profile(username: str, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], es: Annotated[AsyncElasticsearch, Depends(get_es)]) -> dict:
    profile = await mongo.user_profiles.find_one({"username": username})
    if profile:
        profile["alerts"] = [{**{k: v for k, v in alert.items() if k != "_id"}, "id": str(alert["_id"])} async for alert in mongo.alerts.find({"affected_user": username}).sort("triggered_at", -1).limit(20)]
        return profile_defaults(profile)
    filters = [
        {"range": {"@timestamp": {"gte": "now-24h"}}},
        {
            "bool": {
                "should": [
                    {"term": {"winlog.event_data.SubjectUserName.keyword": username}},
                    {"term": {"winlog.event_data.TargetUserName.keyword": username}},
                    {"term": {"winlog.event_data.User.keyword": username}},
                    {"match_phrase": {"winlog.event_data.SubjectUserName": username}},
                    {"match_phrase": {"winlog.event_data.TargetUserName": username}},
                    {"match_phrase": {"winlog.event_data.User": username}},
                ],
                "minimum_should_match": 1,
            }
        },
    ]
    events, processes, alerts, history_domains = await asyncio.gather(
        es.count(index=get_settings().es_index_pattern, query={"bool": {"filter": filters}}),
        es.search(index=get_settings().es_index_pattern, query={"bool": {"filter": filters + [{"terms": {"winlog.event_id": [1, 4688]}}]}}, size=0, aggs={"items": {"terms": {"field": "winlog.event_data.Image.keyword", "size": 10}}}),
        mongo.alerts.find({"affected_user": username}).sort("triggered_at", -1).limit(20).to_list(length=20),
        mongo.browser_history.aggregate([
            {"$match": {"username": username}},
            {"$group": {"_id": "$website", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
        ]).to_list(length=10),
    )
    app_buckets = processes.body.get("aggregations", {}).get("items", {}).get("buckets", []) if hasattr(processes, "body") else processes.get("aggregations", {}).get("items", {}).get("buckets", [])
    return profile_defaults({
        "username": username,
        "host": None,
        "risk_score": min(100, len(alerts) * 12 + events["count"] // 100),
        "risk_level": "low",
        "risk_reasons": [],
        "event_count_today": events["count"],
        "events_today": events["count"],
        "failed_logins_today": 0,
        "usb_connections_today": 0,
        "is_on_watchlist": False,
        "normal_activities": {"applications": [], "domains": [], "login_hours": {"start": 8, "end": 18}, "file_paths": [], "network_destinations": [], "notes": ""},
        "login_hour_histogram": {str(hour): 0 for hour in range(24)},
        "usual_applications": [{"app_name": b["key"].split("\\")[-1], "count": b["doc_count"]} for b in app_buckets],
        "usual_domains": [{"domain": row.get("_id"), "count": row.get("count", 0)} for row in history_domains if row.get("_id")],
        "typical_processes": [{"process": b["key"].split("\\")[-1], "count": b["doc_count"]} for b in app_buckets],
        "alerts": [{**{k: v for k, v in alert.items() if k != "_id"}, "id": str(alert["_id"])} for alert in alerts],
    })


@router.post("/{username}/watchlist")
async def watchlist(username: str, payload: dict, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], _: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    enabled = bool(payload.get("enabled", True))
    await mongo.user_profiles.update_one({"username": username}, {"$set": {"is_on_watchlist": enabled}}, upsert=True)
    return {"ok": True, "username": username, "is_on_watchlist": enabled}


@router.post("/{username}/reset-score")
async def reset_score(username: str, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], _: Annotated[dict, Depends(require_roles("admin", "analyst"))]) -> dict:
    await mongo.user_profiles.update_one(
        {"username": username},
        {"$set": {"risk_score": 0, "risk_level": "low", "risk_reasons": [], "risk_score_reset": True}},
        upsert=True,
    )
    return {"ok": True, "username": username, "risk_score": 0}


@router.put("/{username}/normal-activities")
async def update_normal_activities(
    username: str,
    payload: dict,
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    _: Annotated[dict, Depends(require_roles("admin", "analyst"))],
) -> dict:
    normal = {
        "applications": payload.get("applications") or [],
        "domains": payload.get("domains") or [],
        "login_hours": payload.get("login_hours") or {"start": 8, "end": 18},
        "file_paths": payload.get("file_paths") or [],
        "network_destinations": payload.get("network_destinations") or [],
        "notes": payload.get("notes") or "",
        "updated_at": datetime.now(timezone.utc),
    }
    await mongo.user_profiles.update_one(
        {"username": username},
        {"$set": {"username": username, "normal_activities": normal}},
        upsert=True,
    )
    return {"ok": True, "username": username, "normal_activities": normal}


@router.post("")
async def create_user(payload: UserCreate, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], _: Annotated[dict, Depends(require_roles("admin"))]) -> dict:
    existing = await mongo.users.find_one({"username": payload.username})
    if existing:
        raise HTTPException(409, "Username already exists")
    doc = payload.model_dump(exclude={"password"})
    doc["password_hash"] = hash_password(payload.password)
    doc["created_at"] = datetime.now(timezone.utc)
    doc["disabled"] = False
    result = await mongo.users.insert_one(doc)
    doc["_id"] = result.inserted_id
    return public_user(doc)


@router.put("/{username}")
async def update_user(username: str, payload: UserUpdate, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin"))]) -> dict:
    update = payload.model_dump(exclude_none=True)
    if username == user.get("username") and update.get("role") and update["role"] != user.get("role"):
        raise HTTPException(400, "You cannot change your own role")
    if "password" in update:
        update["password_hash"] = hash_password(update.pop("password"))
    result = await mongo.users.update_one({"username": username}, {"$set": update})
    if not result.matched_count:
        raise HTTPException(404, "User not found")
    return {"ok": True}


@router.delete("/{username}")
async def delete_user(username: str, mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)], user: Annotated[dict, Depends(require_roles("admin"))]) -> dict:
    if username == user.get("username"):
        raise HTTPException(400, "You cannot delete your own user account")
    result = await mongo.users.delete_one({"username": username})
    if not result.deleted_count:
        raise HTTPException(404, "User not found")
    return {"ok": True}
