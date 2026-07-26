from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import init_db
from app.routers import auth, events, projects


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="timr-api", version="0.1.0", lifespan=lifespan)


@app.get("/healthz")
def healthz():
    """Pinged by the client to validate a backend URL before saving it."""
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(events.router)
