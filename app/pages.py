"""Shared page helpers: render a template with safe headers, and format values for people."""

from datetime import timezone
from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.slots import IST

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")  # escapes every {{ value }} in .html files

REASONS = {
    "CUSTOMER_NOT_REACHABLE": "Customer not reachable",
    "ADDRESS_ISSUE": "Address issue",
    "FUTURE_DELIVERY_REQUESTED": "Asked for later delivery",
    "CUSTOMER_REFUSED": "Customer refused",
    "COD_NOT_READY": "Cash not ready",
}
LANGUAGES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi", "ta": "Tamil"}

HEADERS = {
    # Only our own files may load, and no script inside the HTML may run. A second wall behind the escaping.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "img-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",  # chat links are secret, so never pass them on
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex",
    "Cache-Control": "no-store",
}


def page(request, name, status_code=200, **values):
    return templates.TemplateResponse(request, name, values, status_code=status_code, headers=HEADERS)


def ist_time(value):
    """A database time as Indian time. SQLite forgets the time zone, so a time without one is UTC."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(IST).strftime("%d %b, %H:%M")


def mask_phone(phone):
    """Keep only the last 4 digits."""
    return f"•••••• {phone[-4:]}" if phone else "none"


def duration(seconds):
    if seconds is None:
        return "–"
    if seconds < 60:
        return f"{seconds:.0f} s"
    if seconds < 3600:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


templates.env.filters.update(ist=ist_time, mask_phone=mask_phone, duration=duration)
templates.env.globals.update(REASONS=REASONS, LANGUAGES=LANGUAGES)
