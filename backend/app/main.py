from app.api.auth import router as auth_router
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config.settings import settings
from app.config.database import (
    init_database,
    close_database_connections,
)
from app.middleware.auth import EnterpriseAuthContextMiddleware
from app.api.user import router as user_router
from app.api.dashboard import router as dashboard_router
from app.api.organization import router as organization_router
from app.api.department import router as department_router
from app.api.role import router as role_router
from app.api.client import router as client_router
from app.api.project import router as project_router
from app.api.task import router as task_router
from app.api.calendar import router as calendar_router
from app.api.meeting import router as meeting_router
from app.api.analytics import router as analytics_router
from app.api.document import router as document_router
from app.api.ai import router as ai_router
from app.api.workflow import router as workflow_router
from app.api.commerce import router as commerce_router
from app.api.finance import router as finance_router
from app.api.notification import router as notification_router
from app.api.asset import router as asset_router
from app.api.search import router as search_router
from app.api.audit import router as audit_router
from app.api.system_settings import router as settings_router
from app.api.chat import router as chat_router

# Setup structured logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# ==============================================================================
# LIFECYCLE (STARTUP / SHUTDOWN) MANAGEMENT
# ==============================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing BusinessOS AI Enterprise Engine Lifespan...")
    await init_database()
    
    from app.config.database import engine, Base, AsyncSessionFactory
    from app.models.user import User
    from sqlalchemy.future import select
    import subprocess
    import os
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    async with AsyncSessionFactory() as session:
        if not settings.is_production:
            user = (await session.execute(select(User).limit(1))).scalar_one_or_none()
            if not user:
                logger.info("Database empty, running local seeder...")
                try:
                    import sys
                    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    subprocess.run([sys.executable, "seed.py"], cwd=backend_dir, check=True)
                    logger.info("Database seeded successfully.")
                except Exception as e:
                    logger.error(f"Failed to seed database: {e}")

    yield

    logger.info("De-provisioning BusinessOS AI Enterprise Engine Lifespan...")
    await close_database_connections()


# ==============================================================================
# FASTAPI INSTANTIATION
# ==============================================================================
app = FastAPI(
    title=settings.APP_NAME,
    description="Production-grade AI-powered Enterprise Business Operating System.",
    version="1.0.0",
    openapi_url=None if settings.is_production else f"{settings.API_V1_PREFIX}/openapi.json",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    lifespan=lifespan
)

if not settings.is_production:
    @app.get("/test-cors")
    def get_cors():
        return {"cors": settings.CORS_ALLOWED_ORIGINS}


# ==============================================================================
# GLOBAL MIDDLEWARE CONFIGURATIONS
# ==============================================================================
# 1. Early HTTP Request Identity Telemetry & Security Interceptor
app.add_middleware(EnterpriseAuthContextMiddleware)

# 2. Standard Cross-Origin Resource Sharing Rules
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "Accept", "Origin"],
)


# ==============================================================================
# GLOBAL EXCEPTION HANDLERS
# ==============================================================================
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Catches Pydantic parsing flaws and maps them cleanly into the global envelope."""
    logger.error(f"Input Validation Failure: {exc.errors()}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "message": "The request payload failed structural parameter validation requirements.",
            "data": None,
            "errors": jsonable_encoder(exc.errors())
        }
    )


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Interceptors to catch unexpected persistent layer transaction failures."""
    logger.critical(f"Database Critical Failure: {str(exc)}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "message": "A severe storage runtime constraint blocked execution parameters.",
            "data": None,
            "errors": {"database": "An internal transactional boundary fault occurred."}
        }
    )


@app.exception_handler(Exception)
async def universal_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Ultimate catch-all fallback preventing trace leaks to public web layers."""
    logger.error(f"Unhandled Application Runtime Exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "message": "An unexpected error occurred processing your request on our backend matrix.",
            "data": None,
            "errors": {"system": "Internal platform error."}
        }
    )

# ==============================================================================
# ROUTER BINDINGS
# ==============================================================================
app.include_router(
    auth_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    user_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    dashboard_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    organization_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    department_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    role_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    client_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    project_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    task_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    calendar_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    meeting_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    analytics_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    document_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    ai_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    workflow_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    commerce_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    finance_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    notification_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    asset_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    search_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    audit_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    settings_router,
    prefix=settings.API_V1_PREFIX
)

app.include_router(
    chat_router,
    prefix=settings.API_V1_PREFIX
)

import time
from fastapi import Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from app.config.database import AsyncSessionFactory
from app.dependencies.auth import get_current_active_user
from app.models.user import User
from app.services.cache_service import cache_store
from app.services.metrics_service import metrics_registry

START_TIME = time.time()


async def _probe_dependencies() -> tuple[str, str]:
    db_status = "disconnected"
    try:
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as exc:
        logger.error(f"Healthcheck database probe failed: {exc}")
    cache_status = await cache_store.ping()
    return db_status, cache_status


@app.get("/health", tags=["System"], status_code=status.HTTP_200_OK)
async def health_check() -> JSONResponse:
    """Liveness & readiness probe verifying live DB and cache connectivity."""
    uptime_seconds = int(time.time() - START_TIME)
    db_status, cache_status = await _probe_dependencies()
    ai_status = "configured" if any([
        settings.OPENAI_API_KEY,
        settings.GEMINI_API_KEY,
        settings.GROQ_API_KEY,
        settings.ANTHROPIC_API_KEY,
    ]) else "local-fallback"

    healthy = db_status == "connected"
    return JSONResponse(
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "success": healthy,
            "message": "BusinessOS AI Core Router is fully operational." if healthy else "Database connectivity check failed.",
            "data": {
                "status": "HEALTHY" if healthy else "DEGRADED",
                "database": db_status,
                "ai": ai_status,
                "cache": cache_status,
                "uptime": uptime_seconds,
            },
            "errors": None if healthy else {"database": "unreachable"},
        },
    )


@app.get("/metrics", tags=["System"], include_in_schema=False)
async def prometheus_metrics() -> PlainTextResponse:
    """Expose Prometheus-compatible operational metrics."""
    db_status, cache_status = await _probe_dependencies()
    body = metrics_registry.render_prometheus(
        db_up=1 if db_status == "connected" else 0,
        cache_mode=cache_status,
    )
    return PlainTextResponse(content=body, media_type="text/plain; version=0.0.4; charset=utf-8")


@app.get(f"{settings.API_V1_PREFIX}/metrics/summary", tags=["System"])
async def metrics_summary(
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Structured telemetry snapshot for the System Diagnostics dashboard."""
    db_status, cache_status = await _probe_dependencies()
    return {
        "success": True,
        "data": metrics_registry.get_summary(db_status=db_status, cache_status=cache_status),
        "errors": None,
    }