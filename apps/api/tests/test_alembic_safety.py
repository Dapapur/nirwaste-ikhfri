import os

import pytest
from alembic.autogenerate import produce_migrations
from alembic.migration import MigrationContext
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, text

from api.migration_safety import include_object
from api.models import Base


def test_autogenerate_excludes_only_reflected_public_probe() -> None:
    probe = Table("nw002_probe", MetaData(), Column("value", Integer), schema="public")
    unexpected = Table(
        "unmanaged_table", MetaData(), Column("value", Integer), schema="public"
    )
    other_schema_probe = Table(
        "nw002_probe", MetaData(), Column("value", Integer), schema="other"
    )

    assert include_object(probe, "nw002_probe", "table", True, None) is False
    assert include_object(unexpected, "unmanaged_table", "table", True, None) is True
    assert include_object(other_schema_probe, "nw002_probe", "table", True, None)
    assert include_object(probe, "nw002_probe", "table", False, None)
    assert include_object(probe, "nw002_probe", "table", True, probe)


@pytest.mark.skipif(
    not os.environ.get("NW016R_MIGRATION_TEST_DATABASE_URL"),
    reason="requires an explicitly isolated PostgreSQL database",
)
def test_postgres_autogenerate_preserves_probe_and_detects_real_drift() -> None:
    database_url = os.environ["NW016R_MIGRATION_TEST_DATABASE_URL"]
    migration_engine = create_engine(database_url, connect_args={"connect_timeout": 2})
    try:
        with migration_engine.begin() as connection:
            database_name = connection.scalar(text("SELECT current_database()"))
            assert database_name.startswith("nirwaste_nw016r_"), database_name
            connection.exec_driver_sql(
                "CREATE TABLE IF NOT EXISTS public.nw002_probe "
                "(value integer PRIMARY KEY)"
            )
            connection.execute(
                text(
                    "INSERT INTO public.nw002_probe(value) VALUES (16017) "
                    "ON CONFLICT DO NOTHING"
                )
            )
            connection.exec_driver_sql(
                "CREATE TABLE IF NOT EXISTS public.nw016r_unmanaged_sentinel "
                "(id integer PRIMARY KEY)"
            )
            context = MigrationContext.configure(
                connection,
                opts={
                    "target_metadata": Base.metadata,
                    "include_object": include_object,
                },
            )
            candidate = produce_migrations(context, Base.metadata)
            assert candidate.upgrade_ops is not None
            removed = [
                operation[1].name
                for operation in candidate.upgrade_ops.as_diffs()
                if operation[0] == "remove_table"
            ]
            assert "nw002_probe" not in removed
            assert "nw016r_unmanaged_sentinel" in removed

            metadata = MetaData()
            for table in Base.metadata.sorted_tables:
                table.to_metadata(metadata)
            Table(
                "nw016r_expected_application_table",
                metadata,
                Column("id", Integer, primary_key=True),
            )
            context = MigrationContext.configure(
                connection,
                opts={"target_metadata": metadata, "include_object": include_object},
            )
            candidate = produce_migrations(context, metadata)
            assert candidate.upgrade_ops is not None
            added = [
                operation[1].name
                for operation in candidate.upgrade_ops.as_diffs()
                if operation[0] == "add_table"
            ]
            assert "nw016r_expected_application_table" in added
            assert (
                connection.scalar(
                    text("SELECT value FROM public.nw002_probe WHERE value = 16017")
                )
                == 16017
            )
    finally:
        migration_engine.dispose()
