from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.redis import create_redis_client
from app.api.v1.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    app.state.redis = create_redis_client()

    try:
        yield
    finally:
        await app.state.redis.aclose()


app = FastAPI(
    title="SeatLock API",
    version="1.0.0",
    lifespan=lifespan
)

app.include_router(
    api_router,
    prefix="/api/v1"
)