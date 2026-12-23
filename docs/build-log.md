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
