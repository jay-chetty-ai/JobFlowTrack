"""Shared test fixtures for JobFlowTrack tests."""

import os
import sys
from collections.abc import Generator
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

# Ensure the project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.models import Base
from db.database import get_db

# Use in-memory SQLite for tests — fast, no file permissions issues
TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(autouse=True)
def setup_database() -> Generator[None, None, None]:
    """Create fresh tables for each test, drop afterward."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provide a transactional database session for tests."""
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI test client with overridden DB dependency."""

    def override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            pass

    # Patch get_engine in BOTH namespaces:
    # - db.database.get_engine (source module)
    # - api.main.get_engine (imported reference used by lifespan)
    with patch("db.database.get_engine", return_value=test_engine), \
         patch("api.main.get_engine", return_value=test_engine):
        from api.main import app
        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app) as c:
            yield c
        app.dependency_overrides.clear()


# --- Reusable test data ---

VALID_JOB_DATA = {
    "company": "Acme Corp",
    "position": "Security Architect",
    "source": "linkedin",
    "date_applied": "2026-01-15",
    "status": "applied",
    "job_url": "https://acme.com/jobs/123",
    "location": "Austin, TX",
    "work_type": "remote",
    "salary_min": 150000,
    "salary_max": 200000,
    "notes": "Great team, good culture",
    "jd_text": "We are looking for a Security Architect...",
    "resume_used": "Security_Architect_v2",
}

MINIMAL_JOB_DATA = {
    "company": "TechCo",
    "position": "Software Engineer",
    "source": "company_website",
    "date_applied": "2026-01-20",
}
