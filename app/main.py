from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.core.config import settings
from app.core.database import Base, async_engine
from app.core.exceptions import LogisticsException
from app.core.redis_client import init_redis, redis_client
from app.schemas.common import error_response

from app.api.v1.routers import api_router
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.websocket_manager import websocket_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await init_redis()
    await start_scheduler()

    yield

    if redis_client:
        await redis_client.close()
    await stop_scheduler()
    await websocket_manager.close_all()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="多式联运综合物流调度与通关协同平台 - 核心引擎API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(LogisticsException)
async def logistics_exception_handler(request: Request, exc: LogisticsException):
    return JSONResponse(
        status_code=exc.code,
        content=error_response(exc.code, exc.message, exc.data).model_dump(),
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content=error_response(500, f"服务器内部错误: {str(exc)}").model_dump(),
    )


@app.get("/health", tags=["系统"])
async def health_check():
    return {"status": "healthy", "service": settings.PROJECT_NAME}


app.include_router(api_router, prefix=settings.API_V1_PREFIX)
