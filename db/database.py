"""SQLAlchemy engine and session configuration."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

# Lazy initialization — engine/session created on first access
_engine = None
_SessionLocal = None


def _get_database_url() -> str:
    """Get database URL from settings."""
    from config.settings import get_settings
    return get_settings().database_url


def get_engine():
    """Get or create the SQLAlchemy engine (lazy singleton)."""
    global _engine
    if _engine is None:
        url = _get_database_url()
        connect_args = {"check_same_thread": False} if "sqlite" in url else {}
        _engine = create_engine(url, connect_args=connect_args, echo=False)
    return _engine


def get_session_factory():
    """Get or create the session factory (lazy singleton)."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


# Properties for backward compatibility
@property
def engine():
    return get_engine()


@property
def SessionLocal():
    return get_session_factory()


def get_db() -> Generator[Session, None, None]:
    """Yield a database session, ensuring cleanup."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
