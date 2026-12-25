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
| `LLM_API_KEY` | empty | Turns on the AI fallback. Empty = rules only |
| `LLM_BASE_URL`, `LLM_MODEL` | Groq, `openai/gpt-oss-120b` | Any OpenAI-compatible host |
| `DEMO_LIMIT_PER_HOUR` | `20` | Demo chats per hour, for all visitors together |
| `DEMO_MESSAGES_PER_CHAT` | `40` | Customer messages in one demo chat |
| `DEMO_MESSAGES_PER_VISITOR` | `60` | Customer messages per visitor per hour, over all demo chats |

## Feature status
> **TODO before submitting:** the texts of M1-M6, G1-G2 and the bonus are not in this repo, so the ID column is empty.
> The features below come from the client brief and the discovery note. Match each one to its ID.

| ID | Feature | Status | Notes |
|---|---|---|---|
| | Poll the NDR feed without duplicates | Done | Every 5 minutes when `POLL_ENABLED=true` |
| | Receive NDRs by webhook | Not done | Polling is the source of truth, because the webhook drops events |
| | A chat flow for each of the five failure reasons, in 4 languages | Done | Tamil in English letters is understood and answered in Tamil script |
| | New slot, corrected address, online payment, return | Done | Saved only after a clear yes |
| | Safe TMS writes, no double booking | Done | One idempotency key per decision, then a read-back |
| | STOP | Done | Works at once in every state. Checked before bot, desk and reminder messages |
| | No promises of refunds, discounts or free delivery | Done | Fixed templates with a test. Desk staff can still type anything |
| | No phone or address in AI prompts and logs | Done | See Privacy in [ARCHITECTURE.md](ARCHITECTURE.md) |
| | One reminder, then the desk | Done | Survives a restart without sending twice |
| | Desk console: live list, filters, takeover, timeline | Done | One shared login for the whole desk |
| | Metrics | Partial | Counts fixes the TMS confirmed, not delivered parcels. The sandbox does not simulate delivery |
| | Cost per rescued shipment | Partial | [Formula](docs/cost.md) only. Prices are not filled in |
| | Reach customers on a real channel (WhatsApp) | Not done | Web chat only. Nothing sends the chat link to a real customer yet |
| | Voice calls | Not done | Out of scope |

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
- **What the 300 check:** the right write with the right details, no write before the yes, the reply language, and silence after STOP.
  They run on a fake TMS with rules only (no AI).
- **Live:** `live_check.py` plays 5 chats on the deployed app and reads the real sandbox after each one: 5/5.

## Known limits
- **No real messaging channel.** "Sending" means saving a message that the web chat shows.
- **"Rescued" means a confirmed fix,** not a delivered parcel.
- **One server process.** The rate limiter, the chat locks, the wrong-login counter and the visitor limit are in memory.
- **The AI sees very little.** Unknown words are hidden from it, so it often stays unsure, and the customer gets a question instead.
- **One gap in hiding names from the AI:** a name that is also a normal word, like "Good", is hidden only after a phrase like
  "my name is", or when it is the name on the parcel. No name in the client's 2,000 events is such a word.
- **Real landmarks like "Discount Store" are refused,** because our confirmation would repeat the word.
- **Demo limits:** people behind one router share an address, so they share the visitor limit.
- **Eval endpoints have no login.** Turn them off after testing.
- **Database changes:** the app can add new tables, but not new columns to old ones.
- **Railway's own request logs** may show the secret chat links. We hide them only in our own log.
- **Message hours** (when we may write to customers) are not limited. To agree with the client.

## AI usage log (draft, please check)
**AI in the product:** optional, off without `LLM_API_KEY`. It only names an intent when our rules are unsure. It cannot write to
the TMS, say yes for a customer, or write a reply. **TODO:** say whether the key is set on the live app.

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

Mistakes the AI made are in the [build log](docs/build-log.md), marked "Bug (mine)".
