"""Console login: the cookie, the missing settings, and slowing down wrong logins."""

import dataclasses

import pytest

from app import auth
from app.auth import LoginGuard, cookie_is_valid, make_cookie
from app.main import app

CONSOLE = {"console_user": "desk", "console_password": "right-password", "session_secret": "secret"}
GOOD = {"user": "desk", "password": "right-password"}
BAD = {"user": "desk", "password": "wrong"}


def test_login_and_logout(open_app):
    client = open_app(**CONSOLE)
    assert client.get("/console", follow_redirects=False).headers["location"] == "/console/login"
    response = client.post("/console/login", data=GOOD, follow_redirects=False)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/console").status_code == 200
    client.post("/console/logout")
    assert client.get("/api/console/list").status_code == 401


def test_cookie_is_secure_behind_https(open_app):
    response = open_app(**CONSOLE).post("/console/login", data=GOOD, follow_redirects=False,
                                        headers={"X-Forwarded-Proto": "https"})
    assert "secure" in response.headers["set-cookie"].lower()


@pytest.mark.parametrize("data", [BAD, {"user": "other", "password": "right-password"}])
def test_wrong_login(open_app, data):
    client = open_app(**CONSOLE)
    assert client.post("/console/login", data=data).status_code == 401
    assert client.get("/api/console/list").status_code == 401


API_CALLS = [("GET", "/api/console/list"), ("GET", "/api/console/metrics"), ("GET", "/api/console/chats/1"),
             *(("POST", f"/api/console/chats/1/{name}") for name in ("takeover", "reply", "handback", "check-writes"))]


@pytest.mark.parametrize("method,path", API_CALLS)
def test_every_api_needs_login(open_app, method, path):
    assert open_app(**CONSOLE).request(method, path, data={"text": "hi"} if method == "POST" else None).status_code == 401


def test_the_list_above_is_complete():
    paths = {path for path in app.openapi()["paths"] if path.startswith("/api/console")}
    assert paths == {path.replace("/1", "/{conversation_id}") for _, path in API_CALLS}


def test_pages_need_login(open_app):
    client = open_app(**CONSOLE)
    for path in ("/console", "/console/chats/1"):
        assert client.get(path, follow_redirects=False).status_code == 303


def test_changed_expired_or_old_cookie(open_app):
    open_app(**CONSOLE)
    settings = app.state.settings
    cookie = make_cookie(settings, now=1000)
    expires, signature = cookie.split(".")
    assert cookie_is_valid(settings, cookie, now=1001)
    assert not cookie_is_valid(settings, cookie, now=1000 + auth.SESSION_SECONDS + 1)
    assert not cookie_is_valid(settings, f"{int(expires) + 999}.{signature}", now=1001)
    for broken in (None, "", ".", "abc", "é.é", f"{expires}.é"):
        assert not cookie_is_valid(settings, broken, now=1001)
    assert not cookie_is_valid(dataclasses.replace(settings, console_password="new"), cookie, now=1001)


@pytest.mark.parametrize("missing", ["CONSOLE_PASSWORD", "SESSION_SECRET", "CONSOLE_USER"])
def test_app_runs_with_the_console_off(open_app, missing):
    client = open_app(**{**CONSOLE, missing.lower(): ""})
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code == 200
    page = client.get("/console")  # follows the redirect to the login page
    assert page.status_code == 503 and missing in page.text
    assert client.post("/console/login", data={"user": "desk", "password": "x"}).status_code == 503
    assert client.get("/api/console/list").status_code == 503


def test_repeated_wrong_logins_must_wait(open_app):
    client = open_app(**CONSOLE)
    for _ in range(auth.FREE_TRIES):
        assert client.post("/console/login", data=BAD).status_code == 401
    assert client.post("/console/login", data=GOOD).status_code == 429  # even the right password waits
    elsewhere = {"X-Real-IP": "2.2.2.2"}
    assert client.post("/console/login", data=BAD, headers=elsewhere).status_code == 401


def test_one_visitor_behind_the_proxy_does_not_lock_out_another(open_app):
    client = open_app(**CONSOLE)

    def login(data, visitor):  # same proxy address at the end of X-Forwarded-For for everyone
        headers = {"X-Real-IP": visitor, "X-Forwarded-For": f"{visitor}, 100.64.0.2"}
        return client.post("/console/login", data=data, headers=headers, follow_redirects=False).status_code

    for _ in range(auth.FREE_TRIES):
        login(BAD, "1.1.1.1")
    assert login(GOOD, "1.1.1.1") == 429
    assert login(GOOD, "2.2.2.2") == 303


def test_a_made_up_forwarded_for_does_not_skip_the_wait(open_app):
    client = open_app(**CONSOLE)
    codes = [client.post("/console/login", data=BAD, headers={"X-Real-IP": "1.1.1.1", "X-Forwarded-For": f"9.9.9.{i}"})
             .status_code for i in range(auth.FREE_TRIES + 1)]
    assert codes[-1] == 429


def test_waits_grow_and_end():
    now = [0]
    guard = LoginGuard(clock=lambda: now[0])
    waits = []
    for _ in range(auth.FREE_TRIES + 12):
        guard.wrong("a")
        waits.append(guard.seconds_to_wait("a"))
    assert waits[:8] == [0, 0, 0, 0, 2, 4, 8, 16] and waits[-1] == auth.MAX_WAIT_SECONDS
    now[0] = auth.MAX_WAIT_SECONDS
    assert guard.seconds_to_wait("a") == 0
    guard.right("a")
    guard.wrong("a")
    assert guard.seconds_to_wait("a") == 0
