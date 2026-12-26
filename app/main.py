"""FastAPI app. Run as ONE process (the rate limiter lives in memory):

    uvicorn app.main:app

Do not use --workers: two processes would each allow 28 calls a minute on the same key.
"""

import asyncio
import contextlib
import logging
import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import auth, console, eval_api, repository, web
from app.agent import ChatAgent
from app.ai_fallback import AiFallback
from app.db import init_db, make_engine, make_session_factory
from app.limits import VisitorLimit
from app.pages import HERE
from app.poller import run_poller
from app.privacy import HideChatLinks, invalid_input
from app.reminders import run_reminders
from app.settings import load_settings
from app.tenants import TenantClients
from app.tms_events import TmsTimeline

logger = logging.getLogger(__name__)
# At INFO, httpx logs full URLs, and ours contain pincodes.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").addFilter(HideChatLinks())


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

    own_tenant_id = None
    if settings.tms_api_key:  # the default tenant, from our own .env
        with session_factory() as session:
            own_tenant_id = repository.get_or_create_tenant(session, settings.tms_api_key).id
    ai = None  # rules only
    if settings.llm_enabled and settings.llm_api_key:
        ai = AiFallback(settings.llm_api_key, settings.llm_base_url, settings.llm_model, settings.llm_daily_limit)

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.clients = clients
    app.state.own_tenant_id = own_tenant_id
    app.state.ai = ai
    app.state.login_guard = auth.LoginGuard()
    app.state.tms_timeline = TmsTimeline()
    app.state.visitor_limit = VisitorLimit(settings.demo_messages_per_visitor)
    agent = app.state.agent = ChatAgent(session_factory, clients, settings.phone_hash_salt, ai)
    missing = auth.missing_settings(settings)
    if missing:  # everything else still works
        logger.warning("The console is OFF. Set %s to turn it on.", ", ".join(missing))

    tasks = [asyncio.create_task(run_reminders(session_factory, agent, settings.reminder_after_minutes))]
    if settings.poll_enabled and own_tenant_id is not None:
        tasks.append(asyncio.create_task(run_poller(session_factory, clients, settings, own_tenant_id, agent)))
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    if ai:
        await ai.close()
    await clients.close_all()
    engine.dispose()


app = FastAPI(title="NDR Rescue", lifespan=lifespan)
app.add_exception_handler(RequestValidationError, invalid_input)
app.include_router(eval_api.router)
app.include_router(web.router)
app.include_router(console.router)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


@app.get("/health")
def health():
    try:
        with app.state.session_factory() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health check: database unreachable")
        return JSONResponse(status_code=503, content={"status": "error", "db": "down"})
    return {"status": "ok", "db": "ok"}
