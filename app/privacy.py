"""Keeps secrets out of the server's log and out of error answers."""

import logging
import re

from fastapi.responses import JSONResponse

CHAT_LINK = re.compile(r"/chat/[^/?\s]+")


class HideChatLinks(logging.Filter):
    """The web server logs every path. The token in /chat/{token} opens a customer's chat, so hide it."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(CHAT_LINK.sub("/chat/***", arg) if isinstance(arg, str) else arg for arg in record.args)
        return True  # keep the line, only changed


async def invalid_input(request, error):
    """FastAPI's own answer repeats what was sent, which can be an API key or a customer's text.
    We only say which field is wrong and why."""
    problems = [{"loc": problem["loc"], "msg": problem["msg"], "type": problem["type"]} for problem in error.errors()]
    return JSONResponse({"detail": problems}, status_code=422)
