from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Host(BaseModel):
    hostname: str
    ip_address: str | None = None
    os_info: str | None = None
    status: Literal["online", "offline"]
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    offline_since: datetime | None = None
    total_events_today: int = 0
    recent_alerts_count: int = 0
