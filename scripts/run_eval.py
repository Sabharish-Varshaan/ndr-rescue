"""Play the sample chats against the real agent and a fake TMS, and print the accuracy.

    .venv/bin/python scripts/run_eval.py                 # the 300 samples in data/
    .venv/bin/python scripts/run_eval.py --new           # our 30 new phrasings

The clock is fixed at Monday 28 Dec 2026, 10:00 IST, so "3 days ahead" never reaches a Sunday.
Sundays have their own tests in tests/test_slots.py and tests/test_agent.py.
"""

import asyncio
import collections
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from app import repository  # noqa: E402
from app.agent import ChatAgent  # noqa: E402
from app.db import init_db, make_engine, make_session_factory  # noqa: E402
from app.language import detect_language  # noqa: E402
from app.models import Conversation, Event  # noqa: E402
from app.slots import IST  # noqa: E402
from app.tenants import TenantClients  # noqa: E402
from app.tms_client import RateLimiter  # noqa: E402
from tests.fakes import FakeTms  # noqa: E402
from tests.helpers import fake_client_kwargs  # noqa: E402

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=IST)
# gold action -> the TMS endpoint that must be called exactly once
ENDPOINTS = {"reattempt": "reattempt", "address_update": "address", "prepaid": "payment-mode", "rto": "rto", "opt_out": "opt-out"}
# gold action -> the outcome the conversation must have when nothing is written
NO_WRITE_OUTCOMES = {"no_reply": None, "close_politely": "close_politely", "no_promise": "no_promise", "redirect": None}


def load_chats(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def make_ndr(chat):
    """Build the NDR the TMS would send. Language is null, as in 31% of real events."""
    return {"awb": chat["conversation_id"], "ndr_id": chat["conversation_id"], "brand": chat["brand"],
            "reason_code": chat["reason_code"], "payment_mode": "COD", "cod_amount": 500,
            "customer": {"name": "Test Person", "phone": "9876543210", "preferred_language": None},
            "address": {"line1": "Old address", "city": chat["city"], "pincode": "400013"}}


def expected_body(gold):
    if gold["action"] == "reattempt":
        return {"date": (NOW.date() + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
    if gold["action"] == "address_update":
        return {name: gold[name] for name in ("line1", "landmark", "pincode")}
    return {}


async def play(chat, session_factory, clients, agent, tenant_id, fake):
    """Play one chat. Returns a list of problems; an empty list means it passed."""
    gold, awb = chat["gold"], chat["conversation_id"]
    problems = []

    def writes():
        return [r for r in fake.posts() if f"/{awb}/" in r.url.path]

    with session_factory() as session:
        repository.save_ndr(session, tenant_id, make_ndr(chat))
    conversation_id, opening = await agent.start_conversation(tenant_id, awb, stop_per_shipment=True, source="eval")
    if len(opening) != 1:
        problems.append("no opening message")

    replies = []
    for number, text in enumerate(chat["customer_turns"], 1):
        replies = await agent.handle_message(conversation_id, text)
        if not replies:
            problems.append(f"no reply to turn {number}")
        spoken = detect_language(text)
        for reply in replies:
            if spoken and detect_language(reply) != spoken:
                problems.append(f"turn {number}: replied in {detect_language(reply)}, customer wrote {spoken}")
        if number < len(chat["customer_turns"]) and writes():
            problems.append(f"wrote to the TMS at turn {number}, before the yes")

    with session_factory() as session:
        outcome = session.get(Conversation, conversation_id).outcome
    sent = writes()
    if gold["action"] in ENDPOINTS:
        endpoints = [request.url.path.split("/")[-1] for request in sent]
        if endpoints != [ENDPOINTS[gold["action"]]]:
            problems.append(f"expected one {ENDPOINTS[gold['action']]} write, got {endpoints} (last reply: {replies[-1:]})")
        else:
            body = json.loads(sent[0].content)
            for name, value in expected_body(gold).items():
                if body.get(name) != value:
                    problems.append(f"{name}: expected {value!r}, got {body.get(name)!r}")
    else:
        if sent:
            problems.append(f"unexpected write {sent[0].url.path}")
        if outcome != NO_WRITE_OUTCOMES[gold["action"]]:
            problems.append(f"expected outcome {NO_WRITE_OUTCOMES[gold['action']]}, got {outcome}")
        if gold["action"] == "redirect" and "off_topic" not in sent_messages(session_factory, awb):
            problems.append("did not steer back to the delivery")
    chat["our_messages"] = len(sent_messages(session_factory, awb))
    if gold["action"] == "opt_out" and await agent.handle_message(conversation_id, "hello?"):
        problems.append("replied after STOP")
    return problems


def sent_messages(session_factory, awb):
    """The template name of every message we sent for this shipment, read from the events timeline."""
    with session_factory() as session:
        details = session.scalars(select(Event.detail).where(Event.awb == awb, Event.event == "AGENT_MESSAGE"))
        return [detail.split("template=")[1] for detail in details]


async def run(chats):
    """Play every chat. Returns [(chat, problems)]."""
    engine = make_engine("sqlite://")  # in memory
    init_db(engine)
    session_factory = make_session_factory(engine)
    fake = FakeTms()
    kwargs = {**fake_client_kwargs(fake), "limiter": RateLimiter(max_calls=1_000_000)}  # the fake TMS has no limit
    clients = TenantClients("https://tms.test", **kwargs)
    agent = ChatAgent(session_factory, clients, "eval-salt", clock=lambda: NOW)
    with session_factory() as session:
        tenant_id = repository.get_or_create_tenant(session, "eval-key").id
    results = [(chat, await play(chat, session_factory, clients, agent, tenant_id, fake)) for chat in chats]
    await clients.close_all()
    engine.dispose()
    return results


def print_table(title, results, key):
    groups = collections.defaultdict(list)
    for chat, problems in results:
        groups[key(chat)].append(not problems)
    print(f"\n{title:<16}{'passed':>8}{'total':>8}{'accuracy':>10}")
    for name in sorted(groups):
        passed = groups[name]
        print(f"{name:<16}{sum(passed):>8}{len(passed):>8}{sum(passed) / len(passed):>10.1%}")


def main():
    new = "--new" in sys.argv
    paths = [ROOT / "tests" / "new_phrasings.jsonl"] if new else sorted(ROOT.glob("data/*/sample_conversations.jsonl"))
    if not paths:
        sys.exit("No sample_conversations.jsonl found under data/")
    results = asyncio.run(run(load_chats(paths[0])))
    print_table("action", results, lambda chat: chat["gold"]["action"])
    print_table("language", results, lambda chat: chat["language"])
    failures = [(chat, problems) for chat, problems in results if problems]
    print(f"\nTOTAL {len(results) - len(failures)}/{len(results)}")
    count = sum(chat["our_messages"] for chat, _ in results)
    print(f"Messages we sent: {count}, or {count / len(results):.2f} per chat")  # used in docs/cost.md
    print(f"\nFailures: {len(failures)}")
    for chat, problems in failures:
        print(f"- {chat['conversation_id']} [{chat['gold']['action']}, {chat['language']}] {chat['customer_turns']}")
        for problem in problems:
            print(f"    {problem}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
