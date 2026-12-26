# Architecture

One Python process (FastAPI) serves the pages, runs the chat agent and runs two background tasks.
Postgres stores everything that must survive a restart.

```mermaid
flowchart LR
    Customer["Customer, web chat"] --> Web["web.py, demo limits"]
    Desk["NDR desk, console"] --> Console["console.py, login"]
    Tests["Eval scripts"] --> Eval["eval_api.py"]

    subgraph App["One FastAPI process"]
        Web --> Agent["agent.py, one lock per chat"]
        Eval --> Agent
        Console --> DeskActions["desk.py, take over and check again"]
        DeskActions --> Agent
        Poller["poller.py and outreach.py"] --> Agent
        Reminders["reminders.py"] --> Agent
        Agent --> Rules["understand.py, slots.py, address.py"]
        Agent --> Replies["replies.py, fixed templates"]
        Agent --> Mask["ai_fallback.py, allowed words only"]
        Agent --> Writes["writes.py, idempotency keys"]
        Writes --> Client["tms_client.py, rate limit and retries"]
        Poller --> Client
    end

    Mask -. "only if rules are unsure" .-> LLM["AI provider (Groq)"]
    Client --> TMS["Dellivery TMS"]
    Agent --> DB[("Postgres")]
    Writes --> DB
```

## Life of one message
A customer in a chat about a missed delivery writes "kal shaam".

1. `web.py` finds the chat from the secret token in the link. A wrong token gets a 404. Demo chats also check the message limits.
2. `agent.open_turn` takes the lock for this chat, so the bot, the desk and the reminder never act at the same time.
3. The message is saved. If this customer said STOP before, we stop here and stay silent.
4. `understand.py` turns the text into one intent with our own rules: here a slot, tomorrow evening.
   Only if the rules are unsure, and the message cannot hold an address, may the AI name the intent.
   If the AI is unsure too, the customer gets a clarifying question.
5. `slots.py` checks the date: today to 3 days ahead in Indian time, never a Sunday.
6. The draft is saved, and the bot asks "is this correct?" in the customer's language. **Nothing is in the TMS yet.**
7. The customer writes "haan". `writes.py` saves a `tms_writes` row with a new idempotency key, and only then calls the TMS.
8. The TMS confirms. The bot says it is done, and the timeline gets an event without personal data.

STOP is the exception. It needs no second yes. Our own list is updated first, so the silence holds even if the TMS is down.

## Two timelines in the console
Our own events come from the database. The TMS's events are read when the desk opens a parcel, and kept in memory for 60 seconds.
The page opens without waiting. The first refresh asks the TMS, for at most 3 seconds. If the TMS is slow or down, the page still
works and says that the TMS events are missing.

## Data model
| Table | One row is | Worth knowing |
|---|---|---|
| `tms_tenants` | One TMS API key | The key is stored as it is, because we must send it. Never logged or shown |
| `shipments` | One parcel | Unique per tenant and AWB, so polling twice adds nothing |
| `conversations` | One chat | State: open, confirming, done, closed or opted_out. Also the human takeover mark |
| `chat_drafts` | What we are agreeing right now | Survives a restart |
| `chat_info` | The secret link and the source | Source: pilot, demo or eval |
| `messages` | One message | The only place that keeps what customers typed, apart from details saved in a draft, a write or the shipment |
| `events` | One step in the timeline | Only added, never changed. No personal data |
| `tms_writes` | One planned change in the TMS | Holds the idempotency key, and the status pending, done, failed or unknown |
| `opt_outs` | One phone that said STOP | Only a salted hash, unique per tenant |
| `outreach_starts` | Where the old backlog ended | Lets us tell old NDRs from new ones after a restart |

`chat_drafts`, `chat_info` and `outreach_starts` are separate tables because `create_all` adds new tables but never new columns.

## When a TMS response is lost
The danger: the TMS saved a booking, the answer got lost, and a careless retry books twice.

```mermaid
sequenceDiagram
    participant A as Agent
    participant D as Database
    participant T as TMS
    A->>D: Save the write with a new key (pending)
    A->>T: Book, with the key
    T--xA: Saved, but the answer is lost
    A->>T: Try again with the SAME key
    alt The TMS answers
        T-->>A: The old answer, no second booking
        A->>D: done
    else All retries fail
        A->>T: Read the shipment
        alt Date and slot match
            A->>D: done
        else The shipment shows no change
            A->>D: failed, the desk is flagged
        else The read fails too
            A->>D: unknown, the desk is flagged
        end
    end
```

- **After a crash** the row is still there with its key, so the same request reuses it.
- **While a result is unknown** the customer hears "could not confirm yet", never "done".
- **"Check again"** in the console sends the same key. If it works, the customer is told, unless they opted out.
- **A new choice** for the same action waits until the older unknown write is settled. The old result gets its own event, `OLD_WRITE_SETTLED`.
- **An old booking** is not sent again if a later return was confirmed, and the other way round.

## Privacy
| Data | Where it stays | How |
|---|---|---|
| Typed names, addresses, numbers | Never in the AI prompt | The AI sees only words from our own list (`safe_words.py`). Everything else is `[hidden]` |
| Messages about an address | Never sent to the AI | No AI in address-issue chats, while an address is collected or confirmed, or when a message has a digit or a place word |
| Phone on the STOP list | Salted hash | The plain phone stays in `shipments`. The console shows the last 4 digits |
| Chat links | Hidden in our own log | A log filter writes `/chat/***` |
| Database values and invalid input | Not in logs or error answers | `hide_parameters`, and our own 422 answer |
| The TMS's event details | Not read from the timeline | They can hold an address. The console shows only the event name and time, labelled "TMS" |
| TMS keys | Database only | Never in a log, a page or an error |

Limits: the desk sees names and addresses, because it needs them. The database stores them in plain text, and nothing deletes old data yet.

## The AI fallback
It is on, after its second test with the real provider ([both results](README.md#the-ai-test)): 12 correct, 0 wrong, 13 asked again.
The first version got 8 of 25 wrong, so it stayed off until it passed a rule we fixed in advance. `LLM_ENABLED=false` switches it off. These rules hold:

| Rule | How |
|---|---|
| It only names an intent | One of 7 labels, as JSON: slot, prepaid, return, discount, already received, needs time, unsure |
| It never confirms anything | A guess at the "is this correct?" step only repeats the question |
| It never decides STOP, abuse, yes or no | It has no such labels. Only our rules decide those |
| It never blocks the chat | 6 seconds at most, no retry. Any problem gives the clarifying question |
| It respects the provider's limits | After a 429 it pauses for as long as the provider asks, at least a minute. At most 90 calls in 24 hours, counted in the database |

## Trade-offs
| We chose | Instead of | We gain | We pay |
|---|---|---|---|
| Rules first, AI only as a helper | AI for every message | Same answer every time, no address leaves us, no AI cost when the rules are sure | New wordings need new rules |
| AI on only after passing a test | Turning it on and hoping | We know how often it was wrong | It often stays unsure, so the customer is asked again |
| Fixed reply templates | AI-written replies | No accidental promises | Less natural talk |
| A list of allowed words | A list of names to hide | An unknown name is hidden by default | The AI gets less to work with |
| Polling every 5 minutes | Webhook | No lost NDRs | Up to 5 minutes later, plus the time of the poll |
| One process, limits in memory | Redis and workers | Simple to run and explain | Cannot add servers yet |
| Always ask for a yes | Save at once | No wrong bookings | One more message |
| Pages from the server, refreshed every few seconds | React and WebSockets | Little code | A few seconds of delay |

## What changes at 2,000 brands
This is a plan. None of it is built or load-tested.

**What the numbers say**
- One key allows 30 calls a minute, and we use 28. That is 40,320 calls a day, for polling and chats together.
- A slot, prepaid or return fix needs at least 1 call. An address fix needs at least 2 (pincode check, then save).
- Our poller leaves 13 of the 28 calls each minute for customers.
- **First question for the client:** is there one key per brand, or one for all? With one key, this limit is the first thing to break.

| Today | Problem at that size | Change |
|---|---|---|
| Rate limiter in memory | Every server would count alone | A shared limiter (for example Redis), with customer replies ahead of polling |
| Chat locks in memory | Two servers could answer one chat | A lock in the database or Redis |
| Poller, outreach and reminders inside the web app | Two servers would do the work twice | Separate workers with a job queue |
| The poller reads one tenant, every page, every time | Slow, and uses up the limit | Poll per key on a schedule, and use the webhook as an early signal |
| Metrics load every chat into memory | A slow console | Count in SQL, or keep daily totals |
| Few database indexes | Slow lists | Indexes for the common filters |
| `create_all` | Cannot change old tables | A migration tool such as Alembic |
| One console login | Everyone sees every brand | Users, roles and a filter per brand |
| Login and visitor counters in memory | Reset on restart, counted per server | Move to shared storage |
| Personal data kept forever, keys in plain text | A bigger risk | Encrypt the keys, and agree how long data is kept |
| Web chat | Customers do not know the link | An approved messaging channel |
