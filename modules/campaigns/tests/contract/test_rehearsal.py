"""The newsletter's sign-up tried with nothing kept (hook 18, decision 0165), over
HTTP as whoever watches the site asks for it."""

from __future__ import annotations

import pytest

from .conftest import Browser
from .test_campaigns_contract import ADMIN, _fresh, _pages, _settings

pytestmark = pytest.mark.db


async def _try(browser: Browser) -> bool | None:
    tried = await browser.stranger().http.post("/api/kernel/rehearsals/campaigns.sign_up")
    assert tried.status_code == 200, tried.text
    assert tried.json()["label"] == "The newsletter's sign-up"
    worked: bool | None = tried.json()["worked"]
    return worked


async def test_an_address_signs_up_and_nobody_is_added(browser: Browser) -> None:
    await _fresh(browser)
    assert await _try(browser) is True
    assert await _pages(browser, f"{ADMIN}/subscribers") == []


async def test_closed_sign_ups_have_nothing_to_try(browser: Browser) -> None:
    await _fresh(browser, signups_open=False)
    try:
        assert await _try(browser) is None
    finally:
        await _settings(browser, signups_open=True)
