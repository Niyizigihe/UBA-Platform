from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId
from fastapi.responses import JSONResponse

from core.time_utils import kigali_iso


def to_jsonable_kigali(value: Any) -> Any:
    if isinstance(value, datetime):
        return kigali_iso(value)
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, list):
        return [to_jsonable_kigali(item) for item in value]
    if isinstance(value, tuple):
        return [to_jsonable_kigali(item) for item in value]
    if isinstance(value, dict):
        return {key: to_jsonable_kigali(item) for key, item in value.items()}
    return value


class KigaliJSONResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(to_jsonable_kigali(content))
