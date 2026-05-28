from datetime import datetime, timedelta, timezone
from typing import Any


class TTLCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[datetime, Any]] = {}

    def get(self, key: str, ttl_seconds: int) -> Any | None:
        item = self._data.get(key)
        if not item:
            return None
        created, value = item
        if datetime.now(timezone.utc) - created > timedelta(seconds=ttl_seconds):
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> Any:
        self._data[key] = (datetime.now(timezone.utc), value)
        return value

    def clear(self) -> None:
        self._data.clear()
