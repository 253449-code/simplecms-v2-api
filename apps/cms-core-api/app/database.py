import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


def normalize_database_url(raw_url: str) -> str:
    """Normalize Postgres connection URLs to use psycopg v3 driver."""
    if not raw_url:
        if settings.environment == "production":
            raise RuntimeError(
                "DATABASE_URL is required in production (SQLite is forbidden in production)."
            )
        return "sqlite:///./cms_local_dev.db"

    if settings.environment == "production" and raw_url.startswith("sqlite"):
        raise RuntimeError("SQLite is forbidden when ENVIRONMENT=production.")

    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url[len("postgres://") :]
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
    return raw_url


EFFECTIVE_DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", settings.database_url))

engine_kwargs: dict = {"pool_pre_ping": True}
if EFFECTIVE_DATABASE_URL.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_recycle"] = 300
    engine_kwargs["pool_size"] = 5
    engine_kwargs["max_overflow"] = 10

engine = create_engine(EFFECTIVE_DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
