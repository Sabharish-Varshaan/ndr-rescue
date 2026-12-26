# Build log

## 2026-12-23: scripts/explore_tms.py
- **Bug:** `httpx` not installed (ModuleNotFoundError).
  **Fix:** created `.venv`, installed `httpx` + `python-dotenv`, pinned in `requirements.txt`.
- **Bug:** the phone-masking regex `\+?\d[\d\s-]{8,}\d` also masked dates like `2026-12-24`, because they are digits and dashes.
  **Fix:** match only Indian mobiles: `(\+91[\s-]?)?\b[6-9]\d{9}\b`.
- **Bug:** pincode `000000` was meant to be the "invalid" test, but the API said `valid: true`.
  `110001` was valid but not serviceable.
  **Fix:** use `12345` (wrong length) as invalid and `400013` as serviceable.
- **Bug:** test NDRs were created with `customer_unavailable`, a code that does not exist (real codes are UPPERCASE).
  The API accepted it anyway. **Fix:** use `CUSTOMER_NOT_REACHABLE`.
- **Note:** we could not see the Sunday error, because on a Wednesday the next Sunday is outside the 3-day window (got `BAD_DATE` range error instead).

## 2026-12-23: scripts/explore_writes.py
- **Bug:** a one-off script in the scratchpad got 401 UNAUTHORIZED. `load_dotenv()` searches for `.env`
  starting from the script's folder, not the current folder. **Fix:** `load_dotenv(".env")`.
- **Bug (mine):** a broken `head -0` command re-started the explore script, which may have created
  one extra sandbox test NDR. Harmless, but note: save output to a file instead of re-running.
- **Finding:** timeline `detail` for `ADDRESS_UPDATED` holds the raw address, so it must never be logged.

## 2026-12-23: app/tms_client.py + tests
- **Bug:** pytest-asyncio warned that `asyncio_default_fixture_loop_scope` was unset.
  **Fix:** set it to `function` in `pytest.ini`.
- **Design note:** the fake TMS first parsed the POST body by building a second `httpx.Request`,
  which was confusing. **Fix:** `json.loads(request.content)`.

## 2026-12-23: database + FastAPI app
- **Bug (mine):** a copy-paste left `mapped_column(Text, repr=False) if False else ...` in `TmsTenant.key`.
  It worked, but was nonsense. **Fix:** plain `mapped_column(Text)`. `__repr__` hides the key instead.
- **Finding:** re-booking with a new key and a different slot *replaces* `next_attempt`, but adds a
  second timeline event (see tms-notes.md). Count bookings from `next_attempt`, not the timeline.
- **Design:** `opt_outs` are unique per `(tenant_id, phone_hash)`, not global, because every sandbox
  key has a copy of the same customers. A global STOP would block later eval runs.
- **Design:** if an older write is still `unknown` after settling, `start_write` raises
  `WriteNotSettled` instead of starting a new write. We must not stack a second change on top of an unknown one.
- **Known warning:** Starlette warns that its TestClient will move to `httpx2`. This comes from the library; no action yet.

## 2026-12-23: Railway deployment prep
- Added `railway.json` (start command, `/health` check, 1 replica) and `.python-version` (3.14.7).
- Moved the Postgres URL rewrite into `normalize_database_url` so it can be tested. Both `postgres://`
  and `postgresql://` become `postgresql+psycopg://`. Without this, SQLAlchemy looks for psycopg2, which we don't install.
- Added `pool_pre_ping=True`: Postgres closes idle connections, and without it the first request after a quiet spell fails.
- **Bug (mine):** an earlier `.gitignore` append was glued to the `CLAUDE.MD` line. Removed `CLAUDE.MD` and tidied it.

## 2026-12-25: the chat agent
- **Finding:** all sandbox test NDRs share one phone number. Our STOP list works by phone, so one STOP test would
  have silenced every later test chat. **Fix:** chats opened by the eval endpoint check STOP per shipment.
- **Finding:** the poller polled every saved tenant, so eval keys (2,000 NDRs each) would lose their rate limit to polling.
  **Fix:** `run_poller` polls only our own `TMS_API_KEY` tenant.
- **Bug:** "I have no cash today, come tomorrow" gave two days, and "this evening" gave no day. Both were regex
  look-aheads that did not fit the space after the word. **Fix:** moved the space inside the look-ahead.
- **Bug:** the Hindi full stop "।" lies inside the Hindi letter range, so "नहीं चाहिए।" did not match "नहीं चाहिए".
  **Fix:** `normalize` turns it into ".".
- **Bug:** "Stop, wait. Deliver on Wednesday" opted the customer out. **Fix:** a sentence that is only "stop" counts
  as an opt-out only when the message holds no request.
- **Bug:** "Please return my call" was a parcel return, and "no need of online payment" switched to prepaid.
  **Fix:** "return my call" is excluded, and "no need of" is a negation.
- **Bug:** "ye maine nahi mangwaya", "कुछ कम करो दाम" and "மெசேஜ் பண்ணாதீங்க" were not understood. **Fix:** added the words.
- **Bug (found on the live sandbox):** "Paytm chalega?" got an English reply. **Fix:** added "chalega" to the Hinglish words.
- **Note on scores:** the 300 samples and our 30 new phrasings both passed on the first run. But the rules and the 30
  phrasings have the same author, so that score is generous. A second batch of 64 harder messages scored 58/64 (91%)
  before fixes. That is the better guess for new customers. We also checked that the eval can fail: with wrong gold
  answers, 0 of 300 pass.

## 2026-12-25: 15 tough conversations (tests written first)
- **First score: 8 of 15.** Failed: clock times, "day after" alone, Tamil in English letters, "I'll take it",
  changing a booked slot, "already received", "who are you".
- **Clock times:** "5 baje" and "5 pm" are now turned into a slot. Without am/pm we assume daytime. "Before 5" still asks.
- **Bug:** "4-6 pm" was read as the date 4 June. **Fix:** a day/month pair may not be followed by am, pm or baje.
- **Tamil in English letters:** spelling varies, so we use word patterns, not exact words. We reply in Tamil script.
- **"My son ordered it, I'll take it":** accepting the parcel is now a delivery request. "I won't take it" is a return.
- **"Nahi ruko, subah" after a booking:** the booked day was forgotten. Now it is read back from the last saved write.
- **New intents:** "already received" flags the desk and writes nothing. "Who are you / scam?" gets a polite explanation.
- **Second probe:** 38 more unseen messages scored 33/38 (87%) before fixes. Four fixed. Left as is: "What happens if I
  return it?" gets our "should we return it?" question, which writes nothing without a yes.

## 2026-12-25: console, customer chat, outreach and reminders
- **Bug:** the reminder query failed with "returned no FROM clauses". Its "last message" subquery and the outer query both
  use the conversations table, so SQLAlchemy removed it from the subquery. **Fix:** `.correlate(Conversation)`.
- **Bug (found while planning):** the eval endpoints have no login and allowed every chat with `stop_per_shipment`. Demo chats
  use that too, so strangers could have written into them by guessing an id. **Fix:** they check `source == "eval"`.
- **Bug (found while planning):** after a takeover and hand back, a "yes" could confirm the bot's old draft.
  **Fix:** hand back clears the draft.
- **Bug (found while building):** "Check again" could re-send an old unknown booking after the customer had chosen a return.
  **Fix:** if the opposite change was confirmed later, the old one is marked `failed` (`OUTDATED`) and not sent.
- **Bug:** metric tooltips would have left the screen on a phone. **Fix:** they are as wide as their own box.
- **Design:** metrics read `tms_writes`, not `conversation.outcome`, because a later STOP overwrites the outcome.
- **Design:** chats from before the `chat_info` table have no row there. Every query reads them as `eval`.
- **Checked on Postgres too:** the tests use SQLite, so the pages, reminders and outreach were also run on a local Postgres.

## 2026-12-26: limits, real visitor address, "check again" news, safety audit
- **Bug risk:** login slowdown used the last `X-Forwarded-For` entry. Some Railway users see a second proxy there, and then
  one person's wrong logins would lock out everyone. **Fix:** use `X-Real-IP`, which Railway documents as the visitor's address.
- **Design:** demo chats allow 40 messages each and 60 per visitor per hour. STOP always works. Real customers are not
  limited, because many of them share one mobile network address. Evals are not limited.
- **Fix:** after "Check again" confirms a write, the customer gets the normal "Done!" message, unless they opted out.
  They are not told about a day that has passed, or about a booking that a later return cancelled.
- **Bug (audit):** phone numbers like "98.76.54.32.10" or with double spaces, and emails, reached the AI. **Fix:** wider mask.
- **Bug (audit):** the web server's access log held the secret chat link. **Fix:** a log filter writes `/chat/***`.
- **Bug (audit):** database errors were logged with their values (name, phone, key). **Fix:** `hide_parameters=True`.
- **Bug (audit):** a 422 answer repeated the input, even an API key. **Fix:** our own handler names only the field and the reason.
- **Bug (audit):** `TmsError` text held the TMS's own message, and `explore_writes.py` printed raw changed fields. **Fix:** left out / masked.
- **Audit, replies:** only the two "we cannot offer discounts or refunds" replies mention money. The word list in the test is longer now.
- **Known gap:** the mask cannot know a name or address that is not in the shipment ("I am Ramesh"), so that can reach the AI.

## 2026-12-26: names and addresses never reach the AI, and the docs
- **Gap closed:** the mask hid only names we knew, so "I am Ramesh" or a new address could reach the AI. **Fix:** we turned it around.
  The AI sees only words from `app/safe_words.py`. Everything else is `[hidden]`. No name, street or city in the client's 2,000 events is on that list.
- **Design:** no AI in address-issue chats, while an address is collected or confirmed, or when a message has a digit or a place word.
  The customer gets a clarifying question. The price: the AI is asked less often and knows less.
- **Bug:** the confirmation repeated a landmark like "free delivery", which looked like our promise. **Fix:** such a landmark or street is refused
  and asked for again. A real "Discount Store" is refused too.
- **Eval after the change:** 300/300 and 30/30, as before. The eval runs without the AI, so it does not measure the smaller AI input.

## 2026-12-26: feature check against M1-M6, G1-G2 and the bonus
- **Gap found (not fixed yet):** a booking is `unknown`, then the customer picks another slot. `start_write` first settles the old booking with its own key.
  If that succeeds, the TMS and `tms_writes` show it, but our timeline has no event for it. Checked with the fake TMS: 2 bookings, 1 `done` event.
- **Gap found (not fixed yet):** `docs/discovery.md` prints as 3 A4 pages, not 2.
- **Fixed in the discovery note:** it promised a check on every outgoing message, customer replies ahead of polling, and a hand-over for late dates. We built
  template tests, slow polling and "nearest valid days" instead.

## 2026-12-26: both gaps closed, and the TMS's own events in the console
- **Fixed:** settling an older unknown write now adds an `OLD_WRITE_SETTLED` event. The 2-bookings, 1-event case is a test, for a done and a failed result.
- **Fixed:** `docs/discovery.md` is 2 A4 pages (11pt text, 18 mm margins, as in the first check), by cutting words. All sections are kept.
- **New:** the console shows the TMS's events next to ours, labelled "TMS". Only the name and time are used, because the detail text can hold an address.
- **Design:** a failure is remembered for 60 seconds too. Otherwise an open page would ask a broken TMS every 4 seconds and use up the rate limit.
- **Design:** the page opens without asking the TMS. Only the refresh asks, for at most 3 seconds.

## 2026-12-26: dates on every weekday, and the message cost
- **Checked:** the 5 live_check chats on the fake TMS for all 7 weekdays, and "today" and "tomorrow" in 4 languages at 9:00 and 22:00. The offered days were always valid.
- **Bug:** after "Saturday or Monday, which one?", a customer who kept saying "yes" got the same question forever. **Fix:** a yes takes the first offered day,
  and we still ask "is this correct?" before saving.
- **Bug:** "the first one", "koi bhi", "दूसरा" or "4" were not understood after an offer, so the chat went to the desk. **Fix:** the draft remembers the offered days,
  and `pick_offered_day` reads short answers.
- **Bug:** asking for the same impossible day again and again never reached a person. **Fix:** the desk is flagged at the third time in a row. The bot keeps offering days.
- **Measured:** 817 messages from us in the 300 sample chats, 2.72 per chat. Used in `docs/cost.md`.

## 2026-12-26: the AI fallback, tested for real and left off
- **Danger found before turning it on:** at the "is this correct?" step, an AI guess like "slot" or "rto" counted as the customer repeating the request, and saved it
  without a yes. **Fix:** a guess never confirms. It only makes us ask again. The key was added on Railway on the same day, around the time this fix went live. With the
  fix, the key alone does nothing: the AI also needs `LLM_ENABLED=true`.
- **New rules:** a guessed opt-out is asked first, 6 seconds in total, no retry, a pause after a 429, at most 90 calls in 24 hours (counted in the database).
- **Test:** 25 messages the rules do not understand, expected answers committed first (`93a09a6`). Rules only: 4 correct, 0 wrong, 21 asked again.
  Rules + AI: 11 correct, 8 wrong, 6 asked again, 0.49 s on average. It fixed 7 and broke 8, so it is off: `LLM_ENABLED=false`.
- **Checked:** 2 of the 25 calls failed with HTTP 400 (`tool_use_failed`): the model tried to call a tool instead of answering. When we repeated those two messages,
  every answer was "unsure", so they do not change the result.
- **Not done on purpose:** we did not change the prompt or the word list and test again on the same 25 messages. That would only fit the test.
- **Found, not fixed:** the rules read "My neighbour took it for me last night", "Where did this message come from?" and two Tamil messages as a delivery request.
  (Correction: only one of the Tamil messages was misread. "I am out of town, deliver after I come back" really is a delivery request. So 3 misreads, not 4.)

## 2026-12-26: the misread messages, and the second AI test
- **Bug:** "My neighbour took it for me last night" was read as a delivery request, because of "night". **Fix:** `TAKEN_BY_OTHER` looks for a person near the customer plus
  a verb in the past. "My son will take it", "leave it with the guard" and "if my wife took it" do not match. The desk is flagged, nothing is written.
- **Bug:** "I will tell you tomorrow" was read as "deliver tomorrow", and "I'll think and tell you" was not understood. **Fix:** a new intent `wait`. The day after "tell you" belongs
  to "tell". If the rest of the message has a day, a slot or a delivery request, that wins.
- **Bug:** Tamil "வாங்க" (please come) also matched "வாங்கி" (bought, took), and "come" matched "where did this message come from". **Fix:** both patterns are narrower.
- **Bug (mine), caught by a test:** the first pattern missed "I'll", because our matcher needs a gap before the word and "'ll" has none.
- **Removed:** the "do you want us to stop?" question. The AI can no longer suggest an opt-out, so nothing used it.
- **Word list:** 862 to 2,042 words. Words that are also names or address parts were taken out by hand (Mani, Magan, Nana, Bina, Vera, bank). No overlap with the 2,000 events.
- **Test messages:** my first draft was thrown away before any AI call, because some lines were translations of each other or close to the old 25.
- **Second test:** answers and the on/off rule committed first (`82d33d1`). 12 correct, 0 wrong, 13 asked again, 0.43 s on average. It passed, so the AI is on. One run, no tuning after it.

## 2026-12-26: the message price is confirmed
- **Checked:** Meta's own rate card for India says ₹0.115 for utility and for service messages. `docs/cost.md` used that number already, so no result changed.
- **Mistake (mine):** `docs/cost.md` said that WATI gives ₹0.145. WATI's page says ₹0.1150. Only AiSensy gives ₹0.145, as its own price. **Fix:** corrected.
