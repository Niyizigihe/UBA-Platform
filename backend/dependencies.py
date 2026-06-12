from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from datetime import datetime, timezone

from elasticsearch import AsyncElasticsearch, AuthenticationException
from fastapi import FastAPI, Request
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
import bcrypt

from config import get_settings

logger = logging.getLogger(__name__)


class AppState:
    es: AsyncElasticsearch | None = None
    mongo_client: AsyncIOMotorClient | None = None
    mongo: AsyncIOMotorDatabase | None = None


state = AppState()


def get_es(request: Request) -> AsyncElasticsearch:
    return request.app.state.es


def get_mongo(request: Request) -> AsyncIOMotorDatabase:
    return request.app.state.mongo


async def ensure_elasticsearch_assets(es: AsyncElasticsearch) -> None:
    settings = get_settings()
    await es.ilm.put_lifecycle(
        name="uba-logs-ilm",
        policy={
            "phases": {
                "hot": {"actions": {}},
                "warm": {
                    "min_age": "7d",
                    "actions": {"readonly": {}, "forcemerge": {"max_num_segments": 1}},
                },
                "delete": {"min_age": f"{settings.log_retention_days}d", "actions": {"delete": {}}},
            }
        },
    )
    await es.indices.put_index_template(
        name="uba-logs",
        index_patterns=["winlogbeat-*"],
        template={
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "index.refresh_interval": "5s",
                "index.codec": "best_compression",
                "index.lifecycle.name": "uba-logs-ilm",
            },
            "mappings": {
                "dynamic": False,
                "properties": {
                    "@timestamp": {"type": "date"},
                    "host.name": {"type": "keyword"},
                    "winlog.event_id": {"type": "integer"},
                    "winlog.provider_name": {"type": "keyword"},
                    "winlog.event_data.TargetUserName": {"type": "keyword"},
                    "winlog.event_data.SubjectUserName": {"type": "keyword"},
                    "winlog.event_data.IpAddress": {"type": "keyword"},
                    "winlog.event_data.Image": {"type": "keyword"},
                    "winlog.event_data.CommandLine": {"type": "text"},
                    "winlog.event_data.TargetFilename": {"type": "keyword"},
                    "winlog.event_data.QueryName": {"type": "keyword"},
                    "winlog.event_data.DestinationIp": {"type": "ip"},
                    "winlog.event_data.DestinationPort": {"type": "integer"},
                    "winlog.event_data.DeviceDescription": {"type": "keyword"},
                    "uba.description": {"type": "text"},
                    "uba.activity_type": {"type": "keyword"},
                    "uba.severity": {"type": "keyword"},
                    "uba.website_visited": {"type": "keyword"},
                    "message": {"type": "text"},
                },
            },
        },
    )
    try:
        rows = await es.cat.indices(index="winlogbeat-*", format="json")
        for row in rows.body:
            index_name = row.get("index")
            if not index_name or row.get("status") != "open":
                continue
            try:
                await es.indices.put_settings(
                    index=index_name,
                    settings={
                        "index.number_of_replicas": 0,
                        "index.blocks.read_only_allow_delete": False,
                    },
                )
            except Exception as exc:
                logger.warning("Could not normalize Elasticsearch settings for %s: %s", index_name, exc)
    except Exception as exc:
        logger.warning("Could not inspect existing winlogbeat indices: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    es = AsyncElasticsearch(
        settings.es_host,
        basic_auth=(settings.es_user, settings.es_password),
        retry_on_timeout=True,
        max_retries=3,
        request_timeout=300,
    )
    mongo_client = AsyncIOMotorClient(settings.mongo_uri)
    mongo = mongo_client[settings.mongo_db]
    app.state.es = state.es = es
    app.state.mongo_client = state.mongo_client = mongo_client
    app.state.mongo = state.mongo = mongo

    try:
        await ensure_elasticsearch_assets(es)
    except AuthenticationException:
        logger.error("Elasticsearch authentication failed. Update ES_USER/ES_PASSWORD in the project .env file.")
    except Exception:
        logger.exception("Failed to ensure Elasticsearch assets")

    await mongo.settings.update_one({"_id": "app"}, {"$setOnInsert": default_settings()}, upsert=True)
    await mongo.users.create_index("username", unique=True)
    await mongo.alerts.create_index([("rule_name", 1), ("triggered_at", -1), ("status", 1)])
    await mongo.hosts.create_index("hostname", unique=True)
    await mongo.browser_history.create_index([("host", 1), ("username", 1), ("@timestamp", -1)])
    await mongo.browser_history.create_index([("host", 1), ("username", 1), ("url", 1), ("@timestamp", 1), ("browser", 1)], unique=True)
    await ensure_default_admin(mongo)
    yield
    await es.close()
    mongo_client.close()


def default_settings() -> dict:
    return {
        "_id": "app",
        "brute_force_threshold": 5,
        "brute_force_window_minutes": 5,
        "off_hours_start": "18:00",
        "off_hours_end": "08:00",
        "working_days": [1, 2, 3, 4, 5],
        "mass_file_deletion_threshold": 20,
        "mass_file_window_minutes": 10,
        "usb_transfer_file_threshold": 10,
        "log_table_refresh_seconds": 5,
        "dashboard_refresh_seconds": 30,
        "logs_per_page": 50,
        "timezone": "Africa/Kigali",
        "log_retention_days": get_settings().log_retention_days,
        "alert_email_enabled": False,
        "alert_email_recipients": [],
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_username": "",
        "smtp_app_password": "",
        "smtp_from": "",
        "ml_enabled": False,
        "ml_score_weight": 30,
        "ml_alert_threshold": 70,
        "ml_model_path": None,
        "hide_system_account_events": True,
        "hide_system_accounts": True,
        "hide_machine_accounts": True,
        "hide_background_dns_queries": True,
        "hide_background_dns": True,
        "hide_loopback_network_connections": True,
        "hide_loopback_connections": True,
        "hide_known_windows_processes": True,
        "hide_windows_system_processes": True,
        "show_all_raw_events": False,
        "show_all_raw": False,
        "host_timeout_minutes": 5,
        "appearance_font_size": "medium",
        "appearance_table_density": "normal",
        "appearance_chart_animation": True,
    }


async def ensure_default_admin(mongo: AsyncIOMotorDatabase) -> None:
    if await mongo.users.count_documents({}) > 0:
        return
    await mongo.users.insert_one(
        {
            "username": "admin",
            "email": "admin@localhost",
            "password_hash": bcrypt.hashpw(b"admin12345", bcrypt.gensalt()).decode("utf-8"),
            "role": "admin",
            "disabled": False,
            "created_at": datetime.now(timezone.utc),
        }
    )
    logger.warning("Created first-run admin user: admin / admin12345. Change this password immediately.")
