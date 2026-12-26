"""Compare "rules only" with "rules + AI" on 25 unclear messages, with the real AI provider.

    .venv/bin/python scripts/run_ai_eval.py

Needs LLM_API_KEY in .env and never prints it. The expected answers are in tests/unclear_messages_round2.jsonl.
(Round 1 used tests/unclear_messages.jsonl, an older word list and more labels. That code is in git at 93a09a6.)
Makes about 27 real calls, 7 seconds apart, because Groq allows 10 a minute for this model. Takes about 3 minutes.
The TMS is fake, so nothing real is changed.
"""

import asyncio
import collections
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from app.ai_fallback import AiFallback  # noqa: E402
from app.db import init_db, make_engine, make_session_factory  # noqa: E402
from app.settings import Settings  # noqa: E402
from tests.test_agent import Chat  # noqa: E402

SECONDS_BETWEEN_CALLS = 7
MAX_WRONG = 2  # decided before the test: more wrong answers than this, and the AI stays off


class Recorder(httpx.AsyncBaseTransport):
    """Passes each request on to the real provider, and remembers the exact text sent and what came back."""

    def __init__(self):
        self._real = httpx.AsyncHTTPTransport()
        self.calls = []

    async def handle_async_request(self, request):
        call = {"sent": json.loads(request.content)["messages"][-1]["content"], "status": None}
        self.calls.append(call)
        response = await self._real.handle_async_request(request)
        await response.aread()
        call["status"] = response.status_code
        call["limits"] = {k: v for k, v in response.headers.items() if k.startswith("x-ratelimit") or k == "retry-after"}
        if response.status_code == 200:
            call["usage"] = response.json().get("usage", {})
        return httpx.Response(response.status_code, headers={"retry-after": response.headers.get("retry-after", "")},
                              content=response.content)

    async def aclose(self):
        await self._real.aclose()


async def ask(text, ai):
    """One message in a new chat. Returns (intent, seconds, reply, number of TMS writes)."""
    engine = make_engine("sqlite://")
    init_db(engine)
    chat = Chat(make_session_factory(engine), ai=ai)
    await chat.start()
    started = time.monotonic()
    reply = await chat.say(text)
    seconds = time.monotonic() - started
    decision = [detail for event, detail in chat.events() if event == "DECISION"][-1]
    writes = len(chat.writes())
    await chat.clients.close_all()
    engine.dispose()
    return decision.split()[0].removeprefix("intent="), seconds, reply, writes


def should_turn_on(rules, both):
    """The rule we fixed before the test: at most 2 wrong, AND more correct than the rules alone."""
    return both["wrong"] <= MAX_WRONG and both["correct"] > rules["correct"]


def grade(expected, intent):
    if intent == expected:
        return "correct"
    return "asked again" if intent == "unsure" else "wrong"


async def main():
    load_dotenv(ROOT / ".env")
    settings = {"key": os.getenv("LLM_API_KEY"), "url": os.getenv("LLM_BASE_URL") or Settings.llm_base_url,
                "model": os.getenv("LLM_MODEL") or Settings.llm_model}
    if not settings["key"]:
        sys.exit("LLM_API_KEY is not set in .env")
    lines = [json.loads(line) for line in open(ROOT / "tests" / "unclear_messages_round2.jsonl", encoding="utf-8")]
    recorder = Recorder()
    ai = AiFallback(settings["key"], settings["url"], settings["model"], transport=recorder)
    rules, both, times, rule_times, writes = collections.Counter(), collections.Counter(), [], [], 0

    print(f"model {settings['model']}\n\n{'lang':<9}{'expected':<10}{'AI said':<10}{'result':<13}{'time':>6}")
    for number, line in enumerate(lines):
        if number:
            await asyncio.sleep(SECONDS_BETWEEN_CALLS)
        intent, seconds, _, _ = await ask(line["text"], None)
        rules[grade(line["expected"], intent)] += 1
        rule_times.append(seconds)
        intent, seconds, _, wrote = await ask(line["text"], ai)
        result = grade(line["expected"], intent)
        both[result] += 1
        times.append(seconds)
        writes += wrote
        failed = "" if recorder.calls[-1]["status"] == 200 else f"  (HTTP {recorder.calls[-1]['status']})"
        print(f"{line['language']:<9}{line['expected']:<10}{intent:<10}{result:<13}{seconds:>5.2f}s{failed}", flush=True)

    print(f"\n{'':<12}{'correct':>9}{'wrong':>8}{'asked again':>13}{'average time':>14}")
    for name, counts, seconds in (("rules only", rules, rule_times), ("rules + AI", both, times)):
        print(f"{name:<12}{counts['correct']:>9}{counts['wrong']:>8}{counts['asked again']:>13}{sum(seconds) / len(seconds):>13.2f}s")
    print("DECISION:", "turn the AI ON" if should_turn_on(rules, both) else "leave the AI OFF")
    print(f"slowest AI answer {max(times):.2f}s, TMS writes without a yes: {writes}")
    usage = [call["usage"] for call in recorder.calls if "usage" in call]
    if usage:
        print("average tokens:", *(f"{name} {sum(u.get(name, 0) for u in usage) / len(usage):.0f}" for name in ("prompt_tokens", "completion_tokens")))
        print("limits:", recorder.calls[-1]["limits"])

    print("\nExact text sent, 5 examples (original -> sent):")
    for number in (0, 7, 14, 20, 24):
        print(f"  {lines[number]['text']}\n    -> {recorder.calls[number]['sent']}")

    print("\nFailures, on the real provider:")
    private = "mera naam Sunita Sharma hai, kuch samajh nahi aaya"
    for name, broken in (("wrong key", AiFallback("wrong-key", settings["url"], settings["model"], transport=recorder)),
                         ("timeout", AiFallback(settings["key"], settings["url"], settings["model"], transport=recorder, timeout=0.05))):
        intent, seconds, reply, _ = await ask(private, broken)
        print(f"  {name}: HTTP {recorder.calls[-1]['status']}, intent={intent}, {seconds:.2f}s, reply: {reply}")
    print(f"    sent: {recorder.calls[-1]['sent']}")


if __name__ == "__main__":
    asyncio.run(main())
