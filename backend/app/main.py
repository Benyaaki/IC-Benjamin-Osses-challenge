from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import close_client, ensure_indexes, get_database
from app.routers import auth, documents


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = get_database()
    await ensure_indexes(db)
    yield
    await close_client()


app = FastAPI(
    title="Trac Document Compliance API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
