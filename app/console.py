"""The desk console: login, the live list, one conversation, and the desk's actions."""

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import auth, console_data, desk
from app.console_data import SOURCES, STATUSES, Filters
from app.models import Conversation, TmsTenant
from app.pages import page
from app.tms_events import merge_timelines

router = APIRouter()
pages = APIRouter(prefix="/console", dependencies=[Depends(auth.require_login_page)])
api = APIRouter(prefix="/api/console", dependencies=[Depends(auth.require_login)])


# ---------- login (the only console routes that work without a cookie) ----------

@router.get("/console/login")
def login_page(request: Request):
    missing = auth.missing_settings(request.app.state.settings)
    return page(request, "login.html", 503 if missing else 200, missing=missing)


@router.post("/console/login")
async def login(request: Request, user: str = Form(max_length=200), password: str = Form(max_length=200)):
    settings, guard = request.app.state.settings, request.app.state.login_guard
    missing = auth.missing_settings(settings)
    if missing:
        return page(request, "login.html", 503, missing=missing)
    address = auth.client_address(request)
    wait = guard.seconds_to_wait(address)
    if wait:  # checked first, so even the right password must wait
        return page(request, "login.html", 429, error=f"Too many wrong logins. Try again in {int(wait) + 1} seconds.")
    if not auth.password_is_right(settings, user, password):
        guard.wrong(address)
        return page(request, "login.html", 401, error="Wrong user or password.")
    guard.right(address)
    response = RedirectResponse("/console", 303)
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(auth.COOKIE, auth.make_cookie(settings), max_age=auth.SESSION_SECONDS,
                        httponly=True, samesite="lax", secure=https)
    return response


@router.post("/console/logout")
def logout():
    response = RedirectResponse("/console/login", 303)
    response.delete_cookie(auth.COOKIE)
    return response


# ---------- pages ----------

def list_values(request, filters, page_number):
    with request.app.state.session_factory() as session:
        rows, total, page_number, page_count = console_data.list_chats(session, filters, page_number)
    # The filters as a URL ending, for the page links and the live refresh.
    query = urlencode({name: value for name, value in vars(filters).items() if value})
    return {"rows": rows, "total": total, "page": page_number, "pages": page_count, "query": query,
            "filters": filters, "STATUSES": STATUSES}


def metric_values(request, source):
    with request.app.state.session_factory() as session:
        return {"metrics": console_data.get_metrics(session, source),
                "source_name": SOURCES.get(source, SOURCES["live"])}


async def ask_tms(request: Request, conversation_id: int):
    """The TMS's own events for this parcel, or None if the TMS did not answer."""
    state = request.app.state
    with state.session_factory() as session:
        chat = session.get(Conversation, conversation_id)
        if chat is None:
            return None  # chat_values answers 404
        client = state.clients.get(session.get(TmsTenant, chat.tenant_id))
    return await state.tms_timeline.get(client, chat.tenant_id, chat.awb)


def chat_values(request, conversation_id):
    state = request.app.state
    with state.session_factory() as session:
        values = console_data.get_chat(session, conversation_id, state.settings.phone_hash_salt)
    if values is None:
        raise HTTPException(404, "No such chat")
    return {**values, "STATUSES": STATUSES}


@pages.get("")
def console_page(request: Request, filters: Filters = Depends(), page_number: int = 1):
    with request.app.state.session_factory() as session:
        brands = console_data.list_brands(session)
    return page(request, "console.html", brands=brands, SOURCES=SOURCES, **metric_values(request, filters.source),
                **list_values(request, filters, page_number))


@pages.get("/chats/{conversation_id}")
def conversation_page(request: Request, conversation_id: int):
    """Opens at once, without waiting for the TMS. The first refresh, right after, brings the TMS events."""
    values = chat_values(request, conversation_id)
    return page(request, "conversation.html", **values, timeline=merge_timelines(values["events"], None), tms_note="Asking the TMS…")


# ---------- pieces of HTML for the live refresh ----------

@api.get("/list")
def list_piece(request: Request, filters: Filters = Depends(), page_number: int = 1):
    return page(request, "_list.html", **list_values(request, filters, page_number))


@api.get("/metrics")
def metrics_piece(request: Request, source: str = "live"):
    return page(request, "_metrics.html", **metric_values(request, source))


@api.get("/chats/{conversation_id}")
def conversation_piece(request: Request, conversation_id: int, tms_events=Depends(ask_tms)):
    values = chat_values(request, conversation_id)
    note = "The TMS is not answering, so its events are missing here." if tms_events is None else ""
    return page(request, "_conversation.html", **values, timeline=merge_timelines(values["events"], tms_events), tms_note=note)


# ---------- the desk's actions ----------

async def run_action(action):
    """Run one desk action and turn its errors into answers the page can show."""
    try:
        return {"message": await action}
    except desk.DeskError as error:
        raise HTTPException(409, str(error)) from None
    except LookupError:
        raise HTTPException(404, "No such chat") from None


@api.post("/chats/{conversation_id}/takeover")
async def take_over(request: Request, conversation_id: int):
    return await run_action(desk.take_over(request.app.state.agent, conversation_id))


@api.post("/chats/{conversation_id}/reply")
async def reply(request: Request, conversation_id: int, text: str = Form(max_length=1000)):
    return await run_action(desk.human_reply(request.app.state.agent, conversation_id, text))


@api.post("/chats/{conversation_id}/handback")
async def hand_back(request: Request, conversation_id: int):
    return await run_action(desk.hand_back(request.app.state.agent, conversation_id))


@api.post("/chats/{conversation_id}/check-writes")
async def check_writes(request: Request, conversation_id: int):
    return await run_action(desk.check_writes(request.app.state.agent, conversation_id))


router.include_router(pages)
router.include_router(api)
