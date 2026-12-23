"""Helpers to build a TmsClient that talks to a FakeTms with no waiting."""

import httpx

from app.tms_client import RateLimiter, TmsClient


async def no_sleep(seconds):
    pass


def fake_client_kwargs(fake):
    return {"transport": httpx.MockTransport(fake.handler), "limiter": RateLimiter(max_calls=1000),
            "sleep": no_sleep}


def make_fake_client(fake, api_key="tenant-key"):
    return TmsClient(api_key, "https://tms.test", **fake_client_kwargs(fake))
