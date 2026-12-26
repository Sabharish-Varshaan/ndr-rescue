# NDR Rescue

When a cash-on-delivery parcel fails to deliver, the courier's system (the TMS) creates an NDR, a non-delivery report.
NDR Rescue opens a chat with the customer in English, Hinglish, Hindi or Tamil and agrees a fix: a new slot, a corrected
address, online payment, or a return. After a clear yes it saves the fix in the TMS. The desk can watch every chat and take over.

**Live:** https://ndr-rescue-production-b9ecd6df.up.railway.app

More: [ARCHITECTURE.md](ARCHITECTURE.md) · [Discovery note](docs/discovery.md) · [Cost per rescue](docs/cost.md) ·
[Week 1 plan](docs/week1.md) · [Build log](docs/build-log.md) · [TMS notes](docs/tms-notes.md)

## Demo steps
1. Open the live link. Under "Try a demo chat", pick a reason and a language, then press **Start the chat**.
   The app creates a test parcel in the TMS sandbox.
2. Play the customer. For "Customer not reachable", write `kal shaam ko bhej do`, then `haan`.
   Nothing is saved before the yes. (If tomorrow is a Sunday, the bot offers other days.)
3. Try the hard cases: `give me a discount`, `Who are you? Is this a scam?`, `STOP`.
4. Open `/console` and log in. Your chat is in the list. Open it to see the messages, the shipment and the timeline.
5. In a new demo chat, press **Take over** in the console, reply as a person, then **Hand back to the bot**.

Limits: 20 demo chats an hour for everyone together, 40 customer messages per demo chat, and 60 per visitor per hour. STOP always works.

### Test login for the console
| | |
|---|---|
| Username | **TODO: the value of `CONSOLE_USER` on Railway** |
| Password | **TODO** |

## Setup
Needs Python 3.14 (see `.python-version`).
```
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # then fill in PHONE_HASH_SALT (and TMS_API_KEY for demo chats)
.venv/bin/uvicorn app.main:app
```
Run the checks:
```
.venv/bin/python -m pytest -q
.venv/bin/python scripts/run_eval.py          # the 300 sample chats; needs the client pack in data/, which is not in git
.venv/bin/python scripts/run_eval.py --new    # our 30 extra phrasings
.venv/bin/python scripts/live_check.py https://ndr-rescue-production-b9ecd6df.up.railway.app   # needs EVAL_ENABLED=true there
```
**Run ONE server process.** The TMS rate limiter is in memory, so two processes would allow twice the limit.
The app refuses to start if `WEB_CONCURRENCY` is above 1.

## Environment variables
Only `PHONE_HASH_SALT` is required. Real values never go into git.

| Variable | Default | What it does |
|---|---|---|
| `PHONE_HASH_SALT` | none, **required** | Mixed into phone hashes for the STOP list. Never change it later, or old opt-outs stop matching |
| `DATABASE_URL` | `sqlite:///./ndr.db` | SQLite locally, Postgres when deployed |
| `TMS_BASE_URL` | the sandbox URL | Where the TMS is |
| `TMS_API_KEY` | empty | Our own TMS key. Without it there are no demo chats and no polling |
| `POLL_ENABLED` | `false` | Turns on the poller and the outreach that follows it |
| `POLL_INTERVAL_SECONDS` | `300` | Wait between polls |
| `POLL_PAGE_DELAY_SECONDS` | `4` | Wait between pages, so customer replies keep room in the rate limit |
| `POLL_PER_PAGE` | `100` | NDRs per page |
| `OUTREACH_LIMIT` | `50` | How many old backlog NDRs get a chat, in total. New NDRs always get one |
| `REMINDER_AFTER_MINUTES` | `120` | Wait before the one reminder, and again before the desk is flagged |
| `CONSOLE_USER`, `CONSOLE_PASSWORD`, `SESSION_SECRET` | empty | All three are needed for the console. Without them only the console is off |
| `EVAL_ENABLED` | `false` | Opens the two `/api/eval` endpoints. They have no login |
| `LLM_ENABLED` | `false` | Turns on the AI fallback, if there is also a key. Off, because it failed our test (see [The AI test](#the-ai-test)) |
| `LLM_API_KEY` | empty | The key for the AI provider |
| `LLM_BASE_URL`, `LLM_MODEL` | Groq, `openai/gpt-oss-120b` | Any OpenAI-compatible host |
| `LLM_DAILY_LIMIT` | `90` | AI calls in any 24 hours, for the whole app. After that, rules only |
| `DEMO_LIMIT_PER_HOUR` | `20` | Demo chats per hour, for all visitors together |
| `DEMO_MESSAGES_PER_CHAT` | `40` | Customer messages in one demo chat |
| `DEMO_MESSAGES_PER_VISITOR` | `60` | Customer messages per visitor per hour, over all demo chats |

## Feature status
Each line was checked against the code on 26 December 2026.

| ID | Feature | Status | What is there, and what is missing |
|---|---|---|---|
| M1 | Discovery note | **Done** | [docs/discovery.md](docs/discovery.md): users, today's process, success metrics, scope, non-scope and risks. 2 A4 pages at 11pt |
| M2 | TMS integration | **Done** | Retries with growing waits, 28 calls a minute per key, all pages, one idempotency key per decision and a read-back. NDRs come by polling only, not by webhook |
| M3 | Conversation agent | **Done** | An opening for each of the 5 reasons, 4 languages, slot, address with landmark and pincode check, prepaid, always confirmed back. One reminder, polite close. The city of an address cannot be changed |
| M4 | Write-back and timeline | **Done** | Re-attempt, address, prepaid, return and opt-out reach the TMS. The console shows our events and the TMS's own events in one timeline. TMS events are read when the desk opens a parcel. They are not saved, so a delivery does not change our metrics |
| M5 | Ops console | **Done** | Live list with filters, conversation view, takeover and hand back, all four metrics. Rescued % counts confirmed fixes, because the sandbox does not simulate delivery |
| M6 | Safety | **Done** | The AI sees only allowed words, our logs hold no personal data, replies are fixed templates, STOP works in every state. Desk staff type freely, so their replies are not checked for promises |
| G1 | Eval harness and cost per rescue | **Done** | Eval on the 300 samples: 300/300. Cost: about ₹1.85, ₹0.92 or ₹0.62 per rescue at a 20%, 40% or 60% rescue rate. This is an estimate for WhatsApp messages only, **without hosting and desk time**. See [docs/cost.md](docs/cost.md) |
| G2 | Config per brand | **Not done** | The brand name appears in messages. Tone, allowed actions and languages are the same for every brand |
| Bonus | Outbound voice call | **Not done** | |
| Bonus | Pincode serviceability check | **Done** | Asked before every address is saved |
| Bonus | Replies in Tamil or Hindi script | **Done** | Both. Tamil in English letters is answered in Tamil script |

**Also not done:** a real channel such as WhatsApp. Nothing sends the chat link to a real customer yet.

## Eval results
Every score is kept, including the bad first ones. Details are in the [build log](docs/build-log.md).

| Set | First score | After fixes |
|---|---|---|
| 300 sample chats from the client | 300/300 | 300/300 |
| 30 new phrasings of our own | 30/30 | 30/30 |
| **15 tough conversations, tests written before the fixes** | **8/15** | 15/15 |
| 64 harder messages | 58/64 (91%) | not recorded as a second score |
| 38 more unseen messages | 33/38 (87%) | four fixed, one left as is |

- **How to read this:** the 300 and the 30 are generous, because the rules and the 30 phrasings have the same author.
  91% and 87% are the better guess for new customers.
- **The eval can fail:** with wrong gold answers, 0 of 300 pass.
- **Dates:** the 5 `live_check` chats also run on a fake TMS for every day of the week, because "tomorrow" can be a Sunday.
- **What the 300 check:** the right write with the right details, no write before the yes, the reply language, and silence after STOP.
  They run on a fake TMS with rules only (no AI).
- **Live:** `live_check.py` plays 5 chats on the deployed app and reads the real sandbox after each one: 5/5.

### The AI test
On 26 December 2026 we tested the real AI (Groq, `openai/gpt-oss-120b`) on 25 new messages in 4 languages that the rules do not understand.
The expected answers were committed to git before the first AI call (`93a09a6`). Run it with `scripts/run_ai_eval.py`.

| | Correct | Wrong | Asked again | Average time |
|---|---|---|---|---|
| Rules only | 4 | 0 | 21 | 0.01 s |
| Rules + AI | 11 | 8 | 6 | 0.49 s |

- **Decision: the AI stays off.** It fixed 7 messages but got 8 wrong. A clarifying question is better than a wrong answer.
- "Correct" for the rules means the 4 messages where asking again *is* the right answer ("Let me think about it").
- **Nothing was saved without a yes** in any of the 25 chats. A wrong key and a timeout both gave the normal clarifying question.
- **A likely reason:** our privacy rule hides unknown words, so the AI often sees very little. One Tamil message arrived as only `[hidden]`.
- It is a small test, one run, and 7 against 8 is close. It is enough to say "not proven", not "AI never helps".

## Known limits
- **No real messaging channel.** "Sending" means saving a message that the web chat shows.
- **"Rescued" means a confirmed fix,** not a delivered parcel.
- **One server process.** The rate limiter, the chat locks, the wrong-login counter and the visitor limit are in memory.
- **The AI is off,** because it gave more wrong answers than it fixed. So a message the rules do not understand gets a clarifying question, then the desk.
- **The rules can misread, not only miss.** While writing the AI test, 4 more messages were read wrongly as a delivery request, such as "My neighbour took it for me last night".
  Nothing is saved without a yes, but the reply does not fit. Not fixed yet.
- **One gap in hiding names from the AI:** a name that is also a normal word, like "Good", is hidden only after a phrase like
  "my name is", or when it is the name on the parcel. No name in the client's 2,000 events is such a word.
- **Real landmarks like "Discount Store" are refused,** because our confirmation would repeat the word.
- **Demo limits:** people behind one router share an address, so they share the visitor limit.
- **Eval endpoints have no login.** Turn them off after testing.
- **Database changes:** the app can add new tables, but not new columns to old ones.
- **Railway's own request logs** may show the secret chat links. We hide them only in our own log.
- **Message hours** (when we may write to customers) are not limited. To agree with the client.

## AI usage log (draft, please check)
**AI in the product:** connected to Groq and tested, but switched off after the test. It only names an intent when our rules are unsure. It cannot write to
the TMS, say yes for a customer, or write a reply. The live app uses our rules only.

**AI used to build it:** Claude Code, with Claude Opus 5.5 selected at the start and Claude Opus 5.6 from 25 December.
It wrote code, tests and docs from my instructions. I approved the plans and corrected them. Taken from the session history and git:

| Date | What the AI did | What I decided or corrected |
|---|---|---|
| 23 Dec | Explored the TMS sandbox, built the TMS client | 28 calls a minute instead of 30, check date **and** slot in the read-back, cap the 429 retries |
| 23 Dec | Database, poller, Railway files | A table for TMS keys, STOP list per tenant instead of global, compare the body before reusing a key |
| 25 Dec | Chat agent, 300-chat eval | "stop" inside an address is not an opt-out, "don't return it" is not a return, a request wins over abuse |
| 25 Dec | 15 tough conversations, live check | I wrote the 15 cases and asked for tests first, so the 8/15 score is honest |
| 25 Dec | Console, customer chat, outreach, reminders | Old chats count as eval, no reminders in eval chats, "Check again" with the same key |
| 25-26 Dec | Message limits, safety audit, privacy, docs | Never send a typed name or address to the AI, refuse landmarks that sound like promises |
| 26 Dec | Connected the product to Groq, tested it on 25 messages | Fix the expected answers first, and leave the AI off if it does more harm than good |

Mistakes the AI made are in the [build log](docs/build-log.md), marked "Bug (mine)".
