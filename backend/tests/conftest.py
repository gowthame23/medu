import os

# Tests run as APP_ENV=testing: the only mode with the test-only verification-code
# endpoint. Set before the app (and its settings) is imported.
os.environ.setdefault("APP_ENV", "testing")

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool, NullPool

from app.main import app
from app.core.database import get_db
from app.models.base import Base
import app.models as _models  # Ensure all model tables are registered with Base.metadata
from app.models.user import User
from app.core.security import hash_password, create_access_token
import os

# Support real Postgres via DATABASE_URL or TEST_DATABASE_URL, with a temporary SQLite file fallback
TEST_DB_ENV = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
SQLITE_TEST_DB_FILE = None

if TEST_DB_ENV and not TEST_DB_ENV.startswith("sqlite"):
    if TEST_DB_ENV.startswith("postgresql://"):
        TEST_DB_ENV = TEST_DB_ENV.replace("postgresql://", "postgresql+asyncpg://", 1)
    test_async_engine = create_async_engine(
        TEST_DB_ENV, poolclass=NullPool, echo=False, future=True
    )
else:
    # A file database, not shared-cache in-memory: shared-cache conflicts fail at once
    # with "database table is locked" and ignore the busy timeout, which made the
    # concurrent payment test flaky. With a file, a blocked connection waits up to
    # `timeout` seconds for the lock instead of failing.
    import tempfile

    SQLITE_TEST_DB_FILE = os.path.join(
        tempfile.gettempdir(), f"mend_test_{os.getpid()}.db"
    )
    TEST_DATABASE_URL = f"sqlite+aiosqlite:///{SQLITE_TEST_DB_FILE}"
    test_async_engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=NullPool,
        echo=False,
        future=True,
    )

    # SQLite ignores SELECT ... FOR UPDATE. Starting every transaction with
    # BEGIN IMMEDIATE takes the write lock up front (waiting on the timeout above),
    # so concurrent requests run one after another, as row locks make them do on
    # PostgreSQL. The race tests then check the app's own "already paid" /
    # "already used" logic instead of passing on a lock error.
    from sqlalchemy import event

    @event.listens_for(test_async_engine.sync_engine, "connect")
    def _disable_driver_transactions(dbapi_connection, connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(test_async_engine.sync_engine, "begin")
    def _begin_immediate(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")

TestAsyncSessionLocal = async_sessionmaker(
    bind=test_async_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def remove_sqlite_test_db():
    """Delete the temporary SQLite test database when the test session ends."""
    yield
    if SQLITE_TEST_DB_FILE:
        await test_async_engine.dispose()
        for path in (SQLITE_TEST_DB_FILE, SQLITE_TEST_DB_FILE + "-journal"):
            if os.path.exists(path):
                os.remove(path)


@pytest_asyncio.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_test_db():
    from app.core.rate_limit import (
        account_login_limiter,
        login_rate_limiter,
        register_rate_limiter,
        refresh_rate_limiter,
        invitation_accept_rate_limiter,
        verification_rate_limiter,
    )

    login_rate_limiter._requests.clear()
    account_login_limiter._failures.clear()
    register_rate_limiter._requests.clear()
    refresh_rate_limiter._requests.clear()
    invitation_accept_rate_limiter._requests.clear()
    verification_rate_limiter._requests.clear()

    async with test_async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    yield

    async with test_async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_db():
    async with TestAsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def db_session():
    async with TestAsyncSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def create_user_fixture():
    async def _create(
        email: str,
        display_name: str,
        password: str = "SecurePass123!",
        email_verified: bool = True,
    ) -> tuple[User, str]:
        now = datetime.now(timezone.utc)
        async with TestAsyncSessionLocal() as session:
            user = User(
                email=email.lower(),
                password_hash=hash_password(password),
                display_name=display_name,
                is_active=True,
                email_verified_at=now if email_verified else None,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)

            token = create_access_token(str(user.id), user.email)
            return user, token

    return _create
