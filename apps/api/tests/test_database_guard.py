import pytest
from database_guard import (
    database_identity,
    development_database_url,
    require_engine_identity,
    require_isolated_test_url,
)


def test_missing_test_database_url_fails_closed() -> None:
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL"):
        require_isolated_test_url(None, "postgresql+psycopg://placeholder")


def test_missing_development_database_url_fails_closed() -> None:
    with pytest.raises(RuntimeError, match="development DATABASE_URL"):
        require_isolated_test_url("postgresql+psycopg://placeholder", None)


def test_development_database_is_rejected_before_mutation() -> None:
    development_url = development_database_url()
    assert development_url is not None
    with pytest.raises(RuntimeError, match="may not target the development database"):
        require_isolated_test_url(development_url, development_url)


def test_application_engine_must_match_verified_test_target() -> None:
    from api.database import engine

    development_url = development_database_url()
    assert development_url is not None
    with pytest.raises(RuntimeError, match="does not match test target"):
        require_engine_identity(engine, database_identity(development_url))
