
import os

import pytest_asyncio
from dotenv import load_dotenv
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
)

from app.config import settings
from app.main import app
from app.database import get_db


# Load test environment variables
load_dotenv(".env.test")

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL must point to a dedicated test database"
    )

# The tests delete all data, so refuse to touch the application database.
if (
    make_url(TEST_DATABASE_URL).database
    == make_url(settings.DATABASE_URL).database
):
    raise RuntimeError(
        "TEST_DATABASE_URL must not use the application database"
    )

# Create a separate engine for testing.
# Never use the normal development or production database here.
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
)

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    expire_on_commit=False,
    autoflush=False,
)


# Clean test data between tests.
# Add more tables here as your test coverage expands.
async def clean_test_database():
    async with test_engine.begin() as connection:
        await connection.execute(
            text("""
                TRUNCATE TABLE
                    auth_security_events,
                    users
                RESTART IDENTITY CASCADE
            """)
        )


@pytest_asyncio.fixture
async def db_session():

    # Start each test with a clean database.
    await clean_test_database()

    async with TestingSessionLocal() as session:
        yield session

    # Clean up after the test, even if its assertions fail.
    await clean_test_database()


@pytest_asyncio.fixture
async def client(db_session):

    # Like in production, every request gets its own session.
    async def override_get_db():
        async with TestingSessionLocal() as session:
            yield session

    # Preserve the previous application state.
    previous_redis = getattr(app.state, "redis", None)

    class FakeRedis:

        def __init__(self):
            self.counts = {}

        async def eval(self, script, numkeys, key, window):
            self.counts[key] = self.counts.get(key, 0) + 1
            return self.counts[key]

    app.dependency_overrides[get_db] = override_get_db
    app.state.redis = FakeRedis()

    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_db, None)

        if previous_redis is None:
            if hasattr(app.state, "redis"):
                delattr(app.state, "redis")
        else:
            app.state.redis = previous_redis


@pytest_asyncio.fixture(scope="session", autouse=True)
async def dispose_test_engine():
    yield
    await test_engine.dispose()
