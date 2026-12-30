"""docs over HTTP: the harness's test app (`harness.testing`,
HARNESS_TEST_SUPPORT=1) in process with the harness's own guides, about a
kettle, and one more with none."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import httpx
import pytest_asyncio

SITE = "https://mechframe.test"


async def _served(url: str, options: dict[str, object]) -> AsyncIterator[httpx.AsyncClient]:
    from harness.testing import build_test_app
    from kernel.config import reset_config

    before = os.environ.get("HARNESS_TEST_SUPPORT")
    os.environ["HARNESS_TEST_SUPPORT"] = "1"
    reset_config()
    try:
        app = build_test_app(url, options=options)
    finally:
        if before is None:
            os.environ.pop("HARNESS_TEST_SUPPORT")
        else:
            os.environ["HARNESS_TEST_SUPPORT"] = before
        reset_config()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url=SITE,
            headers={"Origin": SITE, "Sec-Fetch-Site": "same-origin"},
        ) as client,
    ):
        yield client


@pytest_asyncio.fixture(loop_scope="session")
async def http(migrated_url: str) -> AsyncIterator[httpx.AsyncClient]:
    from harness.options import DOCS

    async for client in _served(migrated_url, {"docs": DOCS}):
        yield client


@pytest_asyncio.fixture(loop_scope="session")
async def without(migrated_url: str) -> AsyncIterator[httpx.AsyncClient]:
    async for client in _served(migrated_url, {}):
        yield client
