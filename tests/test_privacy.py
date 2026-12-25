"""No phone, address, name, key or chat link in logs and error messages."""

import logging

import pytest
from sqlalchemy import text

from app.db import make_engine
from app.privacy import HideChatLinks
from app.tms_client import TmsError


def test_chat_link_is_hidden_in_the_access_log():
    args = ("1.2.3.4:5", "GET", "/chat/secret-token/messages", "1.1", 200)
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', args, None)
    assert HideChatLinks().filter(record)
    assert record.getMessage() == '1.2.3.4:5 - "GET /chat/***/messages HTTP/1.1" 200'


def test_the_filter_is_switched_on(open_app):
    open_app()
    assert any(isinstance(item, HideChatLinks) for item in logging.getLogger("uvicorn.access").filters)


def test_invalid_input_is_not_repeated(open_app):
    client = open_app()
    answer = client.post("/api/eval/conversations", json={"awb": "AWB1", "tms_api_key": "secret key"})
    assert answer.status_code == 422 and "secret key" not in answer.text
    assert answer.json()["detail"][0]["loc"] == ["body", "tms_api_key"]


def test_database_errors_hide_the_values(db_url):
    with make_engine(db_url).connect() as connection, pytest.raises(Exception) as info:
        connection.execute(text("INSERT INTO nothing VALUES (:phone)"), {"phone": "9876543210"})
    assert "9876543210" not in str(info.value)


def test_tms_error_text_leaves_out_the_tms_message():
    assert str(TmsError(422, "BAD", "Flat 7, Secret Street is wrong")) == "422 BAD"
