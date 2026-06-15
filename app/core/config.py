from typing import List
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    PROJECT_NAME: str = Field(default="多式联运综合物流调度与通关协同平台")
    API_V1_PREFIX: str = Field(default="/api/v1")
    DEBUG: bool = Field(default=True)

    DATABASE_URL: str = Field(default="postgresql+asyncpg://postgres:password@localhost:5432/logistics_db")
    DATABASE_SYNC_URL: str = Field(default="postgresql://postgres:password@localhost:5432/logistics_db")
    REDIS_URL: str = Field(default="redis://localhost:6379/0")

    SECRET_KEY: str = Field(default="change-this-secret-key-in-production")
    ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440)

    CELERY_BROKER_URL: str = Field(default="redis://localhost:6379/1")
    CELERY_RESULT_BACKEND: str = Field(default="redis://localhost:6379/2")

    BACKEND_CORS_ORIGINS: List[str] = Field(default=["*"])

    MAX_ORDERS_PER_BATCH: int = Field(default=1000)
    DISPATCH_ENGINE_TIMEOUT: int = Field(default=30)
    CACHE_TTL: int = Field(default=3600)

    REPORT_GENERATION_HOUR: int = Field(default=2)
    REPORT_GENERATION_MINUTE: int = Field(default=0)

    class Config:
        case_sensitive = True
        env_file = ".env"


settings = Settings()
