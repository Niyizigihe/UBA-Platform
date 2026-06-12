from __future__ import annotations

from datetime import timedelta
import logging
from ipaddress import ip_address
from typing import Any

from elasticsearch import AsyncElasticsearch
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.cache import TTLCache
from core.es_utils import healthy_index_pattern
from core.event_translator import EVENT_TYPE_BY_ID
from core.time_utils import make_aware, parse_utc, utc_now

host_cache = TTLCache()
logger = logging.getLogger("uba.host_tracker")


def _host_fields(raw: dict[str, Any]) -> tuple[str, str | None, str | None]:
    hostname = raw.get("host", {}).get("hostname") or raw.get("host", {}).get("name") or raw.get("agent", {}).get("hostname") or "unknown-host"
    ip_value = raw.get("host", {}).get("ip")
    if isinstance(ip_value, list):
        ip_value = ip_value[0] if ip_value else None
    os_obj = raw.get("host", {}).get("os", {})
    os_info = " ".join(str(os_obj.get(k, "")) for k in ("name", "version", "platform")).strip() or None
    return str(hostname).upper(), ip_value, os_info


def _pick_ip(value: Any) -> str | None:
    values = value if isinstance(value, list) else [value]
    preferred: list[str] = []
    fallback: list[str] = []
    for item in values:
        try:
            addr = ip_address(str(item))
        except ValueError:
            continue
        text = str(addr)
        if addr.version != 4 or addr.is_loopback or addr.is_link_local or text.startswith(("172.28.", "172.16.")):
            continue
        if text.startswith(("192.168.", "10.")):
            preferred.append(text)
        else:
            fallback.append(text)
    return (preferred or fallback or [None])[0]


def _format_mac(value: str) -> str:
    return value.replace("-", ":").upper()


def _host_system_info(raw: dict[str, Any]) -> dict[str, Any]:
    host = raw.get("host", {})
    agent = raw.get("agent", {})
    os_obj = host.get("os", {}) if isinstance(host.get("os"), dict) else {}
    macs = [_format_mac(str(item)) for item in (host.get("mac") or [])]
    ips = [str(item) for item in (host.get("ip") or [])]
    return {
        "hostname": (host.get("hostname") or host.get("name") or agent.get("hostname") or "unknown-host").upper(),
        "host_filter": (host.get("name") or host.get("hostname") or "unknown-host").lower(),
        "host_id": host.get("id"),
        "os_name": os_obj.get("name"),
        "os_version": os_obj.get("version"),
        "os_build": os_obj.get("build"),
        "os_kernel": os_obj.get("kernel"),
        "architecture": host.get("architecture"),
        "mac_addresses": macs,
        "primary_mac": macs[0] if macs else None,
        "ip_addresses": ips,
        "primary_ip": _pick_ip(ips),
        "agent_version": agent.get("version"),
        "agent_id": agent.get("id"),
        "winlogbeat_name": agent.get("name"),
    }


async def update_last_seen(mongo: AsyncIOMotorDatabase, raw_event: dict[str, Any]) -> None:
    hostname, ip_address, os_info = _host_fields(raw_event)
    now = utc_now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    await mongo.hosts.update_one(
        {"hostname": hostname},
        {
            "$setOnInsert": {"first_seen": now},
            "$set": {"last_seen": now, "status": "online", "ip_address": ip_address, "os_info": os_info},
            "$inc": {f"daily_counts.{today_start.date().isoformat()}": 1},
        },
        upsert=True,
    )
    host_cache.clear()


async def refresh_host_statuses(mongo: AsyncIOMotorDatabase, es: AsyncElasticsearch) -> list[dict[str, Any]]:
    """Rebuild host records from live Elasticsearch data, then return status changes."""
    settings = get_settings()
    now = utc_now()
    cutoff = now - timedelta(seconds=settings.host_offline_after_seconds)
    today = now.date().isoformat()
    previous = {doc.get("hostname"): doc async for doc in mongo.hosts.find({})}
    changed: list[dict[str, Any]] = []
    index = await healthy_index_pattern(es, settings.es_index_pattern)
    try:
        response = await es.search(
            index=index,
            size=0,
            query={"range": {"@timestamp": {"gte": "now-24h"}}},
            runtime_mappings={
            "uba_host": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('host.hostname.keyword') && !doc['host.hostname.keyword'].empty) emit(doc['host.hostname.keyword'].value);
                    else if (doc.containsKey('host.name.keyword') && !doc['host.name.keyword'].empty) emit(doc['host.name.keyword'].value);
                    else if (doc.containsKey('winlog.computer_name.keyword') && !doc['winlog.computer_name.keyword'].empty) emit(doc['winlog.computer_name.keyword'].value);
                """,
            }
            ,
            "uba_event_id": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_id') && !doc['winlog.event_id'].empty) emit(doc['winlog.event_id'].value.toString());
                """,
            },
            "uba_subject_user": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.SubjectUserName.keyword') && !doc['winlog.event_data.SubjectUserName.keyword'].empty) emit(doc['winlog.event_data.SubjectUserName.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.TargetUserName.keyword') && !doc['winlog.event_data.TargetUserName.keyword'].empty) emit(doc['winlog.event_data.TargetUserName.keyword'].value);
                    else if (doc.containsKey('winlog.event_data.User.keyword') && !doc['winlog.event_data.User.keyword'].empty) emit(doc['winlog.event_data.User.keyword'].value);
                """,
            },
            "uba_process": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('winlog.event_data.Image.keyword') && !doc['winlog.event_data.Image.keyword'].empty) emit(doc['winlog.event_data.Image.keyword'].value);
                    else if (doc.containsKey('process.executable.keyword') && !doc['process.executable.keyword'].empty) emit(doc['process.executable.keyword'].value);
                """,
            },
        },
            aggs={
                "by_host": {
                    "terms": {"field": "uba_host", "size": 1000, "missing": "unknown-host"},
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "first_seen": {"min": {"field": "@timestamp"}},
                        "events_today": {"filter": {"range": {"@timestamp": {"gte": "now/d"}}}},
                        "event_types": {"terms": {"field": "uba_event_id", "size": 20, "missing": "unknown"}},
                        "top_users": {"terms": {"field": "uba_subject_user", "size": 10, "missing": "unknown"}},
                        "top_processes": {"terms": {"field": "uba_process", "size": 10, "missing": "unknown"}},
                        "latest": {
                            "top_hits": {
                                "size": 1,
                                "sort": [{"@timestamp": {"order": "desc"}}],
                                "_source": {"includes": ["@timestamp", "host", "agent"]},
                            }
                        },
                    },
                }
            },
        )
        response_body = response.body if hasattr(response, "body") else response
    except Exception as exc:
        logger.warning("[HostTracker] Host aggregation query failed, falling back to document scan: %s", exc)
        response_body = {}
    buckets = response_body.get("aggregations", {}).get("by_host", {}).get("buckets", [])
    telemetry_rows = await mongo.browser_history.aggregate([
        {"$match": {"visited_at": {"$gte": now - timedelta(days=30)}}},
        {
            "$group": {
                "_id": "$host",
                "last_seen": {"$max": "$visited_at"},
                "events_today": {
                    "$sum": {
                        "$cond": [
                            {"$gte": ["$visited_at", now.replace(hour=0, minute=0, second=0, microsecond=0)]},
                            1,
                            0,
                        ]
                    }
                },
            }
        },
    ]).to_list(length=1000)
    telemetry_by_host = {
        str(row.get("_id") or "").upper(): {
            "last_seen": make_aware(row.get("last_seen")),
            "events_today": int(row.get("events_today") or 0),
        }
        for row in telemetry_rows
        if row.get("_id")
    }
    if not buckets:
        logger.warning("[HostTracker] No host aggregation buckets returned from ES index=%s keys=%s", index, list(response_body.keys()))
        fallback = await es.search(
            index=index,
            size=1000,
            query={"range": {"@timestamp": {"gte": "now-24h"}}},
            sort=[{"@timestamp": {"order": "desc"}}],
            _source=["@timestamp", "host", "agent", "winlog.event_id", "winlog.event_data.SubjectUserName", "winlog.event_data.TargetUserName", "winlog.event_data.User", "winlog.event_data.Image"],
        )
        grouped: dict[str, dict[str, Any]] = {}
        for hit in fallback.body.get("hits", {}).get("hits", []):
            src = hit.get("_source", {})
            hostname = host_display = (
                src.get("host", {}).get("hostname")
                or src.get("host", {}).get("name")
                or src.get("winlog", {}).get("computer_name")
                or "unknown-host"
            )
            hostname = str(host_display).upper()
            ts = parse_utc(src.get("@timestamp"), now)
            bucket = grouped.setdefault(
                hostname,
                {
                    "key": hostname,
                    "doc_count": 0,
                    "first_seen_dt": ts,
                    "last_seen_dt": ts,
                    "events_today_count": 0,
                    "latest_src": src,
                    "event_types": {},
                    "top_users": {},
                    "top_processes": {},
                },
            )
            bucket["doc_count"] += 1
            if ts < bucket["first_seen_dt"]:
                bucket["first_seen_dt"] = ts
            if ts >= bucket["last_seen_dt"]:
                bucket["last_seen_dt"] = ts
                bucket["latest_src"] = src
            if ts.date() == now.date():
                bucket["events_today_count"] += 1
            eid = src.get("winlog", {}).get("event_id")
            if eid not in (None, ""):
                bucket["event_types"][str(eid)] = bucket["event_types"].get(str(eid), 0) + 1
            username = (
                src.get("winlog", {}).get("event_data", {}).get("SubjectUserName")
                or src.get("winlog", {}).get("event_data", {}).get("TargetUserName")
                or src.get("winlog", {}).get("event_data", {}).get("User")
            )
            if username:
                bucket["top_users"][str(username)] = bucket["top_users"].get(str(username), 0) + 1
            image = src.get("winlog", {}).get("event_data", {}).get("Image") or src.get("process", {}).get("executable")
            if image:
                bucket["top_processes"][str(image)] = bucket["top_processes"].get(str(image), 0) + 1
        buckets = [
            {
                "key": bucket["key"],
                "doc_count": bucket["doc_count"],
                "last_seen": {"value_as_string": bucket["last_seen_dt"].isoformat()},
                "first_seen": {"value_as_string": bucket["first_seen_dt"].isoformat()},
                "events_today": {"doc_count": bucket["events_today_count"]},
                "event_types": {"buckets": [{"key": key, "doc_count": value} for key, value in bucket["event_types"].items()]},
                "top_users": {"buckets": [{"key": key, "doc_count": value} for key, value in bucket["top_users"].items()]},
                "top_processes": {"buckets": [{"key": key, "doc_count": value} for key, value in bucket["top_processes"].items()]},
                "latest": {"hits": {"hits": [{"_source": bucket["latest_src"]}]}},
            }
            for bucket in grouped.values()
        ]
        if not buckets and not telemetry_by_host:
            return changed
    logger.info("[HostTracker] Found %s hosts in ES", len(buckets))
    for bucket in buckets:
        latest_hits = bucket.get("latest", {}).get("hits", {}).get("hits", [])
        latest_src = latest_hits[0].get("_source", {}) if latest_hits else {}
        system_info = _host_system_info(latest_src)
        hostname = (bucket.get("key") or system_info.get("hostname") or "unknown-host").upper()
        last_seen = parse_utc(bucket["last_seen"].get("value_as_string") or latest_src.get("@timestamp"), now)
        first_seen = parse_utc(bucket["first_seen"].get("value_as_string"), last_seen)
        telemetry = telemetry_by_host.get(hostname, {})
        telemetry_last_seen = telemetry.get("last_seen")
        if telemetry_last_seen and (not last_seen or telemetry_last_seen > last_seen):
            last_seen = telemetry_last_seen
        is_online = bool(last_seen and last_seen >= cutoff)
        status = "online" if is_online else "offline"
        events_today = int(bucket.get("events_today", {}).get("doc_count", bucket.get("doc_count", 0))) + int(telemetry.get("events_today") or 0)
        event_breakdown = [
            {"event_id": b["key"], "event_type": EVENT_TYPE_BY_ID.get(int(b["key"]), "Other") if str(b["key"]).isdigit() else "Other", "count": b["doc_count"]}
            for b in bucket.get("event_types", {}).get("buckets", [])
        ]
        top_users = [{"username": b["key"], "count": b["doc_count"]} for b in bucket.get("top_users", {}).get("buckets", []) if b.get("key") not in (None, "unknown")]
        top_processes = [{"process": str(b["key"]).split("\\")[-1], "count": b["doc_count"]} for b in bucket.get("top_processes", {}).get("buckets", []) if b.get("key") not in (None, "unknown")]
        open_alerts_count = await mongo.alerts.count_documents({"affected_host": hostname, "status": "open"})
        update_data = {
            "hostname": hostname,
            "hostname_lower": hostname.lower(),
            "status": status,
            "last_seen": last_seen,
            "first_seen": first_seen,
            "offline_since": None if is_online else last_seen,
            "events_today": events_today,
            f"daily_counts.{today}": events_today,
            "open_alerts_count": open_alerts_count,
            "recent_alerts_count": open_alerts_count,
            "top_event_types_today": event_breakdown,
            "top_users_today": top_users,
            "top_processes_today": top_processes,
            "updated_at": now,
            "ip_address": system_info.get("primary_ip"),
            "primary_ip": system_info.get("primary_ip"),
            "ip_addresses": system_info.get("ip_addresses", []),
            "primary_mac": system_info.get("primary_mac"),
            "mac_addresses": system_info.get("mac_addresses", []),
            "host_id": system_info.get("host_id"),
            "os_name": system_info.get("os_name"),
            "os_version": system_info.get("os_version"),
            "os_build": system_info.get("os_build"),
            "os_kernel": system_info.get("os_kernel"),
            "architecture": system_info.get("architecture"),
            "agent_version": system_info.get("agent_version"),
            "agent_id": system_info.get("agent_id"),
            "winlogbeat_name": system_info.get("winlogbeat_name"),
        }
        old_status = previous.get(hostname, {}).get("status")
        logger.info("[HostTracker] %s: last_seen=%s events_today=%s online=%s", hostname, last_seen, events_today, is_online)
        await mongo.hosts.update_one(
            {"hostname": hostname},
            {"$setOnInsert": {"status_timeline": []}, "$set": update_data},
            upsert=True,
        )
        if old_status and old_status != status:
            changed_doc = {**previous.get(hostname, {}), **update_data}
            changed.append(_public_host(changed_doc))
        telemetry_by_host.pop(hostname, None)

    for hostname, telemetry in telemetry_by_host.items():
        last_seen = make_aware(telemetry.get("last_seen")) or now
        status = "online" if last_seen >= cutoff else "offline"
        previous_host = previous.get(hostname, {})
        open_alerts_count = await mongo.alerts.count_documents({"affected_host": hostname, "status": "open"})
        update_data = {
            "hostname": hostname,
            "hostname_lower": hostname.lower(),
            "status": status,
            "last_seen": last_seen,
            "first_seen": previous_host.get("first_seen") or last_seen,
            "offline_since": None if status == "online" else last_seen,
            "events_today": int(telemetry.get("events_today") or 0),
            f"daily_counts.{today}": int(telemetry.get("events_today") or 0),
            "open_alerts_count": open_alerts_count,
            "recent_alerts_count": open_alerts_count,
            "top_event_types_today": previous_host.get("top_event_types_today", []),
            "top_users_today": previous_host.get("top_users_today", []),
            "top_processes_today": previous_host.get("top_processes_today", []),
            "updated_at": now,
        }
        await mongo.hosts.update_one(
            {"hostname": hostname},
            {"$setOnInsert": {"status_timeline": []}, "$set": update_data},
            upsert=True,
        )
        if previous_host.get("status") and previous_host.get("status") != status:
            changed.append(_public_host({**previous_host, **update_data}))
        logger.info("[HostTracker] %s: browser-history fallback last_seen=%s events_today=%s online=%s", hostname, last_seen, update_data["events_today"], status == "online")

    # Hosts not seen in the last 24h should not disappear; mark them offline from their last known event.
    seen = {str(bucket.get("key", "")).upper() for bucket in buckets}
    for hostname, host in previous.items():
        if not hostname:
            continue
        normalized = str(hostname).upper()
        if normalized in seen and hostname != normalized:
            await mongo.hosts.delete_one({"_id": host["_id"]})
            continue
        if hostname in seen:
            continue
        last_seen = make_aware(host.get("last_seen"))
        status = "online" if last_seen and last_seen >= cutoff else "offline"
        update = {"status": status, "offline_since": None if status == "online" else last_seen, "updated_at": now}
        await mongo.hosts.update_one({"hostname": hostname}, {"$set": update})
        if host.get("status") != status:
            host.update(update)
            changed.append(_public_host(host))
    logger.info("[HostTracker] Updated %s host records", len(buckets))
    host_cache.clear()
    return changed


async def sync_hosts_from_elasticsearch(es: AsyncElasticsearch, mongo: AsyncIOMotorDatabase) -> None:
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    response = await es.search(
        index=index,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}},
        size=0,
        aggs={
            "hosts": {
                "terms": {"field": "host.hostname", "size": 1000, "missing": "unknown-host"},
                "aggs": {
                    "first_seen": {"min": {"field": "@timestamp"}},
                    "last_seen": {"max": {"field": "@timestamp"}},
                    "event_types": {"terms": {"field": "winlog.event_id", "size": 20}},
                    "top_users": {"terms": {"field": "winlog.event_data.SubjectUserName", "size": 10}},
                    "top_processes": {"terms": {"field": "winlog.event_data.Image", "size": 10}},
                    "latest": {
                        "top_hits": {
                            "size": 1,
                            "sort": [{"@timestamp": {"order": "desc"}}],
                            "_source": {"includes": ["@timestamp", "host", "agent"]},
                        }
                    }
                },
            }
        },
    )
    now = utc_now()
    today = now.date().isoformat()
    buckets = response.body.get("aggregations", {}).get("hosts", {}).get("buckets", [])
    logger.info("[HostTracker] Found %s hosts in ES", len(buckets))
    for bucket in buckets:
        hit = bucket["latest"]["hits"]["hits"][0]["_source"]
        hostname, ip_address, os_info = _host_fields(hit)
        system_info = _host_system_info(hit)
        hostname = system_info["hostname"] or hostname
        ip_address = _pick_ip(hit.get("host", {}).get("ip")) or ip_address
        timestamp = bucket["last_seen"].get("value_as_string") or hit.get("@timestamp")
        last_seen = parse_utc(timestamp, now)
        first_value = bucket["first_seen"].get("value_as_string")
        first_seen = parse_utc(first_value, last_seen)
        status = "online" if last_seen >= now - timedelta(seconds=get_settings().host_offline_after_seconds) else "offline"
        logger.info("[HostTracker] Host: %s last_seen: %s status: %s", hostname, last_seen, status)
        event_breakdown = [
            {"event_id": b["key"], "event_type": EVENT_TYPE_BY_ID.get(int(b["key"]), "Other") if str(b["key"]).isdigit() else "Other", "count": b["doc_count"]}
            for b in bucket["event_types"]["buckets"]
        ]
        top_users = [{"username": b["key"], "count": b["doc_count"]} for b in bucket["top_users"]["buckets"]]
        top_processes = [{"process": b["key"].split("\\")[-1], "count": b["doc_count"]} for b in bucket["top_processes"]["buckets"]]
        open_alerts_count = await mongo.alerts.count_documents({"affected_host": hostname, "status": "open"})
        await mongo.hosts.update_one(
            {"hostname": hostname},
            {
                "$setOnInsert": {"first_seen": first_seen, "status_timeline": []},
                "$set": {
                    "last_seen": last_seen,
                    "status": status,
                    "ip_address": ip_address,
                    "primary_ip": system_info["primary_ip"] or ip_address,
                    "ip_addresses": system_info["ip_addresses"],
                    "primary_mac": system_info["primary_mac"],
                    "mac_addresses": system_info["mac_addresses"],
                    "host_id": system_info["host_id"],
                    "os_name": system_info["os_name"],
                    "os_version": system_info["os_version"],
                    "os_build": system_info["os_build"],
                    "os_kernel": system_info["os_kernel"],
                    "architecture": system_info["architecture"],
                    "agent_version": system_info["agent_version"],
                    "agent_id": system_info["agent_id"],
                    "winlogbeat_name": system_info["winlogbeat_name"],
                    "os_info": os_info,
                    f"daily_counts.{today}": bucket["doc_count"],
                    "offline_since": None if status == "online" else last_seen,
                    "top_event_types_today": event_breakdown,
                    "top_users_today": top_users,
                    "top_processes_today": top_processes,
                    "open_alerts_count": open_alerts_count,
                },
            },
            upsert=True,
        )
    host_cache.clear()


def _public_host(host: dict[str, Any]) -> dict[str, Any]:
    today = utc_now().date().isoformat()
    last_seen = make_aware(host.get("last_seen"))
    cutoff = utc_now() - timedelta(seconds=get_settings().host_offline_after_seconds)
    status = "online" if last_seen and last_seen >= cutoff else "offline"
    offline_since = None if status == "online" else (host.get("offline_since") or last_seen)
    return {
        "hostname": host.get("hostname"),
        "ip_address": host.get("ip_address"),
        "primary_ip": host.get("primary_ip", host.get("ip_address")),
        "ip_addresses": host.get("ip_addresses", []),
        "primary_mac": host.get("primary_mac"),
        "mac_addresses": host.get("mac_addresses", []),
        "host_id": host.get("host_id"),
        "os_name": host.get("os_name"),
        "os_version": host.get("os_version"),
        "os_build": host.get("os_build"),
        "os_kernel": host.get("os_kernel"),
        "architecture": host.get("architecture"),
        "agent_version": host.get("agent_version"),
        "agent_id": host.get("agent_id"),
        "winlogbeat_name": host.get("winlogbeat_name"),
        "os_info": host.get("os_info"),
        "status": status,
        "first_seen": host.get("first_seen"),
        "last_seen": last_seen,
        "offline_since": offline_since,
        "total_events_today": host.get("events_today", host.get("daily_counts", {}).get(today, 0)),
        "event_count_today": host.get("events_today", host.get("daily_counts", {}).get(today, 0)),
        "recent_alerts_count": host.get("open_alerts_count", host.get("recent_alerts_count", 0)),
        "open_alerts_count": host.get("open_alerts_count", 0),
        "top_event_types_today": host.get("top_event_types_today", []),
        "top_users_today": host.get("top_users_today", []),
        "top_processes_today": host.get("top_processes_today", []),
        "status_timeline": host.get("status_timeline", []),
    }


async def get_all_hosts(mongo: AsyncIOMotorDatabase) -> list[dict[str, Any]]:
    cached = host_cache.get("all", 30)
    if cached is not None:
        return cached
    hosts = [_public_host(host) async for host in mongo.hosts.find({}).sort("hostname", 1)]
    return host_cache.set("all", hosts)


async def get_host_status(mongo: AsyncIOMotorDatabase, hostname: str) -> dict[str, Any] | None:
    host = await mongo.hosts.find_one({"hostname": hostname})
    return _public_host(host) if host else None


async def latest_host_presence(es: AsyncElasticsearch) -> dict[str, dict[str, Any]]:
    now = utc_now()
    index = await healthy_index_pattern(es, get_settings().es_index_pattern)
    try:
        response = await es.search(
            index=index,
            size=0,
            query={"range": {"@timestamp": {"gte": "now-24h"}}},
            runtime_mappings={
            "uba_host": {
                "type": "keyword",
                "script": """
                    if (doc.containsKey('host.hostname.keyword') && !doc['host.hostname.keyword'].empty) emit(doc['host.hostname.keyword'].value);
                    else if (doc.containsKey('host.name.keyword') && !doc['host.name.keyword'].empty) emit(doc['host.name.keyword'].value);
                    else if (doc.containsKey('winlog.computer_name.keyword') && !doc['winlog.computer_name.keyword'].empty) emit(doc['winlog.computer_name.keyword'].value);
                """,
            }
        },
            aggs={
                "hosts": {
                    "terms": {"field": "uba_host", "size": 1000, "missing": "unknown-host"},
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "events_today": {"filter": {"range": {"@timestamp": {"gte": "now/d"}}}},
                    },
                }
            },
        )
        body = response.body if hasattr(response, "body") else response
    except Exception as exc:
        logger.warning("[HostTracker] latest_host_presence aggregation failed, using fallback scan: %s", exc)
        body = {}
    buckets = body.get("aggregations", {}).get("hosts", {}).get("buckets", [])
    if not buckets:
        fallback = await es.search(
            index=index,
            size=1000,
            query={"range": {"@timestamp": {"gte": "now-24h"}}},
            sort=[{"@timestamp": {"order": "desc"}}],
            _source=["@timestamp", "host", "winlog.computer_name"],
        )
        presence: dict[str, dict[str, Any]] = {}
        for hit in fallback.body.get("hits", {}).get("hits", []):
            src = hit.get("_source", {})
            hostname = (
                src.get("host", {}).get("hostname")
                or src.get("host", {}).get("name")
                or src.get("winlog", {}).get("computer_name")
                or "unknown-host"
            )
            hostname = str(hostname).upper()
            ts = parse_utc(src.get("@timestamp"), now)
            row = presence.setdefault(hostname, {"last_seen": ts, "events_today": 0})
            if ts > row["last_seen"]:
                row["last_seen"] = ts
            if ts.date() == now.date():
                row["events_today"] += 1
        return presence
    return {
        str(bucket.get("key") or "").upper(): {
            "last_seen": parse_utc(bucket.get("last_seen", {}).get("value_as_string"), now),
            "events_today": int(bucket.get("events_today", {}).get("doc_count", 0)),
        }
        for bucket in buckets
        if bucket.get("key")
    }
