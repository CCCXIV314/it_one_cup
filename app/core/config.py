from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    POSTGRES_URL: str 
    REDIS_URL: str 
    GRAYLOG_HOST: str
    GRAYLOG_PORT: int
    GRAYLOG_PASSWORD_SECRET: Optional[str] 
    GRAYLOG_ROOT_PASSWORD_SHA2: Optional[str]
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    WORKER_CONCURRENCY: int
    STREAM_BATCH: int
    STREAM_IDLE_TIMEOUT_MS: int
    STREAM_KEY: str = "transactions:stream"
    STREAM_GROUP: str = "transactions:workers"
    STREAM_CONSUMER_PREFIX: str = "consumer"
    webhook_url: Optional[str] = None

    class Config:
        env_file = ".env"

settings = Settings()