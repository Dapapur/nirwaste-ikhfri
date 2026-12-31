"""Verify the configured test database before migrations or test writes."""

from database_guard import activate_isolated_test_database, require_engine_identity


def main() -> None:
    identity = activate_isolated_test_database()
    from api.database import engine

    require_engine_identity(engine, identity)
    print(f"Verified isolated PostgreSQL database: {identity.database}")


if __name__ == "__main__":
    main()
