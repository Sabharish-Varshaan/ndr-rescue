"""The two evaluation endpoints. They answer 404 unless EVAL_ENABLED=true."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import repository
from app.models import Conversation
from app.tms_client import TmsError


def require_eval_enabled(request: Request):
    if not request.app.state.settings.eval_enabled:
        raise HTTPException(404, "Not Found")


router = APIRouter(prefix="/api/eval", dependencies=[Depends(require_eval_enabled)])


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=32, pattern=r"^\w+$")
    tms_api_key: str = Field(min_length=1, max_length=500, pattern=r"^[!-~]+$")  # it goes into a header


class MessageRequest(BaseModel):
    text: str = Field(max_length=4000)


def _as_messages(texts):
    return [{"text": text} for text in texts]


@router.post("/conversations")
async def start_conversation(body: StartRequest, request: Request):
    """Load the shipment with the caller's own TMS key and open a chat."""
    state = request.app.state
    with state.session_factory() as session:
        tenant = repository.get_or_create_tenant(session, body.tms_api_key)
    try:
        ndr = await state.clients.get(tenant).get_ndr(body.awb)
    except TmsError as error:
        if error.status_code in (401, 403):
            raise HTTPException(401, "TMS rejected this key") from None
        raise HTTPException(503, "TMS is not available") from None
    if ndr is None:
        raise HTTPException(404, "No NDR for this awb")
    with state.session_factory() as session:
        repository.save_ndr(session, tenant.id, ndr)
    conversation_id, texts = await state.agent.start_conversation(tenant.id, body.awb, stop_per_shipment=True,
                                                                    source="eval")
    return {"conversation_id": str(conversation_id), "messages": _as_messages(texts)}


@router.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: int, body: MessageRequest, request: Request):
    """Handle one customer message. Answers only after any TMS write has finished."""
    with request.app.state.session_factory() as session:
        exists = session.get(Conversation, conversation_id) is not None
        source = repository.chat_source(session, conversation_id)
    if not exists or source != "eval":  # these endpoints have no login, so they may only touch eval chats
        raise HTTPException(404, "No such conversation")
    return {"messages": _as_messages(await request.app.state.agent.handle_message(conversation_id, body.text))}
