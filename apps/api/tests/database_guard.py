"""Fail-closed database identity checks for mutating PostgreSQL tests."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError


@dataclass(frozen=True)
class DatabaseIdentity:
    database: str
    server_address: str | None
    server_port: int
    database_oid: int
    postmaster_started_at: str


def development_database_url() -> str | None:
    configured = os.environ.get("NW016R_DEVELOPMENT_DATABASE_URL")
    if configured:
        return configured
    configured = os.environ.get("DATABASE_URL")
    if configured and configured != os.environ.get("TEST_DATABASE_URL"):
        return configured
    configured = dotenv_values(Path(__file__).resolve().parents[1] / ".env").get(
        "DATABASE_URL"
    )
    return configured if isinstance(configured, str) else None


def database_identity(url: str) -> DatabaseIdentity:
    engine = None
    try:
        engine = create_engine(url, connect_args={"connect_timeout": 2}, pool_size=1)
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT current_database(), inet_server_addr()::text, "
                    "inet_server_port(), "
                    "(SELECT oid FROM pg_database WHERE datname = current_database()), "
                    "pg_postmaster_start_time()::text"
                )
            ).one()
            return DatabaseIdentity(*row)
    except ArgumentError, SQLAlchemyError, ValueError:
        raise RuntimeError("Could not verify PostgreSQL database identity") from None
    finally:
        if engine is not None:
            engine.dispose()


def require_isolated_test_url(
    test_url: str | None, development_url: str | None
) -> tuple[str, DatabaseIdentity]:
    if not test_url or not development_url:
        raise RuntimeError(
            "TEST_DATABASE_URL and the development DATABASE_URL are required"
        )
    try:
        expected_database = make_url(test_url).database
    except ArgumentError, ValueError:
        raise RuntimeError("TEST_DATABASE_URL is invalid") from None
    target = database_identity(test_url)
    development = database_identity(development_url)
    if expected_database != target.database:
        raise RuntimeError("TEST_DATABASE_URL resolved to an unexpected database")
    if target == development:
        raise RuntimeError("Mutating tests may not target the development database")
    return test_url, target


def activate_isolated_test_database() -> DatabaseIdentity:
    test_url, target = require_isolated_test_url(
        os.environ.get("TEST_DATABASE_URL"), development_database_url()
    )
    os.environ["DATABASE_URL"] = test_url
    return target


def require_engine_identity(engine: Engine, expected: DatabaseIdentity) -> None:
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT current_database(), inet_server_addr()::text, "
                "inet_server_port(), "
                "(SELECT oid FROM pg_database WHERE datname = current_database()), "
                "pg_postmaster_start_time()::text"
            )
        ).one()
    if DatabaseIdentity(*row) != expected:
        raise RuntimeError("Application database engine does not match test target")
