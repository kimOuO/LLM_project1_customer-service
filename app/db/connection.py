"""SQLAlchemy engine + helpers for MySQL access."""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import Row

from app.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(
        get_settings().mysql.url,
        pool_pre_ping=True,
        pool_recycle=3600,
        future=True,
    )


@contextmanager
def get_connection() -> Iterator[Any]:
    engine = get_engine()
    with engine.begin() as conn:
        yield conn


def fetch_one(sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    with get_connection() as conn:
        result = conn.execute(text(sql), params or {})
        row: Row | None = result.mappings().first()
        return dict(row) if row else None


def fetch_all(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(r) for r in result.mappings().all()]


def execute(sql: str, params: dict[str, Any] | None = None) -> int:
    """Run INSERT/UPDATE/DELETE; returns affected rowcount."""
    with get_connection() as conn:
        result = conn.execute(text(sql), params or {})
        return result.rowcount or 0


def execute_returning_id(sql: str, params: dict[str, Any] | None = None) -> int:
    """Run INSERT and return lastrowid (MySQL auto_increment)."""
    with get_connection() as conn:
        result = conn.execute(text(sql), params or {})
        return int(result.lastrowid or 0)
