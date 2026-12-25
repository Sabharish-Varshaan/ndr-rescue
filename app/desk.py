"""What the NDR desk can do in a chat: take over, reply, hand back, and check an unknown TMS write.

Every action runs inside agent.open_turn, which holds the conversation's lock. So the bot
cannot be in the middle of an answer while a person takes over.
"""

from datetime import date

from app import repository
from app.models import utcnow
from app.slots import today_ist
from app.tms_client import TmsError
from app.writes import send_write


class DeskError(Exception):
    """The action is not allowed. The message is shown to the desk."""


async def take_over(agent, conversation_id):
    """The bot goes silent. The "needs desk" flag is cleared, because a person has the chat now."""
    async with agent.open_turn(conversation_id) as turn:
        if turn.conversation.human_takeover:
            return "This chat is already with a person."
        turn.conversation.human_takeover = True
        turn.draft.needs_desk = False
        turn.log("HUMAN_TAKEOVER")
        agent.finish(turn)
        return "You have taken over. The bot is silent."


async def human_reply(agent, conversation_id, text):
    """Send a message from the desk. add_message also writes HUMAN_MESSAGE to the timeline."""
    text = text.strip()
    if not text:
        raise DeskError("Write a message first.")
    async with agent.open_turn(conversation_id) as turn:
        if agent.is_blocked(turn):
            raise DeskError("This customer opted out. Nobody may message them.")
        if not turn.conversation.human_takeover:
            raise DeskError("Take over the chat before you reply.")
        repository.add_message(turn.session, turn.conversation, "human", text, "")
        agent.finish(turn)
        return "Sent."


async def hand_back(agent, conversation_id):
    """The bot answers again, from a clean start: a "yes" meant for the person must not confirm an old draft."""
    async with agent.open_turn(conversation_id) as turn:
        conversation = turn.conversation
        if not conversation.human_takeover:
            return "The bot already has this chat."
        conversation.human_takeover = False
        if conversation.state == "confirming":
            conversation.state = "open"
        still_needs_address = (turn.shipment.reason_code == "ADDRESS_ISSUE" and conversation.state == "open"
                               and conversation.resolved_at is None)
        turn.set_draft("address" if still_needs_address else None, {})
        turn.draft.misses = 0
        turn.log("HANDED_BACK")
        agent.finish(turn)
        return "The bot has the chat again."


async def check_writes(agent, conversation_id):
    """Send every write with no known result again, with its SAME idempotency key.
    If the TMS already saved it, the same key makes it return the old answer, not a second booking.
    When a write is confirmed, the customer is told, unless they opted out."""
    async with agent.open_turn(conversation_id) as turn:
        writes = repository.open_writes(turn.session, turn.conversation.tenant_id, turn.conversation.awb)
        if not writes:
            return "Nothing left to check."
        turn.session.commit()  # never wait on the network with an open database transaction
        results, confirmed = [], []
        for write in writes:
            if _is_outdated(turn, write):
                repository.finish_write(turn.session, write, "failed", "OUTDATED")
                turn.log("TMS_WRITE_CHECKED", f"action={write.action} status=outdated")
                results.append(f"{write.action}: not sent again, the customer made a newer choice.")
                continue
            try:
                await send_write(turn.session, turn.client, write)
                _record_success(turn, write)
                confirmed.append(write)
            except TmsError:
                pass  # send_write already saved the status: "unknown" or "failed"
            turn.log("TMS_WRITE_CHECKED", f"action={write.action} status={write.status}")
            results.append({"done": f"{write.action}: confirmed by the TMS.",
                            "failed": f"{write.action}: not saved in the TMS.",
                            "unknown": f"{write.action}: still unknown, try again later."}[write.status])
        results.append(_tell_customer(agent, turn, confirmed))
        agent.finish(turn)
        return " ".join(results)


def _tell_customer(agent, turn, confirmed):
    """Send the normal "Done!" message for each confirmed write. Returns a sentence for the desk."""
    if agent.is_blocked(turn):
        return "The customer opted out, so they have not been told."
    told = False
    for write in confirmed:
        # Skip what is no longer true: a booking cancelled by a later return, or a day that has passed.
        day_passed = write.action == "reattempt" and date.fromisoformat(write.body["date"]) < today_ist(turn.now)
        if not day_passed and not _is_outdated(turn, write):
            agent.say_done(turn, write.action, write.body)
            told = True
    if told and turn.conversation.state == "confirming" and not turn.conversation.human_takeover:
        agent.say_confirm(turn)  # the bot was waiting for a yes to something else: ask that again
    return "The customer has been told." if told else "The customer has not been told."


def _is_outdated(turn, write):
    """A booking and a return cancel each other. If the other one was confirmed later, do not send this one again."""
    opposite = {"reattempt": "rto", "rto": "reattempt"}.get(write.action)
    if opposite is None:
        return False
    other = repository.latest_write(turn.session, write.tenant_id, write.awb, opposite)
    return other is not None and other.status == "done" and other.id > write.id


def _record_success(turn, write):
    """Update our own rows the same way the agent does after a normal write."""
    if write.action == "address":
        turn.shipment.address_line1 = write.body["line1"]
        turn.shipment.landmark = write.body["landmark"]
        turn.shipment.pincode = write.body["pincode"]
    # Only when nothing newer is being discussed. An opted-out or closed chat keeps its state.
    if write.action != "opt_out" and turn.conversation.state == "open" and turn.draft.action is None:
        turn.conversation.state, turn.conversation.outcome = "done", write.action
        turn.conversation.resolved_at = utcnow()
