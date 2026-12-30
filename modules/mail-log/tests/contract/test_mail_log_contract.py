"""mail-log's routes over HTTP (`dev plans/contracts/mail-log.md` §2 and §7): who may
look and who may send again, what a row says of the kernel's own emails, that
nothing an email said is in any answer, and what an erased account leaves."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

import pytest

from .conftest import API, Browser

pytestmark = pytest.mark.db

SETTINGS = "/api/kernel/admin/settings/mail-log"
_SECRET = re.compile(r"https?://\S+|#\S+|\b\d{6}\b")


async def _asks_for_a_reset(browser: Browser, address: str) -> None:
    asked = await browser.stranger().http.post(
        "/api/auth/password/reset-request", json={"email": address}
    )
    assert asked.status_code == 202, asked.text


@pytest.mark.parametrize("role", ["admin", "editor", "member"])
async def test_no_role_but_an_owner_starts_with_it(browser: Browser, role: str) -> None:
    await browser.as_new(role)
    for method, path in (
        ("GET", "/mail"),
        ("GET", "/summary"),
        ("POST", f"/mail/{uuid.uuid4()}/retry"),
    ):
        refused = await browser.http.request(method, f"{API}{path}")
        assert refused.status_code == 403, f"{method} {path}: {refused.text}"
        stranger = await browser.stranger().http.request(method, f"{API}{path}")
        assert stranger.status_code == 401


async def test_an_email_is_one_row_that_says_what_it_was_and_how_it_went(
    browser: Browser,
) -> None:
    owner = await browser.as_new("owner")
    person = await browser.person()
    await _asks_for_a_reset(browser, person.email)
    [row] = await browser.log(q=person.email.upper())
    assert (row["kind"], row["label"]) == ("kernel.password_reset", "Password reset link")
    assert (row["address"], row["state"], row["tries"]) == (person.email, "sent", 1)
    assert (row["why"], row["again"], row["next_at"], row["outcome_at"]) == (None,) * 4
    assert row["asked_at"] <= row["ended_at"]
    # Only theirs, and only of the kind and the standing that's asked for.
    assert await browser.log(q=owner.email, kind="kernel.password_reset") == []
    assert await browser.log(q=person.email, state="failed") == []
    assert len(await browser.log(q=person.email, kind="kernel.password_reset")) == 1


async def test_no_answer_holds_a_word_of_an_email(browser: Browser) -> None:
    await browser.as_new("owner")
    person = await browser.person()
    await _asks_for_a_reset(browser, person.email)
    mail = await browser.http.get("/api/_test/mail", params={"to": person.email, "full": True})
    [sent] = mail.json()["messages"]
    secrets = {sent["subject"], *_SECRET.findall(sent["text"])}
    assert any("reset" in each for each in secrets)
    said = json.dumps(await browser.log(kind="all"))
    said += (await browser.http.get(f"{API}/summary")).text
    for secret in secrets:
        assert secret not in said


async def test_the_counts_and_what_the_filters_offer(browser: Browser) -> None:
    await browser.as_new("owner")
    await browser.log()  # the owner's own sign-in is told by email too
    before = (await browser.http.get(f"{API}/summary")).json()
    person = await browser.person()
    await _asks_for_a_reset(browser, person.email)
    await browser.log()
    now = (await browser.http.get(f"{API}/summary")).json()
    assert now["week"]["sent"] == before["week"]["sent"] + 1
    assert now["set_up"] is True
    assert now["keep_days"] == 30
    assert {
        "kind": "kernel.password_reset",
        "label": "Password reset link",
        "newsletter": False,
    } in now["kinds"]


async def test_what_can_t_be_asked_or_sent_again(browser: Browser) -> None:
    await browser.as_new("owner")
    for asked in ({"state": "opened"}, {"q": "x" * 255}, {"cursor": "yesterday"}):
        refused = await browser.http.get(f"{API}/mail", params=asked)
        assert refused.status_code == 422, asked
    gone = await browser.http.post(f"{API}/mail/{uuid.uuid4()}/retry")
    assert (gone.status_code, gone.json()["code"]) == (404, "mail-log.mail_not_found")
    person = await browser.person()
    await _asks_for_a_reset(browser, person.email)
    [row] = await browser.log(q=person.email)
    sent = await browser.http.post(f"{API}/mail/{row['id']}/retry")
    assert (sent.status_code, sent.json()["code"]) == (409, "mail-log.not_failed")


async def test_the_keep_is_7_to_90_days(browser: Browser) -> None:
    await browser.as_new("owner")
    form = (await browser.http.get(SETTINGS)).json()
    assert form["values"] == {"keep_days": 30}
    for days in (6, 91):
        refused = await browser.http.put(
            SETTINGS, json={"version": form["version"], "changes": {"keep_days": days}}
        )
        assert refused.status_code == 422, refused.text


async def test_an_erased_account_leaves_nothing_but_a_mail_to_nobody(browser: Browser) -> None:
    """14 days after they asked: their rows go with the account, and the last mail,
    which tells them so, doesn't bring their address back."""
    leaver = browser.stranger()
    person = await leaver.as_new()
    await _asks_for_a_reset(browser, person.email)
    asked = await leaver.http.post("/api/auth/account/delete")
    assert asked.status_code == 202, asked.text
    await browser.as_new("owner")
    assert len(await browser.log(q=person.email)) >= 2
    moved = await browser.http.post("/api/_test/clock", json={"advance": 14 * 86_400 + 60})
    assert moved.status_code == 204
    due = await browser.http.post("/api/_test/jobs", json={"name": "kernel.delete_accounts"})
    assert due.status_code == 201, due.text
    ran = await browser.http.post("/api/_test/jobs/run")
    assert ran.status_code == 204
    told = await browser.http.get("/api/_test/mail", params={"to": person.email})
    assert "deleted" in told.json()["messages"][-1]["text"]
    # The clock moved past the owner's session too.
    again = browser.stranger()
    await again.as_new("owner")
    assert await again.log(q=person.email, kind="all") == []
    [last] = await again.log(kind="kernel.account_deleted")
    assert (last["address"], last["state"]) == (None, "sent")


def test_the_committed_spec_has_every_route() -> None:
    spec = json.loads((Path(__file__).parents[2] / "openapi.json").read_text(encoding="utf-8"))
    assert set(spec["paths"]) == {f"{API}/mail", f"{API}/summary", f"{API}/mail/{{mail_id}}/retry"}
