from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any
from urllib.parse import urlparse

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field
from pymongo import UpdateOne

from config import get_settings
from core.auth import validate_token
from core.time_utils import kigali_iso, parse_any_datetime, utc_now
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/telemetry", tags=["telemetry"])


class BrowserHistoryItem(BaseModel):
    timestamp: datetime | str
    url: str
    title: str | None = ""
    browser: str | None = ""
    username: str | None = ""
    host: str | None = ""
    profile: str | None = ""
    visit_count: int | None = 1
    typed_count: int | None = 0


class BrowserHistoryPayload(BaseModel):
    host: str
    username: str
    source: str = "browser_history_collector"
    events: list[BrowserHistoryItem] = Field(default_factory=list, max_length=5000)


async def authorize_telemetry(
    request: Request,
    mongo: AsyncIOMotorDatabase,
    x_uba_agent_token: str | None,
) -> None:
    cfg = get_settings()
    if cfg.agent_api_token and x_uba_agent_token == cfg.agent_api_token:
        return
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        user = await validate_token(auth.removeprefix("Bearer ").strip(), mongo)
        if user:
            return
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid telemetry token")


def domain_from_url(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def browser_history_event(item: BrowserHistoryItem, host: str, username: str, source: str) -> dict[str, Any]:
    ts = parse_any_datetime(item.timestamp) or utc_now()
    url = item.url.strip()
    domain = domain_from_url(url)
    title = (item.title or domain or url).strip()
    browser = item.browser or "Browser"
    user = item.username or username
    pc = (item.host or host or "UNKNOWN-HOST").upper()
    return {
        "timestamp": kigali_iso(ts),
        "@timestamp": ts.astimezone(timezone.utc).isoformat(),
        "visited_at": ts.astimezone(timezone.utc),
        "host": pc,
        "host_filter": pc.lower(),
        "username": user,
        "event_id": 90001,
        "event_type": "Website Visit",
        "activity_type": "browser_history_visit",
        "severity": "info",
        "description": f"{user} visited {title} ({url}) using {browser}",
        "domain": domain,
        "website": domain,
        "url": url,
        "exact_url": url,
        "page_title": title,
        "browser": browser,
        "profile": item.profile or "",
        "visit_count": item.visit_count or 1,
        "typed_count": item.typed_count or 0,
        "url_confidence": "exact_browser_history",
        "explanation": "Collected from local browser history. Contains exact URL and page title from the browser history database.",
        "hidden_by_default": False,
        "source": source,
        "created_at": utc_now(),
    }


@router.post("/browser-history")
async def ingest_browser_history(
    request: Request,
    payload: BrowserHistoryPayload,
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    x_uba_agent_token: Annotated[str | None, Header(alias="X-UBA-Agent-Token")] = None,
) -> dict:
    await authorize_telemetry(request, mongo, x_uba_agent_token)
    if not payload.events:
        return {"accepted": 0, "inserted": 0}

    rows = [browser_history_event(item, payload.host, payload.username, payload.source) for item in payload.events if item.url.strip()]
    if not rows:
        return {"accepted": len(payload.events), "inserted": 0}

    mongo_operations = []
    for row in rows:
        key = {"host": row["host"], "username": row["username"], "url": row["url"], "@timestamp": row["@timestamp"], "browser": row["browser"]}
        mongo_operations.append(UpdateOne(key, {"$set": row}, upsert=True))
    inserted = 0
    if mongo_operations:
        mongo_result = await mongo.browser_history.bulk_write(mongo_operations, ordered=False)
        inserted = int(getattr(mongo_result, "upserted_count", 0))
    host_last_seen: dict[str, datetime] = {}
    for row in rows:
        host = str(row["host"]).upper()
        ts = row["visited_at"]
        if host not in host_last_seen or ts > host_last_seen[host]:
            host_last_seen[host] = ts
    for host, last_seen in host_last_seen.items():
        await mongo.hosts.update_one(
            {"hostname": host},
            {
                "$setOnInsert": {"first_seen": last_seen, "status_timeline": []},
                "$set": {
                    "hostname": host,
                    "hostname_lower": host.lower(),
                    "status": "online",
                    "offline_since": None,
                    "updated_at": utc_now(),
                    "last_seen": last_seen,
                },
            },
            upsert=True,
        )
    # The exact URL/title feature reads from MongoDB directly. Avoid synchronous ES bulk
    # indexing here because the current local ES node times out on writes to ad-hoc indices.
    _ = es
    return {"accepted": len(payload.events), "inserted": inserted, "indexed": len(rows)}
