from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from api import alerts, analytics, auth, auth_activity, debug, files, hosts, logs, lookups, ml, network, overview, settings, system, telemetry, threats, usb, users
from config import get_settings
from core.auth import current_user
from core.behavior_profiler import build_behavior_profiles
from core.host_tracker import refresh_host_statuses
from core.kigali_response import KigaliJSONResponse
from core.time_utils import kigali_iso, utc_now
from core.threat_detector import detect_threats
from dependencies import lifespan as dependency_lifespan
from ws.realtime import manager, realtime_endpoint

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("uba")
scheduler = AsyncIOScheduler(timezone="UTC")


@asynccontextmanager
async def app_lifespan(app: FastAPI) -> AsyncIterator[None]:
    cfg = get_settings()
    logger.info("=== UBA Platform Backend Starting ===")
    logger.info("Elasticsearch: %s", cfg.es_host)
    logger.info("MongoDB: %s", cfg.mongo_uri)
    logger.info("CORS origins: %s", cfg.cors_origins)
    async with dependency_lifespan(app):
        scheduler.add_job(run_threat_detector, "interval", args=[app], seconds=300, id="threat-detector", replace_existing=True)
        scheduler.add_job(refresh_and_broadcast_hosts, "interval", args=[app], seconds=300, id="host-tracker", replace_existing=True)
        scheduler.add_job(run_behavior_profiler, "interval", args=[app], seconds=900, id="behavior-profiler", replace_existing=True)
        scheduler.start()
        asyncio.create_task(initial_host_refresh(app))
        asyncio.create_task(run_behavior_profiler_once(app))
        broadcast_task = asyncio.create_task(manager.broadcast_loop(app.state.es, app.state.mongo))
        try:
            yield
        finally:
            broadcast_task.cancel()
            scheduler.shutdown(wait=False)


app = FastAPI(title="Intelligent UBA Platform", version="1.0.0", lifespan=app_lifespan, default_response_class=KigaliJSONResponse)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logger(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info("%s %s %sms", request.method, request.url.path, elapsed_ms)
    response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
    return response


protected = [Depends(current_user)]
app.include_router(logs.router)
app.include_router(overview.router, dependencies=protected)
app.include_router(hosts.router, dependencies=protected)
app.include_router(threats.router, dependencies=protected)
app.include_router(alerts.router, dependencies=protected)
app.include_router(settings.router, dependencies=protected)
app.include_router(lookups.router, dependencies=protected)
app.include_router(network.router, dependencies=protected)
app.include_router(files.router, dependencies=protected)
app.include_router(usb.router, dependencies=protected)
app.include_router(auth_activity.router, dependencies=protected)
app.include_router(analytics.router, dependencies=protected)
app.include_router(ml.router, dependencies=protected)
app.include_router(debug.router, dependencies=protected)
app.include_router(system.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(telemetry.router)


async def refresh_and_broadcast_hosts(app: FastAPI) -> None:
    try:
        changed = await refresh_host_statuses(app.state.mongo, app.state.es)
    except Exception as exc:
        logger.warning("Host refresh skipped this cycle: %s", exc)
        return
    for host in changed:
        await manager.broadcast({"type": "host_status_change", "data": host, "count": 1, "ts": kigali_iso(utc_now())})


async def initial_host_refresh(app: FastAPI) -> None:
    await asyncio.sleep(30)
    try:
        await refresh_host_statuses(app.state.mongo, app.state.es)
        logger.info("[Startup] Initial host refresh complete")
    except Exception as exc:
        logger.error("[Startup] Host refresh failed: %s", exc)


async def run_threat_detector(app: FastAPI) -> None:
    try:
        await detect_threats(app.state.es, app.state.mongo)
    except Exception as exc:
        logger.warning("Threat detector skipped this cycle: %s", exc)


async def run_behavior_profiler(app: FastAPI) -> None:
    try:
        await build_behavior_profiles(app.state.es, app.state.mongo)
    except Exception as exc:
        logger.warning("Behavior profiler skipped this cycle: %s", exc)


async def run_behavior_profiler_once(app: FastAPI) -> None:
    await asyncio.sleep(60)
    try:
        await build_behavior_profiles(app.state.es, app.state.mongo)
        logger.info("[Startup] Initial behavior profiler run complete")
    except Exception as exc:
        logger.error("[Startup] Behavior profiler failed: %s", exc)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "ts": kigali_iso(utc_now())}


@app.websocket("/ws/realtime")
async def websocket_realtime(websocket: WebSocket) -> None:
    await realtime_endpoint(websocket, app.state.es, app.state.mongo)
