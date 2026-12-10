from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def create_database_engine() -> Engine | None:
    url = get_settings().supabase_database_url
    if url is None or not url.get_secret_value().strip():
        return None
    return create_engine(url.get_secret_value(), pool_pre_ping=True)


engine = create_database_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False) if engine else None


def get_db() -> Generator[Session, None, None]:
    if SessionLocal is None:
        raise RuntimeError("SUPABASE_DATABASE_URL is not configured")
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
