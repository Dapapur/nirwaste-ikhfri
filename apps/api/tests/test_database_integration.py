import asyncio
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError

from api.database import SessionLocal, engine


def test_transactions_and_session_cleanup() -> None:
    checked_out = 0

    def checkout(*_) -> None:
        nonlocal checked_out
        checked_out += 1

    def checkin(*_) -> None:
        nonlocal checked_out
        checked_out -= 1

    event.listen(engine, "checkout", checkout)
    event.listen(engine, "checkin", checkin)
    committed_value = -(uuid4().int % 1_000_000_000 + 1)
    rolled_back_value = committed_value - 1
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS nw002_probe (value integer PRIMARY KEY)"
                )
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM nw002_probe "
                        "WHERE value IN (:committed, :rolled_back)"
                    ),
                    {"committed": committed_value, "rolled_back": rolled_back_value},
                )
                == 0
            )

        with SessionLocal.begin() as session:
            session.execute(
                text("INSERT INTO nw002_probe VALUES (:value)"),
                {"value": committed_value},
            )

        assert checked_out == 0
        with SessionLocal() as session:
            assert (
                session.scalar(
                    text("SELECT count(*) FROM nw002_probe WHERE value = :value"),
                    {"value": committed_value},
                )
                == 1
            )

        try:
            with SessionLocal.begin() as session:
                session.execute(
                    text("INSERT INTO nw002_probe VALUES (:value)"),
                    {"value": rolled_back_value},
                )
                raise ValueError("force transaction rollback")
        except ValueError:
            pass

        with SessionLocal() as session:
            assert (
                session.scalar(
                    text("SELECT count(*) FROM nw002_probe WHERE value = :value"),
                    {"value": committed_value},
                )
                == 1
            )
            assert (
                session.scalar(
                    text("SELECT count(*) FROM nw002_probe WHERE value = :value"),
                    {"value": rolled_back_value},
                )
                == 0
            )
        assert checked_out == 0
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM nw002_probe WHERE value = :value"),
                {"value": committed_value},
            )
        event.remove(engine, "checkout", checkout)
        event.remove(engine, "checkin", checkin)


def test_readiness_maps_database_connection_failure(monkeypatch) -> None:
    from api import main

    def unavailable() -> None:
        raise OperationalError("SELECT 1", {}, OSError("connection refused"))

    monkeypatch.setattr(main, "check_database", unavailable)

    async def check_endpoints() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            assert (await client.get("/health/ready")).status_code == 503
            assert (await client.get("/health/live")).status_code == 200

    asyncio.run(check_endpoints())
