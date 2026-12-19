from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, Base, engine
from app import models
from app.routers.auth import router as auth_router
from app.routers.evaluations import router as evaluations_router
from app.routers.policies import router as policies_router
from app.routers.proposals import router as proposals_router


app = FastAPI(
    title="PolicyPilot API",
    description="AI-assisted compliance review. Not a substitute for legal advice.",
    version="0.1.0",
)


cors_origins = settings.cors_origins_list
allow_all_origins = "*" in cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=not allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected"
    }


# Register API routers
app.include_router(auth_router)
app.include_router(policies_router)
app.include_router(proposals_router)
app.include_router(evaluations_router)
