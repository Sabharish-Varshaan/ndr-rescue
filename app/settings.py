"""Settings read from environment variables (and .env when running locally)."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    database_url: str
    tms_base_url: str
    tms_api_key: str          # default tenant; may be empty
    phone_hash_salt: str
    poll_enabled: bool
    poll_interval_seconds: float
    poll_page_delay_seconds: float
    poll_per_page: int
    eval_enabled: bool = False
    llm_enabled: bool = True   # passed our second test (README). Set LLM_ENABLED=false to switch it off
    llm_api_key: str = ""      # the AI needs this too
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-120b"
    llm_daily_limit: int = 90   # AI calls in any 24 hours, for the whole app
    console_user: str = ""      # the console stays closed until all three of these are set
    console_password: str = ""
    session_secret: str = ""    # signs the login cookie
    demo_limit_per_hour: int = 20
    demo_messages_per_chat: int = 40
    demo_messages_per_visitor: int = 60  # per hour, over all demo chats of one address
    outreach_limit: int = 50    # how many old backlog NDRs we open chats for, in total
    reminder_after_minutes: float = 120

    def __repr__(self):
        # Never show secrets if settings get printed.
        return f"Settings(database_url=..., tms_base_url={self.tms_base_url!r}, poll_enabled={self.poll_enabled})"


def load_settings():
    load_dotenv()
    salt = os.getenv("PHONE_HASH_SALT", "")
    if not salt:
        raise RuntimeError("PHONE_HASH_SALT must be set")
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./ndr.db"),
        tms_base_url=os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net"),
        tms_api_key=os.getenv("TMS_API_KEY", ""),
        phone_hash_salt=salt,
        poll_enabled=_bool(os.getenv("POLL_ENABLED", "false")),
        poll_interval_seconds=float(os.getenv("POLL_INTERVAL_SECONDS", "300")),
        # 4 s between pages = at most 15 poller calls a minute, leaving 13 of 28 for customer replies.
        poll_page_delay_seconds=float(os.getenv("POLL_PAGE_DELAY_SECONDS", "4")),
        poll_per_page=int(os.getenv("POLL_PER_PAGE", "100")),
        eval_enabled=_bool(os.getenv("EVAL_ENABLED", "false")),
        llm_enabled=_bool(os.getenv("LLM_ENABLED", "true")),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_base_url=os.getenv("LLM_BASE_URL") or Settings.llm_base_url,
        llm_model=os.getenv("LLM_MODEL") or Settings.llm_model,
        llm_daily_limit=int(os.getenv("LLM_DAILY_LIMIT", "90")),
        console_user=os.getenv("CONSOLE_USER", ""),
        console_password=os.getenv("CONSOLE_PASSWORD", ""),
        session_secret=os.getenv("SESSION_SECRET", ""),
        demo_limit_per_hour=int(os.getenv("DEMO_LIMIT_PER_HOUR", "20")),
        demo_messages_per_chat=int(os.getenv("DEMO_MESSAGES_PER_CHAT", "40")),
        demo_messages_per_visitor=int(os.getenv("DEMO_MESSAGES_PER_VISITOR", "60")),
        outreach_limit=int(os.getenv("OUTREACH_LIMIT", "50")),
        reminder_after_minutes=float(os.getenv("REMINDER_AFTER_MINUTES", "120")),
    )
