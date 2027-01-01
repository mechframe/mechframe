"""The contact form tried with nothing kept (hook 18, decision 0165), over HTTP as
whoever watches the site asks for it."""

from __future__ import annotations

import pytest

from .conftest import Browser

pytestmark = pytest.mark.db


async def test_a_message_goes_through_and_nobody_hears_of_it(browser: Browser) -> None:
    reader = await browser.as_new("member", "admin")
    await browser.run_jobs()
    before = await browser.http.get("/api/contact/admin/messages")
    notices = await browser.http.get("/api/kernel/notifications")
    mail = await browser.mail(reader.email)

    tried = await browser.stranger().http.post("/api/kernel/rehearsals/contact.message")

    assert tried.status_code == 200, tried.text
    assert (tried.json()["label"], tried.json()["worked"]) == ("The contact form", True)
    after = await browser.http.get("/api/contact/admin/messages")
    assert after.json() == before.json()
    assert (await browser.http.get("/api/kernel/notifications")).json() == notices.json()
    assert await browser.mail(reader.email) == mail
