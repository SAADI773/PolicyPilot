from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import models  # noqa: F401 - register SQLAlchemy models
from app.config import settings
from app.database import engine, get_db
from app.logging_config import REQUEST_ID_HEADER, RequestLoggingMiddleware, configure_logging
from app.migrations import run_migrations
from app.routers.account import router as account_router
from app.routers.auth import router as auth_router
from app.routers.dashboard import router as dashboard_router
from app.routers.evaluations import router as evaluations_router
from app.routers.policies import router as policies_router
from app.routers.proposals import router as proposals_router
from app.routers.rules import router as rules_router
from app.routers.studio import router as studio_router


configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging(settings.log_level)
    run_migrations(engine)
    yield


app = FastAPI(
    title="PolicyPilot API",
    description="AI-assisted compliance review. Not a substitute for legal advice.",
    version="0.2.0",
    lifespan=lifespan,
)

cors_origins = settings.cors_origins_list
allow_all_origins = "*" in cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=not allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER],
)
app.add_middleware(RequestLoggingMiddleware)


@app.get("/")
def root():
    return {
        "name": "PolicyPilot API",
        "version": "0.2.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
        "api_health": "/api/health",
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
    }


def _mount_all_routers(target: FastAPI | APIRouter) -> None:
    target.include_router(auth_router)
    target.include_router(account_router)
    target.include_router(policies_router)
    target.include_router(rules_router)
    target.include_router(proposals_router)
    target.include_router(evaluations_router)
    target.include_router(dashboard_router)
    target.include_router(studio_router)


# Legacy root routes (preserves full compatibility with existing tests/docs)
_mount_all_routers(app)

# Frontend-aligned /api/* routes (matches VITE_API_BASE_URL=/api)
api_router = APIRouter(prefix="/api")


@api_router.get("/health")
def api_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
    }


_mount_all_routers(api_router)
app.include_router(api_router)
