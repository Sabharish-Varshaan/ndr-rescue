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
