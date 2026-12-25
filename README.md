# ndr-rescue
## Run locally
```
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # then fill in PHONE_HASH_SALT (and TMS_API_KEY)
.venv/bin/uvicorn app.main:app
.venv/bin/python -m pytest -q
```
**Run ONE server process.** The TMS rate limiter lives in memory, so `--workers 2` would allow
twice the TMS limit. The app refuses to start if `WEB_CONCURRENCY` is above 1.

## Pages
| Page | What it does |
|---|---|
| `/` | About the project, and "Try a demo chat" (needs `TMS_API_KEY`) |
| `/chat/{token}` | The customer's chat |
| `/console` | The desk: live list, metrics, takeover. Needs `CONSOLE_USER`, `CONSOLE_PASSWORD` and `SESSION_SECRET` |

With `POLL_ENABLED=true`, the poller opens chats for new NDRs and for up to `OUTREACH_LIMIT` old ones.
A quiet customer gets one reminder after `REMINDER_AFTER_MINUTES`. After the same wait again, the desk is flagged.
