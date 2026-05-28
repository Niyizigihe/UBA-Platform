from typing import Any

from core.event_translator import translate_event


def enrich_log(raw_es_doc: dict[str, Any]) -> dict[str, Any]:
    event = translate_event(raw_es_doc)
    raw = event["raw"]
    raw.setdefault("uba", {})
    raw["uba"]["description"] = event["description"]
    raw["uba"]["activity_type"] = event["event_type"]
    raw["uba"]["severity"] = event["severity"]
    return event
