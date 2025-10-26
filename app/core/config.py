from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    POSTGRES_URL: str
    REDIS_URL: str
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    WORKER_CONCURRENCY: int
    STREAM_BATCH: int
    STREAM_IDLE_TIMEOUT_MS: int
    STREAM_KEY: str = "transactions:stream"
    STREAM_GROUP: str = "transactions:workers"
    STREAM_CONSUMER_PREFIX: str = "consumer"
    # Redis transaction queue settings
    REDIS_MAXLEN: int = 10000  # Максимальная длина очереди
    REDIS_TTL_SECONDS: int = 259200  # TTL 3 дня (3 * 24 * 60 * 60)
    # Logging/metrics backends
    LOKI_BASE_URL: str
    PROM_BASE_URL: str
    # Default limits
    LOGS_DEFAULT_LIMIT: int
    LOGS_MAX_LIMIT: int
    EXPORT_MAX_ROWS: int
    # Polling interval for SSE tail fallback (ms)
    SSE_POLL_INTERVAL_MS: int

    WEB_HOOK_URL: Optional[str] = None
    WEBHOOK_ALERT_URL: Optional[str] = None
    NOTIF_MAX_ATTEMPTS: int = 5
    NOTIF_RETRY_DELAY: int = 60

    class Config:
        env_file = ".env"
        env_file_encoding = 'utf-8'
        extra = "ignore"  # Игнорировать дополнительные поля, которых нет в модели

settings = Settings()