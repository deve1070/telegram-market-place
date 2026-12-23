from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Bring the database schema up to date with the migrations in app/migrations."""
    async with engine.begin() as conn:
        await conn.run_sync(_migrate)


BASELINE = "0001"
_MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def _migrate(connection) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS))
    cfg.attributes["connection"] = connection
    tables = set(inspect(connection).get_table_names())
    if "shops" in tables and "alembic_version" not in tables:
        # created by the version before migrations existed, whose schema is exactly the baseline: record it as such
        command.stamp(cfg, BASELINE)
    command.upgrade(cfg, "head")
