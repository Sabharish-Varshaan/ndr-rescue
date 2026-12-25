"""Public pages: home, "Try a demo chat", and the customer's chat."""

import asyncio
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from app import repository
from app.auth import client_address
from app.models import ChatInfo, Conversation, Message, TmsTenant, utcnow
from app.pages import LANGUAGES, REASONS, page
from app.replies import render
from app.tms_client import TmsError

router = APIRouter()
demo_lock = asyncio.Lock()  # one demo at a time, so two clicks cannot both take the last place


@router.get("/")
def home(request: Request):
    return page(request, "home.html")


# ---------- demo ----------

def demos_last_hour(session):
    """Counted in the database, so a restart does not reset the limit."""
    return session.scalar(
        select(func.count()).select_from(ChatInfo).join(Conversation, Conversation.id == ChatInfo.conversation_id)
        .where(ChatInfo.source == "demo", Conversation.started_at > utcnow() - timedelta(hours=1)))


@router.post("/demo")
async def create_demo(request: Request, reason: str = Form(), language: str = Form()):
    """Create a sandbox NDR, open its chat and go there."""
    if reason not in REASONS or language not in LANGUAGES:
        raise HTTPException(422, "Unknown reason or language")
    state = request.app.state
    if state.own_tenant_id is None:
        return page(request, "home.html", 503, error="Demo chats are off: TMS_API_KEY is not set.")
    async with demo_lock:
        with state.session_factory() as session:
            tenant = session.get(TmsTenant, state.own_tenant_id)
            if demos_last_hour(session) >= state.settings.demo_limit_per_hour:
                return page(request, "home.html", 429, error="Too many demo chats this hour. Please try again later.")
        tms_language = "hi" if language == "hinglish" else language  # the TMS never says "hinglish"
        try:
            ndr = await state.clients.get(tenant).create_sandbox_ndr(reason, tms_language, "Demo Customer",
                                                                     idempotency_key=str(uuid.uuid4()))
        except TmsError:
            return page(request, "home.html", 503, error="The courier system is not answering. Please try again.")
        ndr = {**ndr, "reason_code": reason,
               "customer": {**(ndr.get("customer") or {}), "preferred_language": language}}
        with state.session_factory() as session:
            repository.save_ndr(session, tenant.id, ndr)
        # STOP counts per shipment here, because all sandbox NDRs share one phone number.
        conversation_id, _ = await state.agent.start_conversation(tenant.id, ndr["awb"], stop_per_shipment=True,
                                                                  source="demo")
    with state.session_factory() as session:
        token = session.get(ChatInfo, conversation_id).token
    return RedirectResponse(f"/chat/{token}", 303)


# ---------- customer chat ----------

def chat_id_from_token(token: str, request: Request):
    """The secret token in the link is the customer's only key. A wrong one gets a 404."""
    with request.app.state.session_factory() as session:
        conversation_id = repository.find_chat_id(session, token)
    if conversation_id is None:
        raise HTTPException(404, "No such chat")
    return conversation_id


def chat_values(request, token, conversation_id):
    with request.app.state.session_factory() as session:
        conversation = session.get(Conversation, conversation_id)
        shipment = repository.get_shipment(session, conversation.tenant_id, conversation.awb)
        messages = session.scalars(select(Message).where(Message.conversation_id == conversation_id)
                                   .order_by(Message.id)).all()
    return {"token": token, "conversation": conversation, "brand": shipment.brand, "messages": messages}


@router.get("/chat/{token}")
def chat_page(token: str, request: Request, conversation_id: int = Depends(chat_id_from_token)):
    return page(request, "chat.html", **chat_values(request, token, conversation_id))


@router.get("/chat/{token}/messages")
def chat_messages(token: str, request: Request, conversation_id: int = Depends(chat_id_from_token)):
    """Only the message list. The page asks for it every few seconds."""
    return page(request, "_chat_messages.html", **chat_values(request, token, conversation_id))


@router.post("/chat/{token}/messages")
async def send_chat_message(request: Request, text: str = Form(max_length=1000),
                            conversation_id: int = Depends(chat_id_from_token)):
    """Give one customer message to the same agent the eval endpoints use.
    Only demo chats have limits: many real customers can share one mobile network address."""
    if not text.strip():
        return {"message": ""}
    state = request.app.state
    with state.session_factory() as session:
        is_demo = repository.chat_source(session, conversation_id) == "demo"
        language = session.get(Conversation, conversation_id).language
    max_messages, sorry = None, ""
    if is_demo:
        max_messages, sorry = state.settings.demo_messages_per_chat, "limit_chat"
        if not state.visitor_limit.allow(client_address(request)):
            max_messages, sorry = 0, "limit_visitor"  # 0 = nothing more, except STOP
    if await state.agent.handle_message(conversation_id, text, max_messages) is None:
        raise HTTPException(429, render(sorry, language))  # live.js shows this under the chat
    return {"message": ""}
