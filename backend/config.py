from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    es_host: str = Field(default="http://192.168.66.196:9200", alias="ES_HOST")
    es_user: str = Field(default="elastic", alias="ES_USER")
    es_password: str = Field(default="your_password_here", alias="ES_PASSWORD")
    es_index_pattern: str = Field(default="winlogbeat-*", alias="ES_INDEX_PATTERN")

    mongo_uri: str = Field(default="mongodb://localhost:27017", alias="MONGO_URI")
    mongo_db: str = Field(default="uba_platform", alias="MONGO_DB")

    secret_key: str = Field(default="change-me-in-production", alias="SECRET_KEY")
    allowed_origins: str = Field(default="http://localhost:5173,http://localhost:3000", alias="ALLOWED_ORIGINS")

    ws_broadcast_interval_seconds: int = Field(default=3, alias="WS_BROADCAST_INTERVAL_SECONDS")
    log_retention_days: int = Field(default=90, alias="LOG_RETENTION_DAYS")
    cache_ttl_seconds: int = Field(default=10, alias="CACHE_TTL_SECONDS")
    host_offline_after_seconds: int = Field(default=600, alias="HOST_OFFLINE_AFTER_SECONDS")
    agent_api_token: str = Field(default="", alias="AGENT_API_TOKEN")

    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
