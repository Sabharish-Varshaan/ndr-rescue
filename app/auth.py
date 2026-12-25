"""Console login: one user from the environment and a signed cookie. Uses only the Python standard library.

Cookie = "<expiry time>.<signature>". Anyone can read the expiry, but only we can make the
signature, so a changed cookie is refused.
"""

import hashlib
import hmac
import time

from fastapi import HTTPException, Request

COOKIE = "console_session"
SESSION_SECONDS = 12 * 60 * 60
FREE_TRIES = 5            # wrong logins before the waiting starts
MAX_WAIT_SECONDS = 300
FORGET_SECONDS = 30 * 60  # an address with no wrong login for this long starts fresh


def missing_settings(settings):
    """Names of the settings the console still needs. Empty list = the console is on."""
    needed = {"CONSOLE_USER": settings.console_user, "CONSOLE_PASSWORD": settings.console_password,
              "SESSION_SECRET": settings.session_secret}
    return [name for name, value in needed.items() if not value]


# ---------- the cookie ----------

def _sign(settings, expires):
    # The password is part of the key, so changing it logs everyone out.
    key = f"{settings.session_secret}:{settings.console_password}".encode()
    return hmac.new(key, f"console:{expires}".encode(), hashlib.sha256).hexdigest()


def make_cookie(settings, now=None):
    expires = int((now or time.time()) + SESSION_SECONDS)
    return f"{expires}.{_sign(settings, expires)}"


def cookie_is_valid(settings, cookie, now=None):
    expires, _, signature = (cookie or "").partition(".")
    if not (expires.isascii() and expires.isdigit()):
        return False
    if not hmac.compare_digest(signature.encode(), _sign(settings, expires).encode()):
        return False
    return int(expires) > (now or time.time())


def password_is_right(settings, user, password):
    """compare_digest takes the same time for every wrong guess, so timing tells an attacker nothing."""
    user_ok = hmac.compare_digest(user.encode(), settings.console_user.encode())
    password_ok = hmac.compare_digest(password.encode(), settings.console_password.encode())
    return user_ok and password_ok


# ---------- slowing down wrong logins ----------

class LoginGuard:
    """After FREE_TRIES wrong logins from one address, each new try must wait: 2 s, 4 s, 8 s ... up to 5 minutes.
    Kept in memory, which is enough because we run one process."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._wrong = {}  # address -> (number of wrong logins, time of the last one)

    def seconds_to_wait(self, address):
        count, last = self._wrong.get(address, (0, 0))
        if count < FREE_TRIES:
            return 0
        wait = min(2 ** min(count - FREE_TRIES + 1, 20), MAX_WAIT_SECONDS)
        return max(0, last + wait - self._clock())

    def wrong(self, address):
        now = self._clock()
        self._wrong = {key: value for key, value in self._wrong.items() if now - value[1] < FORGET_SECONDS}
        self._wrong[address] = (self._wrong.get(address, (0, 0))[0] + 1, now)

    def right(self, address):
        self._wrong.pop(address, None)


def client_address(request):
    """The visitor's address. Used by the login slowdown and by the demo message limit.
    On Railway, request.client is Railway's proxy, the same for everyone. The proxy puts the visitor's
    address in X-Real-IP. We do not use X-Forwarded-For, because its last entry can be another proxy.
    Without a proxy (on your laptop) there is no such header, and request.client is the visitor."""
    real = request.headers.get("x-real-ip", "").strip()
    return real or (request.client.host if request.client else "unknown")


# ---------- FastAPI dependencies ----------

def is_logged_in(request):
    settings = request.app.state.settings
    return not missing_settings(settings) and cookie_is_valid(settings, request.cookies.get(COOKIE))


def require_login(request: Request):
    """For the console's APIs: answers with an error code."""
    missing = missing_settings(request.app.state.settings)
    if missing:
        raise HTTPException(503, f"The console is off. Set {', '.join(missing)}.")
    if not is_logged_in(request):
        raise HTTPException(401, "Please log in.")


def require_login_page(request: Request):
    """For the console's pages: sends the browser to the login page, which also explains a console that is off."""
    if not is_logged_in(request):
        raise HTTPException(303, headers={"Location": "/console/login"})
