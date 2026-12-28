import asyncio
import os
import tempfile
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url


def _alembic_config(db_url: str) -> Config:
    repo_root = Path(__file__).resolve().parent.parent
    ini_path = repo_root / "alembic.ini"
    assert ini_path.exists(), f"alembic.ini not found at {ini_path}"
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(repo_root / "alembic"))
    # "%" must be doubled in Alembic config values (passwords can contain it)
    cfg.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))
    return cfg


def _run_on_postgres_server(server_url, sql: str) -> None:
    import asyncpg

    async def run():
        conn = await asyncpg.connect(
            user=server_url.username,
            password=server_url.password,
            host=server_url.host,
            port=server_url.port or 5432,
            database=server_url.database,
        )
        try:
            await conn.execute(sql)
        finally:
            await conn.close()

    asyncio.run(run())


def test_alembic_upgrade_head_and_check_no_schema_drift():
    """
    Runs every migration on a new, empty database, then `alembic check` to make
    sure the migrations match the SQLAlchemy models (no schema drift).

    On Postgres a throwaway database is created and dropped again; otherwise a
    temporary SQLite file is used.
    """
    test_db_env = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")

    if test_db_env and "postgres" in test_db_env:
        server_url = make_url(test_db_env)
        temp_name = f"mend_alembic_{uuid.uuid4().hex[:8]}"
        _run_on_postgres_server(server_url, f'CREATE DATABASE "{temp_name}"')
        try:
            db_url = server_url.set(
                drivername="postgresql+asyncpg", database=temp_name
            ).render_as_string(hide_password=False)
            cfg = _alembic_config(db_url)
            command.upgrade(cfg, "head")
            command.check(cfg)  # raises if the models and migrations differ
        finally:
            _run_on_postgres_server(
                server_url, f'DROP DATABASE IF EXISTS "{temp_name}" WITH (FORCE)'
            )
    else:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            cfg = _alembic_config(f"sqlite+aiosqlite:///{tmp_path}")
            command.upgrade(cfg, "head")
            command.check(cfg)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
