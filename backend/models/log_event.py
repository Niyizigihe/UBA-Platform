from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["info", "low", "medium", "high", "critical"]
EventType = Literal[
    "Authentication", "Process", "File", "Network", "Registry", "USB", "PowerShell", "System", "Threat"
]


class TranslatedLogEvent(BaseModel):
    timestamp: datetime | str
    host: str
    username: str | None = None
    event_id: int
    event_type: EventType | str
    activity_type: str | None = None
    description: str
    severity: Severity
    ip: str | None = None
    process: str | None = None
    file: str | None = None
    path: str | None = None
    domain: str | None = None
    website: str | None = None
    url: str | None = None
    exact_url: str | None = None
    page_title: str | None = None
    url_confidence: str | None = None
    file_action: str | None = None
    folder: str | None = None
    device_name: str | None = None
    device_class: str | None = None
    device_instance_id: str | None = None
    explanation: str | None = None
    hidden_by_default: bool = False
    raw: dict[str, Any] = Field(default_factory=dict)


class LogsResponse(BaseModel):
    total: int
    page: int
    page_size: int
    logs: list[TranslatedLogEvent]
    query_time_ms: int
