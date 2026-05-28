from datetime import datetime, timedelta, timezone
from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends

from config import get_settings
from dependencies import get_es

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def bounded_range(time_from: str | None, time_to: str | None) -> dict:
    return {"range": {"@timestamp": {"gte": time_from or (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(), **({"lte": time_to} if time_to else {})}}}


def keyword_field(field: str) -> str:
    numeric_mapped = {"winlog.event_data.DestinationPort"}
    if field.endswith(".keyword") or field == "@timestamp" or field in numeric_mapped:
        return field
    return f"{field}.keyword"


def host_filter(host: str) -> dict:
    return {"bool": {"should": [{"term": {"host.hostname.keyword": host}}, {"term": {"host.name.keyword": host}}, {"match_phrase": {"host.hostname": host}}, {"match_phrase": {"host.name": host}}], "minimum_should_match": 1}}


@router.get("/histogram")
async def histogram(es: Annotated[AsyncElasticsearch, Depends(get_es)], field: str = "@timestamp", interval: str = "1h", time_from: str | None = None, time_to: str | None = None, host: str | None = None) -> dict:
    filters = [bounded_range(time_from, time_to)]
    if host:
        filters.append(host_filter(host))
    response = await es.search(index=get_settings().es_index_pattern, query={"bool": {"filter": filters}}, size=0, aggs={"items": {"date_histogram": {"field": field, "fixed_interval": interval}}})
    return {"labels": [b["key_as_string"] for b in response["aggregations"]["items"]["buckets"]], "data": [b["doc_count"] for b in response["aggregations"]["items"]["buckets"]]}


@router.get("/terms")
async def terms(es: Annotated[AsyncElasticsearch, Depends(get_es)], field: str, size: int = 20, time_from: str | None = None, time_to: str | None = None, host: str | None = None) -> dict:
    filters = [bounded_range(time_from, time_to)]
    if host:
        filters.append(host_filter(host))
    response = await es.search(index=get_settings().es_index_pattern, query={"bool": {"filter": filters}}, size=0, aggs={"items": {"terms": {"field": keyword_field(field), "size": size, "missing": "unknown"}}})
    return {"labels": [str(b["key"]) for b in response["aggregations"]["items"]["buckets"]], "data": [b["doc_count"] for b in response["aggregations"]["items"]["buckets"]]}


@router.get("/timeline")
async def timeline(es: Annotated[AsyncElasticsearch, Depends(get_es)], interval: str = "1h", time_from: str | None = None, time_to: str | None = None, host: str | None = None) -> dict:
    filters = [bounded_range(time_from, time_to)]
    if host:
        filters.append(host_filter(host))
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": filters}},
        size=0,
        aggs={
            "items": {
                "date_histogram": {"field": "@timestamp", "fixed_interval": interval, "min_doc_count": 0},
                "aggs": {
                    "auth": {"filter": {"terms": {"winlog.event_id": [4624, 4625, 4634, 4647, 4648, 4672, 4740]}}},
                    "process": {"filter": {"terms": {"winlog.event_id": [1, 5, 4688, 4689]}}},
                    "file": {"filter": {"terms": {"winlog.event_id": [11, 23, 4660, 4663]}}},
                    "network": {"filter": {"terms": {"winlog.event_id": [3, 22, 5156]}}},
                    "usb": {"filter": {"term": {"winlog.event_id": 6416}}},
                },
            }
        },
    )
    return {
        "buckets": [
            {
                "time": b["key_as_string"],
                "auth": b["auth"]["doc_count"],
                "process": b["process"]["doc_count"],
                "file": b["file"]["doc_count"],
                "network": b["network"]["doc_count"],
                "usb": b["usb"]["doc_count"],
            }
            for b in response["aggregations"]["items"]["buckets"]
        ]
    }


@router.get("/fields")
async def fields(es: Annotated[AsyncElasticsearch, Depends(get_es)], time_from: str | None = None, time_to: str | None = None) -> dict:
    field_defs = [
        ("host.hostname", "Host"),
        ("winlog.event_id", "Event ID"),
        ("winlog.event_data.TargetUserName", "Username"),
        ("winlog.event_data.SubjectUserName", "Subject User"),
        ("winlog.event_data.Image", "Process"),
        ("winlog.event_data.QueryName", "DNS Query"),
    ]
    aggs = {f"field_{index}": {"terms": {"field": keyword_field(field), "size": 10, "missing": "unknown"}} for index, (field, _) in enumerate(field_defs)}
    response = await es.search(index=get_settings().es_index_pattern, query={"bool": {"filter": [bounded_range(time_from, time_to)]}}, size=0, aggs=aggs)
    rows = []
    for index, (field, label) in enumerate(field_defs):
        rows.append({
            "field": field,
            "label": label,
            "values": [{"value": str(bucket["key"]), "count": bucket["doc_count"]} for bucket in response["aggregations"][f"field_{index}"]["buckets"]],
        })
    return {"fields": rows}
