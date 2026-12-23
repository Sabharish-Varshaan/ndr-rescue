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
