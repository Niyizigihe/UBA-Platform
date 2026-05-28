from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AlertSeverity = Literal["medium", "high", "critical"]
AlertStatus = Literal["open", "acknowledged", "resolved"]


class Alert(BaseModel):
    alert_id: str
    rule_name: str
    severity: AlertSeverity
    status: AlertStatus = "open"
    affected_user: str | None = None
    affected_host: str | None = None
    triggered_at: datetime
    description: str
    event_ids: list[int] = Field(default_factory=list)
    raw_events: list[dict[str, Any]] = Field(default_factory=list)
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)


class AlertAction(BaseModel):
    note: str | None = None
