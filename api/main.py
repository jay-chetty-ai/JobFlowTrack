"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from db.models import Base
from db.database import get_engine
from api.routes import jobs, resumes, scoring, emails, analytics, drafts, contacts


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create database tables on startup."""
    Base.metadata.create_all(bind=get_engine())
    yield


app = FastAPI(
    title="JobHawk API",
    description="Intelligent Job Application Tracker",
    version="0.1.0",
    lifespan=lifespan,
)

# Register routers
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(resumes.router, prefix="/api/v1")
app.include_router(scoring.router, prefix="/api/v1")
app.include_router(emails.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(drafts.router, prefix="/api/v1")
app.include_router(contacts.router, prefix="/api/v1")


@app.get("/health")
def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "version": "0.1.0"}


@app.get("/")
def root() -> dict:
    """Root endpoint."""
    return {
        "app": "JobHawk",
        "version": "0.1.0",
        "docs": "/docs",
    }
