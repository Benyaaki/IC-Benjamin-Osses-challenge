import os
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.deps import get_db
from app.main import app
from app.seed import run_seed

TEST_MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017")
TEST_DB_NAME = "trac_challenge_test"


@pytest_asyncio.fixture(scope="function")
async def test_db() -> AsyncGenerator[AsyncDatabase, None]:
    client = AsyncMongoClient(TEST_MONGO_URI)
    db = client[TEST_DB_NAME]

    # Asegura datos sembrados una vez y limpia sesiones entre tests
    existing_docs = await db.documents.count_documents({})
    if existing_docs < 5200:
        await client.drop_database(TEST_DB_NAME)
        await run_seed(db)
    else:
        await db.sessions.delete_many({})

    app.dependency_overrides[get_db] = lambda: db
    try:
        yield db
    finally:
        app.dependency_overrides.clear()
        await client.close()


@pytest_asyncio.fixture(scope="function")
async def api_client(test_db: AsyncDatabase) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
