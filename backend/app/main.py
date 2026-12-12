from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api import specs, workspace
from app.infrastructure.security import secret
from app.repositories.access import DB


@asynccontextmanager
async def lifespan(_):
    secret()
    yield


app = FastAPI(title="SpecFlow", version="1.0", lifespan=lifespan)
app.include_router(workspace.router)
app.include_router(specs.router)


@app.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
