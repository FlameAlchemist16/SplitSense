"""Lightweight SQLite upgrades for existing splitsense.db (no Alembic)."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def _sqlite_columns(engine: Engine, table: str) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {row[1] for row in rows}


def _add_column_if_missing(engine: Engine, table: str, column: str, ddl: str) -> None:
    if column in _sqlite_columns(engine, table):
        return
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def upgrade_schema(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "groups" in tables:
        _add_column_if_missing(engine, "groups", "guild_id", "guild_id VARCHAR")

    if "bills" in tables:
        _add_column_if_missing(engine, "bills", "guild_id", "guild_id VARCHAR")
        _add_column_if_missing(engine, "bills", "channel_id", "channel_id VARCHAR")
        _add_column_if_missing(engine, "bills", "discord_message_id", "discord_message_id VARCHAR")
        _add_column_if_missing(engine, "bills", "notes", "notes TEXT")
        _add_column_if_missing(engine, "bills", "paid_by_id", "paid_by_id INTEGER")
        cols = _sqlite_columns(engine, "bills")
        if "paid_by_id" in cols and "people" in tables:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE bills SET paid_by_id = (SELECT MIN(id) FROM people) "
                        "WHERE paid_by_id IS NULL "
                        "AND EXISTS (SELECT 1 FROM people)"
                    )
                )

    if "settlements" in tables:
        _add_column_if_missing(engine, "settlements", "guild_id", "guild_id VARCHAR")
        _add_column_if_missing(engine, "settlements", "channel_id", "channel_id VARCHAR")