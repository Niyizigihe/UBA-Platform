from typing import Annotated

from elasticsearch import AsyncElasticsearch
from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from config import get_settings
from core.detection_filters import build_detection_must_not, get_cached_settings, should_hide_event
from core.event_translator import translate_event
from dependencies import get_es, get_mongo

router = APIRouter(prefix="/api/auth", tags=["auth-activity"])


@router.get("/sessions")
async def sessions(
    es: Annotated[AsyncElasticsearch, Depends(get_es)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
    size: int = 500,
) -> list[dict]:
    settings = await get_cached_settings(mongo)
    response = await es.search(
        index=get_settings().es_index_pattern,
        query={"bool": {"filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}, {"terms": {"winlog.event_id": [4624, 4634, 4647, 4625, 4672, 4740]}}], "must_not": build_detection_must_not(settings)}},
        size=size,
        sort=[{"@timestamp": {"order": "asc"}}],
    )
    return [event for hit in response["hits"]["hits"] if (event := translate_event(hit)) is not None and not should_hide_event(event, settings)]
