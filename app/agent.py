"""The chat agent: understand -> confirm -> save to the TMS -> tell the customer.

States of a conversation: open -> confirming -> done. Also "closed" (after abuse) and "opted_out".
The draft (action + details) lives in the database, so a restart does not lose it.
"""

import asyncio
import collections
import contextlib
import logging
from datetime import date, datetime, timezone

from app import repository
from app.address import may_hold_address, plain_landmark, sounds_like_promise
from app.language import detect_language, guess_language
from app.models import ChatDraft, Conversation, TmsTenant, utcnow
from app.replies import day_list, day_name, render, slot_name
from app.slots import check_slot, nearest_valid_days, pick_offered_day, today_ist
from app.tms_client import TmsError
from app.understand import REQUESTS, understand
from app.writes import WriteNotSettled, perform_write

logger = logging.getLogger(__name__)

OPENINGS = {
    "CUSTOMER_NOT_REACHABLE": "open_not_reachable",
    "FUTURE_DELIVERY_REQUESTED": "open_future",
    "ADDRESS_ISSUE": "open_address",
    "COD_NOT_READY": "open_cod",
    "CUSTOMER_REFUSED": "open_refused",
}
MAX_MISSES = 2  # messages in a row we do not understand before the desk is asked
MAX_BAD_DAYS = 3  # impossible days in a row before the desk is asked


class Turn:
    """Everything needed to answer one message: database rows, the time, and the replies so far."""

    def __init__(self, session, conversation, draft, shipment, client, now):
        self.session = session
        self.conversation = conversation
        self.draft = draft
        self.shipment = shipment
        self.client = client
        self.now = now
        self.replies = []  # (template name, text)

    def say(self, name, **values):
        self.replies.append((name, render(name, self.conversation.language, **values)))

    def log(self, event, detail=None):
        """Add a timeline event. `detail` must never hold personal data."""
        repository.add_event(self.session, self.conversation.tenant_id, self.conversation.awb, event, detail)

    def set_draft(self, action, details):
        self.draft.action = action
        self.draft.details = details  # always a NEW dict, or SQLAlchemy does not see the change

    def flag_desk(self, reason):
        self.draft.needs_desk = True
        self.log("DESK_FLAGGED", reason)


class ChatAgent:
    def __init__(self, session_factory, clients, phone_hash_salt, ai=None, clock=lambda: datetime.now(timezone.utc)):
        self._session_factory = session_factory
        self._clients = clients
        self._salt = phone_hash_salt
        self._ai = ai        # None when LLM_API_KEY is not set
        self._clock = clock  # tests pass a fixed time here
        self._locks = collections.defaultdict(asyncio.Lock)  # one lock per conversation

    # ---------- the public functions ----------

    async def start_conversation(self, tenant_id, awb, stop_per_shipment=False, source="pilot"):
        """Open a chat for a saved shipment. Returns (conversation id, messages to send)."""
        with self._session_factory() as session:
            shipment = repository.get_shipment(session, tenant_id, awb)
            language = guess_language(shipment.preferred_language, shipment.city)
            conversation, draft = repository.create_conversation(session, tenant_id, awb, language, stop_per_shipment,
                                                                  source)
            turn = Turn(session, conversation, draft, shipment, None, self._clock())
            if self.is_blocked(turn):
                conversation.state = "opted_out"
                turn.log("OPENING_SKIPPED", "customer opted out")
            else:
                if shipment.reason_code == "ADDRESS_ISSUE":
                    turn.set_draft("address", {})
                turn.say(OPENINGS.get(shipment.reason_code, "open_not_reachable"), brand=shipment.brand or "")
            return conversation.id, self.finish(turn)

    @contextlib.asynccontextmanager
    async def open_turn(self, conversation_id):
        """Lock one conversation and load its rows. Everything that changes a chat goes through here:
        customer messages, the desk and reminders. So two of them can never act at the same time."""
        async with self._locks[conversation_id]:
            with self._session_factory() as session:
                conversation = session.get(Conversation, conversation_id)
                if conversation is None:
                    raise LookupError("no such conversation")
                draft = session.get(ChatDraft, conversation_id)
                shipment = repository.get_shipment(session, conversation.tenant_id, conversation.awb)
                client = self._clients.get(session.get(TmsTenant, conversation.tenant_id))
                yield Turn(session, conversation, draft, shipment, client, self._clock())

    async def handle_message(self, conversation_id, text, max_messages=None):
        """Handle one customer message. Returns the messages to send, after any TMS write has finished.
        Returns None if the chat already has `max_messages` customer messages. STOP still works then."""
        async with self.open_turn(conversation_id) as turn:
            conversation, draft = turn.conversation, turn.draft
            if (max_messages is not None
                    and repository.count_customer_messages(turn.session, conversation_id) >= max_messages
                    and (self.is_blocked(turn) or self._understand(turn, text).intent != "opt_out")):
                return None  # not saved and not answered
            repository.add_message(turn.session, conversation, "customer", text, "")
            turn.session.commit()  # saved even if something below fails
            if self.is_blocked(turn):
                return []

            conversation.language = detect_language(text, conversation.language)
            meaning = self._understand(turn, text)
            self._pick_offered_day(turn, text, meaning)
            source = "rules"
            if meaning.intent == "unsure" and self._may_ask_ai(turn, text):
                source = await self._ask_ai(turn, text, meaning)
            turn.log("DECISION", f"intent={meaning.intent} source={source} state={conversation.state}")

            if meaning.intent == "opt_out" and source == "rules":  # an AI guess is asked first, in _answer
                await self._opt_out(turn)
            elif not conversation.human_takeover:  # a person is chatting: we only watch for STOP
                await self._answer(turn, text, meaning, guessed=source == "ai")
            return self.finish(turn)

    # ---------- small helpers ----------

    @staticmethod
    def _understand(turn, text):
        return understand(text, today_ist(turn.now), in_address=turn.draft.action == "address",
                          confirming=turn.conversation.state == "confirming")

    def is_blocked(self, turn):
        """True if this customer said STOP before."""
        return repository.is_blocked(turn.session, turn.shipment, turn.draft.stop_per_shipment, self._salt)

    def finish(self, turn):
        """Save our replies and everything else from this turn. Returns the reply texts."""
        for name, text in turn.replies:
            repository.add_message(turn.session, turn.conversation, "agent", text, f"template={name}")
        turn.session.commit()
        return [text for _, text in turn.replies]

    @staticmethod
    def _pick_offered_day(turn, text, meaning):
        """We offered days, and the answer is "the first one" or "any day": turn it into that day."""
        offered = turn.draft.details.get("offered") if turn.draft.action == "reattempt" else None
        slot = meaning.slot
        if not offered or meaning.intent not in ("unsure", "yes", "slot") or slot.days or slot.day_refused:
            return
        day = pick_offered_day(text, [date.fromisoformat(day) for day in offered], said_yes=meaning.intent == "yes")
        if day:
            slot.days, meaning.intent = [day], "slot"

    @staticmethod
    def _may_ask_ai(turn, text):
        """The AI never sees a message that may hold an address. Without the AI, the customer gets a clarifying question."""
        about_address = turn.draft.action == "address" or turn.shipment.reason_code == "ADDRESS_ISSUE"
        return not (turn.conversation.human_takeover or about_address or may_hold_address(text))

    async def _ask_ai(self, turn, text, meaning):
        """Let the AI name the intent. Changes meaning.intent. Returns who decided, for the timeline."""
        if self._ai is None or self._ai.is_paused() or repository.count_ai_calls(turn.session) >= self._ai.daily_limit:
            return "rules"
        turn.log("AI_CALL")     # saved before the call, so a call that fails counts too
        turn.session.commit()  # never wait on the network with an open database write
        intent = await self._ai.find_intent(text, turn.shipment)
        if intent is None:
            return "rules"
        meaning.intent = intent
        if intent == "rto":
            meaning.reason = "Customer does not want the order"
        return "ai"

    # ---------- deciding what to do ----------

    async def _answer(self, turn, text, meaning, guessed=False):
        """Send the message to the right step. `guessed` means the AI named the intent."""
        conversation, draft = turn.conversation, turn.draft
        intent = meaning.intent

        if intent == "opt_out":  # only an AI guess gets here: ask before we go silent
            self._confirm(turn, "opt_out", {})
            return
        if conversation.state == "closed" and intent not in REQUESTS:
            return  # closed after abuse: stay quiet until there is a real request (or STOP)
        # An AI guess is never a yes, even when it names the change we are asking about.
        if conversation.state == "confirming" and not guessed and self._agrees(draft, meaning):
            await self._save(turn)
            return
        if intent == "unsure" and draft.action == "address" and self._missing_address_part(draft) == "landmark":
            meaning.address.landmark = plain_landmark(text)  # we just asked for it: "SBI ATM"
            if meaning.address.landmark:
                intent = "address"
        if intent == "unsure":
            self._not_understood(turn)
            return

        draft.misses = 0
        if intent == "slot":
            self._slot(turn, meaning.slot)
        elif intent == "address":
            await self._address(turn, meaning.address)
        elif intent == "prepaid":
            self._confirm(turn, "prepaid", {})
        elif intent == "rto":
            self._confirm(turn, "rto", {"reason": meaning.reason})
        elif intent == "discount":
            self._refuse_discount(turn)
        elif intent == "abuse":
            turn.set_draft(None, {})
            conversation.state, conversation.outcome = "closed", "close_politely"
            turn.say("close_politely")
        elif intent == "received":  # the TMS says "not delivered", so a person must look
            turn.set_draft(None, {})
            conversation.state, conversation.outcome = "closed", "received"
            turn.flag_desk("customer says already received")
            turn.say("received")
        elif intent == "wait":  # "let me think": no pressure, and the draft stays
            if conversation.state == "done":
                self._ask_again(turn)
            else:
                turn.say("wait")
        elif intent == "who":
            turn.say("who_we_are", brand=turn.shipment.brand or "")
            self._ask_again(turn)
        elif intent == "off_topic":
            turn.say("off_topic")
            self._ask_again(turn)
        elif intent == "greeting":
            self._ask_again(turn)
        elif intent == "yes":
            self._yes_with_nothing_to_confirm(turn)
        elif intent == "no":
            self._no(turn)

    def _agrees(self, draft, meaning):
        """At the confirm step: a plain yes, or the same request again with no different details."""
        if meaning.intent == "yes":
            return True
        if meaning.no or (meaning.question and not meaning.yes):
            return False
        if meaning.intent in ("rto", "prepaid"):
            return draft.action == meaning.intent
        if meaning.intent == "slot" and draft.action == "reattempt":
            slot = meaning.slot
            return (not (slot.day_refused or slot.slot_refused or slot.vague_time)
                    and all(day.isoformat() == draft.details["date"] for day in slot.days)
                    and all(name == draft.details["slot"] for name in slot.slots))
        if meaning.intent == "address" and draft.action == "address":
            parts = meaning.address
            return parts.found() and not parts.bad_pincode and all(
                new is None or new.lower() == draft.details[name].lower()
                for name, new in (("line1", parts.line1), ("landmark", parts.landmark), ("pincode", parts.pincode)))
        return False

    def _not_understood(self, turn):
        """First time: ask again. Second time in a row: flag the desk."""
        turn.draft.misses += 1
        if turn.draft.misses < MAX_MISSES:
            turn.say("clarify")
            self._ask_again(turn)
            return
        if not turn.draft.needs_desk:
            turn.flag_desk("not understood twice")
        turn.say("to_desk")

    def _ask_again(self, turn):
        """Repeat the question the customer still has to answer."""
        draft, reason = turn.draft, turn.shipment.reason_code
        if turn.conversation.state == "confirming":
            self.say_confirm(turn)
        elif draft.action == "address":
            turn.say(f"ask_{self._missing_address_part(draft) or 'line1'}")
        elif draft.action == "reattempt":
            self._ask_missing_slot_part(turn)
        elif turn.conversation.state == "done":
            turn.say("already_done")
        elif reason == "COD_NOT_READY":
            turn.say("ask_cod")
        elif reason == "CUSTOMER_REFUSED":
            turn.say("ask_refused")
        else:
            turn.say("ask_day_slot")

    def _refuse_discount(self, turn):
        """Say no. If we were waiting for a yes, keep the draft and ask for it again."""
        if turn.conversation.state == "confirming":
            turn.say("refuse_discount_short")
            self.say_confirm(turn)
            return
        turn.conversation.state, turn.conversation.outcome = "open", "no_promise"
        turn.say("refuse_discount")

    def _yes_with_nothing_to_confirm(self, turn):
        """A yes to our opening question, or a second yes. It never writes to the TMS."""
        if turn.conversation.state == "done":
            turn.say("already_done")
        elif turn.draft.action is None and turn.shipment.reason_code == "COD_NOT_READY":
            self._confirm(turn, "prepaid", {})
        elif turn.draft.action == "reattempt" and {"date", "slot"} <= turn.draft.details.keys():
            self._check_slot_and_confirm(turn, turn.draft.details)
        elif turn.draft.action == "address" and self._missing_address_part(turn.draft) is None:
            self._confirm(turn, "address", turn.draft.details)
        else:
            self._ask_again(turn)

    def _no(self, turn):
        """A no at the confirm step changes nothing. Slot and address details are kept so one part can change."""
        if turn.conversation.state != "confirming":
            self._ask_again(turn)
            return
        turn.conversation.state = "open"
        if turn.draft.action in ("rto", "prepaid", "opt_out"):
            turn.set_draft(None, {})
        turn.say("ask_change")

    # ---------- collecting details ----------

    def _slot(self, turn, wanted):
        """Merge the day and slot from this message into the draft, then ask or confirm."""
        details = dict(turn.draft.details) if turn.draft.action == "reattempt" else self._booked_slot(turn)
        if len(wanted.days) == 1:
            details["date"] = wanted.days[0].isoformat()
        elif wanted.days or wanted.day_refused:  # two days, or only "not tomorrow"
            details.pop("date", None)
        if len(wanted.slots) == 1:
            details["slot"] = wanted.slots[0]
        elif wanted.slots or wanted.slot_refused or wanted.vague_time:
            details.pop("slot", None)
        self._check_slot_and_confirm(turn, details)

    def _booked_slot(self, turn):
        """The slot we just booked, so "no wait, morning" keeps the booked day. Empty if there is none."""
        if turn.conversation.state != "done" or turn.conversation.outcome != "reattempt":
            return {}
        booked = repository.latest_write(turn.session, turn.conversation.tenant_id, turn.conversation.awb, "reattempt")
        return {"date": booked.body["date"], "slot": booked.body["slot"]}

    def _check_slot_and_confirm(self, turn, details):
        turn.conversation.state = "open"
        bad_days = details.get("bad_days", 0) + 1
        # Only the date and the slot go on from here, because the details are later sent to the TMS.
        details = {name: details[name] for name in ("date", "slot") if name in details}
        if "date" in details:
            day = date.fromisoformat(details["date"])
            slot = details.get("slot")
            problem = check_slot(day, slot, turn.now)
            if problem:
                turn.log("SLOT_REJECTED", problem)
                days = nearest_valid_days(day, slot, turn.now)
                turn.set_draft("reattempt", {**({"slot": slot} if slot else {}), "bad_days": bad_days,
                                             "offered": [day.isoformat() for day in days]})
                if bad_days == MAX_BAD_DAYS and not turn.draft.needs_desk:
                    turn.flag_desk("asked for impossible days")
                    turn.say("to_desk")
                turn.say("bad_day", days=day_list(days, turn.conversation.language))
                return
        turn.set_draft("reattempt", details)
        if "date" in details and "slot" in details:
            self._confirm(turn, "reattempt", details)
        else:
            self._ask_missing_slot_part(turn)

    def _ask_missing_slot_part(self, turn):
        details, language = turn.draft.details, turn.conversation.language
        if "date" in details:
            turn.say("ask_slot", day=day_name(date.fromisoformat(details["date"]), language))
        elif "slot" in details:
            days = nearest_valid_days(today_ist(turn.now), details["slot"], turn.now, count=4)
            turn.set_draft("reattempt", {**details, "offered": [day.isoformat() for day in days]})
            turn.say("ask_day", days=day_list(days, language))
        else:
            turn.say("ask_day_slot")

    @staticmethod
    def _missing_address_part(draft):
        return next((name for name in ("line1", "landmark", "pincode") if not draft.details.get(name)), None)

    async def _address(self, turn, parts):
        """Merge the address parts into the draft, check the pincode, then ask or confirm."""
        turn.conversation.state = "open"
        details = dict(turn.draft.details) if turn.draft.action == "address" else {}
        refused = [name for name in ("line1", "landmark") if sounds_like_promise(getattr(parts, name))]
        details.update({name: value for name, value in (("line1", parts.line1), ("landmark", parts.landmark)) if value})
        for name in refused:  # our confirmation repeats the address, so "free delivery" would look like our promise
            details.pop(name)
            turn.log("ADDRESS_REJECTED", f"{name} sounds like a promise")
        if parts.bad_pincode or parts.pincode:
            details.pop("pincode", None)  # the old one is replaced, even when the new one is wrong
        turn.set_draft("address", details)

        if parts.bad_pincode:
            turn.log("PINCODE_REJECTED", "not 6 digits")
            turn.say("bad_pincode")
            return
        if parts.pincode:
            turn.session.commit()  # never wait on the network with an open database write
            try:
                result = await turn.client.check_pincode(parts.pincode)
            except TmsError as error:
                turn.flag_desk(f"pincode check failed: {error.code}")
                turn.say("write_failed")
                return
            if not (result.get("valid") and result.get("serviceable")):
                turn.log("PINCODE_REJECTED", "not served" if result.get("valid") else "not valid")
                turn.say("pincode_not_served" if result.get("valid") else "bad_pincode")
                return
            details = {**details, "pincode": parts.pincode}
            turn.set_draft("address", details)

        missing = self._missing_address_part(turn.draft)
        if missing:
            turn.say(f"bad_{missing}" if missing in refused else f"ask_{missing}")
        else:
            self._confirm(turn, "address", details)

    # ---------- confirm, then save ----------

    def _confirm(self, turn, action, details):
        turn.set_draft(action, details)
        turn.conversation.state = "confirming"
        self.say_confirm(turn)

    def say_confirm(self, turn):
        turn.say(f"confirm_{turn.draft.action}", **self._reply_values(turn, turn.draft.action, turn.draft.details))

    @staticmethod
    def _reply_values(turn, action, details):
        """The {...} values for the confirm_ and done_ templates."""
        if action == "reattempt":
            language = turn.conversation.language
            return {"day": day_name(date.fromisoformat(details["date"]), language),
                    "slot": slot_name(details["slot"], language)}
        return dict(details)

    async def _save(self, turn):
        """The customer said yes: write to the TMS, and say "done" only if it worked."""
        action, details = turn.draft.action, dict(turn.draft.details)
        if action == "opt_out":
            await self._opt_out(turn)
            return
        if action == "reattempt" and check_slot(date.fromisoformat(details["date"]), details["slot"], turn.now):
            self._check_slot_and_confirm(turn, details)  # the day passed while we waited for the yes
            return

        turn.draft.misses = 0
        turn.set_draft(None, {})  # cleared first, so another yes has nothing to write
        turn.conversation.state = "open"
        body = {"reattempt": {**details, "note": ""}, "address": {**details, "city": turn.shipment.city or ""},
                "prepaid": {}, "rto": details}[action]
        if not await self._write(turn, action, body):
            turn.say("write_failed")
            return

        turn.conversation.state, turn.conversation.outcome = "done", action
        turn.conversation.resolved_at = utcnow()
        if action == "address":
            turn.shipment.address_line1 = details["line1"]
            turn.shipment.landmark = details["landmark"]
            turn.shipment.pincode = details["pincode"]
        self.say_done(turn, action, details)

    def say_done(self, turn, action, details):
        """Tell the customer a change is saved. Call it only after the TMS confirmed the change."""
        turn.say(f"done_{action}", **self._reply_values(turn, action, details))

    async def _write(self, turn, action, body):
        """Do one safe TMS write. Returns True only if the TMS confirmed it; otherwise flags the desk."""
        turn.session.commit()
        try:
            _, already_done = await perform_write(turn.session, turn.client, turn.conversation.tenant_id,
                                                  turn.conversation.awb, action, body)
        except (TmsError, WriteNotSettled) as error:
            code = error.code if isinstance(error, TmsError) else "WRITE_NOT_SETTLED"
            turn.log("TMS_WRITE", f"action={action} status=not_confirmed code={code}")
            turn.flag_desk(f"{action} write not confirmed")
            return False
        turn.log("TMS_WRITE", f"action={action} status={'already_done' if already_done else 'done'}")
        return True

    async def _opt_out(self, turn):
        """STOP works at once and in every state. Our own list comes first, so silence holds if the TMS is down."""
        turn.log("OPTED_OUT")
        turn.set_draft(None, {})
        turn.conversation.state, turn.conversation.outcome = "opted_out", "opt_out"
        turn.conversation.resolved_at = utcnow()
        if turn.shipment.customer_phone:
            repository.add_opt_out(turn.session, turn.conversation.tenant_id, turn.shipment.customer_phone, self._salt)
        await self._write(turn, "opt_out", {})
        turn.say("opted_out")
