"""FastAPI app. Run as ONE process (the rate limiter lives in memory):

    uvicorn app.main:app

Do not use --workers: two processes would each allow 28 calls a minute on the same key.
"""

import asyncio
import contextlib
import logging
import os

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import repository
from app.db import init_db, make_engine, make_session_factory
from app.poller import run_poller
from app.settings import load_settings
from app.tenants import TenantClients

logger = logging.getLogger(__name__)


def check_single_process():
    if int(os.getenv("WEB_CONCURRENCY", "1")) > 1:
        raise RuntimeError("Run ONE server process: the TMS rate limiter is in memory (WEB_CONCURRENCY > 1)")


@contextlib.asynccontextmanager
async def lifespan(app):
    check_single_process()
    settings = app.state.settings if hasattr(app.state, "settings") else load_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    session_factory = make_session_factory(engine)
    clients = TenantClients(settings.tms_base_url)

    if settings.tms_api_key:  # the default tenant, from our own .env
        with session_factory() as session:
            repository.get_or_create_tenant(session, settings.tms_api_key)

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.clients = clients

    poller = asyncio.create_task(run_poller(session_factory, clients, settings)) if settings.poll_enabled else None
    yield
    if poller:
        poller.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poller
    await clients.close_all()
    engine.dispose()


app = FastAPI(title="NDR Rescue", lifespan=lifespan)


@app.get("/health")
def health():
    try:
        with app.state.session_factory() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health check: database unreachable")
        return JSONResponse(status_code=503, content={"status": "error", "db": "down"})
    return {"status": "ok", "db": "ok"}
