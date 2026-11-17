"""Nền tảng DB: Base, engine và session (SQLAlchemy 2.0, đồng bộ)."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from src.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Dependency FastAPI: một session mỗi request, commit do tầng gọi quyết định."""
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as session:
        yield session
