from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.config import settings

_client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        _client = AsyncMongoClient(settings.mongo_uri)
    return _client


def get_database() -> AsyncDatabase:
    return get_client()[settings.mongo_db]


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


async def ensure_indexes(db: AsyncDatabase) -> None:
    # Users: lookup rápido por email en login
    await db.users.create_index([("email", ASCENDING)], unique=True)

    # Sessions: lookup por session_id, por usuario, y limpieza automática con TTL
    await db.sessions.create_index([("session_id", ASCENDING)], unique=True)
    await db.sessions.create_index([("user_id", ASCENDING)])
    await db.sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)

    # Subcontractors: id de negocio único y RUT único
    await db.subcontractors.create_index([("id", ASCENDING)], unique=True)
    await db.subcontractors.create_index([("rut", ASCENDING)], unique=True)
    await db.subcontractors.create_index([("name", ASCENDING)])

    # Documents: folio único e índices compuestos para filtros + agregaciones
    await db.documents.create_index([("folio", ASCENDING)], unique=True)
    await db.documents.create_index([("subcontractor_id", ASCENDING), ("status", ASCENDING)])
    await db.documents.create_index([("status", ASCENDING), ("subcontractor_id", ASCENDING)])
    await db.documents.create_index([("due_date", ASCENDING)])
