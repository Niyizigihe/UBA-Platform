from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from elasticsearch import ApiError
from elasticsearch import AsyncElasticsearch
from fastapi import WebSocket, WebSocketDisconnect
from websockets.exceptions import ConnectionClosedError

from config import get_settings
from core.auth import validate_token
from core.behavior_profiler import rescore_user_immediately
from core.es_utils import healthy_index_pattern
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.event_translator import translate_event
from core.host_tracker import host_cache
from core.time_utils import kigali_iso, parse_any_datetime, utc_now

logger = logging.getLogger("uba.ws")

class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[WebSocket, str | None] = {}
        self.last_pong: dict[WebSocket, datetime] = {}
        self.last_ping: dict[WebSocket, datetime] = {}

    @staticmethod
    def _event_hostname(event: dict[str, Any]) -> str:
        raw = event.get("raw") if isinstance(event.get("raw"), dict) else {}
        raw_host = raw.get("host", {}) if isinstance(raw.get("host"), dict) else {}
        raw_winlog = raw.get("winlog", {}) if isinstance(raw.get("winlog"), dict) else {}
        hostname = (
            event.get("host")
            or event.get("hostname")
            or raw_host.get("hostname")
            or raw_host.get("name")
            or raw_winlog.get("computer_name")
            or ""
        )
        return str(hostname).strip().upper()

    async def connect(self, websocket: WebSocket, es: AsyncElasticsearch, mongo) -> bool:
        token = websocket.query_params.get("token")
        user = await validate_token(token or "", mongo) if token else None
        if not user:
            logger.info("[WS] Rejecting client without valid token: %s", id(websocket))
            await websocket.accept()
            await websocket.close(code=4001, reason="Unauthorized")
            return False
        await websocket.accept()
        self.active[websocket] = None
        self.last_pong[websocket] = utc_now()
        logger.info("[WS] Client connected: %s | Total: %s", id(websocket), len(self.active))
        try:
            settings = await get_cached_settings(mongo)
            response = await es.search(
                index=await healthy_index_pattern(es, get_settings().es_index_pattern),
                query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}], "must_not": build_detection_must_not(settings)}},
                size=80,
                sort=[{"@timestamp": {"order": "desc"}}],
            )
            body = response.body if hasattr(response, "body") else response
            events = [event for hit in reversed(body.get("hits", {}).get("hits", [])) if (event := translate_event(hit)) is not None and not should_hide_event(event, settings)]
        except ApiError:
            events = []
        if events:
            await self.mark_hosts_online(mongo, events)
            self.active[websocket] = events[-1]["timestamp"]
        try:
            await websocket.send_json({"type": "events", "data": events, "count": len(events), "ts": kigali_iso(utc_now())})
        except ConnectionClosedError:
            logger.info("[WS] Client disconnected before receiving initial events: %s", id(websocket))
            self.disconnect(websocket)
            return False
        return True

    def disconnect(self, websocket: WebSocket) -> None:
        self.active.pop(websocket, None)
        self.last_pong.pop(websocket, None)
        self.last_ping.pop(websocket, None)
        logger.info("[WS] Client disconnected: %s | Total: %s", id(websocket), len(self.active))

    async def broadcast(self, message: dict[str, Any]) -> None:
        for websocket in list(self.active):
            try:
                await websocket.send_json(message)
            except ConnectionClosedError:
                logger.info("[WS] Client %s closed connection during broadcast", id(websocket))
                self.disconnect(websocket)
            except Exception:
                logger.exception("[WS] Error on client %s while broadcasting", id(websocket))
                self.disconnect(websocket)

    async def mark_hosts_online(self, mongo, events: list[dict[str, Any]]) -> list[str]:
        now = utc_now()
        new_hosts: list[str] = []
        for event in events:
            hostname = self._event_hostname(event)
            if not hostname:
                continue
            last_seen = parse_any_datetime(event.get("timestamp")) or now
            result = await mongo.hosts.update_one(
                {"hostname": hostname},
                {
                    "$setOnInsert": {"first_seen": last_seen},
                    "$set": {"last_seen": last_seen, "status": "online", "offline_since": None},
                },
                upsert=True,
            )
            if result.upserted_id is not None:
                new_hosts.append(hostname)
        host_cache.clear()
        return new_hosts

    async def broadcast_loop(self, es: AsyncElasticsearch, mongo) -> None:
        while True:
            await asyncio.sleep(get_settings().ws_broadcast_interval_seconds)
            now = utc_now()
            for websocket, last_ts in list(self.active.items()):
                try:
                    last_pong = self.last_pong.get(websocket, now)
                    if (now - last_pong).total_seconds() > 30:
                        logger.info("[WS] Client disconnected: %s | Reason: pong timeout", id(websocket))
                        await websocket.close(code=1001)
                        self.disconnect(websocket)
                        continue
                    filters = [{"range": {"@timestamp": {"gte": "now-24h"}}}]
                    if last_ts:
                        filters = [{"range": {"@timestamp": {"gt": last_ts}}}]
                    settings = await get_cached_settings(mongo)
                    response = await es.search(
                        index=await healthy_index_pattern(es, get_settings().es_index_pattern),
                        query={"bool": {"filter": filters, "must_not": build_detection_must_not(settings)}},
                        size=500,
                        sort=[{"@timestamp": {"order": "asc"}}],
                    )
                    body = response.body if hasattr(response, "body") else response
                    hits = body.get("hits", {}).get("hits", [])
                    if hits:
                        events = [event for hit in hits if (event := translate_event(hit)) is not None and not should_hide_event(event, settings)]
                        if not events:
                            await websocket.send_json({"type": "heartbeat", "data": [], "count": 0, "ts": kigali_iso(now)})
                            continue
                        if settings.get("ml_enabled", False):
                            for event in events:
                                if event.get("severity") in ("high", "critical"):
                                    username = str(event.get("username") or "").strip()
                                    if username and username.lower() not in {"system", "(system)"}:
                                        asyncio.create_task(rescore_user_immediately(username, es, mongo))
                        new_hosts = await self.mark_hosts_online(mongo, events)
                        self.active[websocket] = events[-1]["timestamp"]
                        total_hits = body.get("hits", {}).get("total", 0)
                        total_value = total_hits.get("value", 0) if isinstance(total_hits, dict) else int(total_hits or 0)
                        await websocket.send_json({"type": "events", "data": events, "count": len(events), "skipped_count": max(0, total_value - len(events)), "ts": kigali_iso(now)})
                        for hostname in new_hosts:
                            await self.broadcast({"type": "host_status_change", "host": hostname, "status": "online", "is_new": True, "ts": kigali_iso(now)})
                        logger.info("[WS] Broadcast: %s events to %s clients", len(events), len(self.active))
                    else:
                        await websocket.send_json({"type": "heartbeat", "data": [], "count": 0, "ts": kigali_iso(now)})
                except ApiError:
                    await websocket.send_json({"type": "heartbeat", "data": [], "count": 0, "ts": kigali_iso(now)})
                except (WebSocketDisconnect, ConnectionClosedError):
                    logger.info("[WS] Client disconnected: %s | Reason: websocket disconnect during broadcast loop", id(websocket))
                    self.disconnect(websocket)
                except Exception as exc:
                    logger.error("[WS] Broadcast error on client %s: %s", id(websocket), exc)
                    self.disconnect(websocket)


manager = ConnectionManager()


async def ping_client(websocket: WebSocket, client_id: int) -> None:
    while True:
        await asyncio.sleep(20)
        try:
            now = utc_now()
            await websocket.send_json({"type": "ping", "data": [], "count": 0, "ts": kigali_iso(now)})
            manager.last_ping[websocket] = now
        except Exception as exc:
            logger.info("[WS] Client disconnected: %s | Reason: ping failed: %s", client_id, exc)
            break


async def realtime_endpoint(websocket: WebSocket, es: AsyncElasticsearch, mongo) -> None:
    if not await manager.connect(websocket, es, mongo):
        return
    client_id = id(websocket)
    ping_task = asyncio.create_task(ping_client(websocket, client_id))
    try:
        while True:
            message = await websocket.receive_text()
            if message == "pong" or '"type":"pong"' in message.replace(" ", ""):
                manager.last_pong[websocket] = utc_now()
    except WebSocketDisconnect:
        logger.info("[WS] Client disconnected: %s | Reason: client closed connection", client_id)
        manager.disconnect(websocket)
    except Exception as exc:
        logger.error("[WS] Error on client %s: %s", client_id, exc)
        manager.disconnect(websocket)
    finally:
        ping_task.cancel()
        try:
            await ping_task
        except asyncio.CancelledError:
            pass
