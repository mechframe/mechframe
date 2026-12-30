"""Hook 14, what became of each email (decision 0128; `dev plans/contracts/mail-log.md`
§2), over HTTP only: `probe` watches, and `/api/_test/watched` lists what it
heard. An email it's asked for is heard once as it's queued and once as it
ends, by its kind and never its words; a module switched off hears nothing;
and one that raises stops nothing."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from .conftest import Api

pytestmark = pytest.mark.db

WATCHED = "/api/_test/watched"
PROBE = "/api/kernel/admin/modules/probe"


async def _heard(api: Api, to: str) -> list[dict[str, Any]]:
    found = await api.http.get(WATCHED, params={"to": to})
    assert found.status_code == 200, found.text
    heard: list[dict[str, Any]] = found.json()["heard"]
    return heard


async def _reset_asked(api: Api, address: str) -> None:
    asked = await api.http.post("/api/auth/password/reset-request", json={"email": address})
    assert asked.status_code == 202, asked.text


async def test_an_email_is_heard_as_it_is_asked_for_and_as_it_ends(api: Api) -> None:
    person = await api.make_user()
    await _reset_asked(api, person.email)
    token = await api.new_token(person.email, "/auth/reset", not_="")
    queued, ended = await _heard(api, person.email)
    assert (queued["what"], queued["kind"]) == ("queued", "kernel.password_reset")
    assert (ended["what"], ended["kind"], ended["id"]) == ("ended", queued["kind"], queued["id"])
    assert (ended["state"], ended["tries"], ended["reason"]) == ("sent", 1, None)
    mail = await api.last_mail(person.email)
    said = json.dumps([queued, ended])
    assert token not in said
    assert mail["subject"] not in said


async def test_a_module_switched_off_hears_nothing(api: Api) -> None:
    owner = api.another_browser()
    await owner.signed_in_as(await api.make_user(roles=["owner"], totp=True))
    person = await api.make_user()
    off = await owner.http.put(PROBE, json={"on": False})
    assert off.status_code == 200, off.text
    try:
        await _reset_asked(api, person.email)
        await api.new_token(person.email, "/auth/reset", not_="")
    finally:
        back = await owner.http.put(PROBE, json={"on": True})
        assert back.status_code == 200, back.text
    assert await _heard(api, person.email) == []


async def test_a_watch_that_raises_stops_nothing_and_sends_nothing_twice(api: Api) -> None:
    person = await api.make_user(email=f"explode-{uuid.uuid4().hex[:10]}@vibe.test")
    await _reset_asked(api, person.email)
    await api.new_token(person.email, "/auth/reset", not_="")
    await api.run_jobs()
    assert [each["what"] for each in await _heard(api, person.email)] == ["queued", "ended"]
    assert len(await api.mail(person.email)) == 1
