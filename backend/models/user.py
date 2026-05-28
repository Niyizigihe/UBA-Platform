from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["admin", "analyst", "viewer"]


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    email: str | None = None
    password: str = Field(min_length=8)
    role: Role = "viewer"


class UserUpdate(BaseModel):
    email: str | None = None
    password: str | None = Field(default=None, min_length=8)
    role: Role | None = None
    disabled: bool | None = None


class UserPublic(BaseModel):
    id: str
    username: str
    email: str | None = None
    role: Role
    disabled: bool = False
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
