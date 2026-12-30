"""Hook 13, after a restore (decision 0126; `dev plans/contracts/backups.md` §2),
over HTTP only: what a restore runs on the database it put back, before the
site starts on it, through `/api/_test/restored`. Everyone is signed out, a
link sent before is worth nothing, what was queued waits for staff, an account
deleted since the copy goes again, and each module that gives a `settle`
(`probe`, never `probe-addon`) has its say.

Every other test's sessions and queued jobs end here too: each test makes
its own."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from .conftest import NEW_PASSWORD, Api

pytestmark = pytest.mark.db

RESTORED = "/api/_test/restored"
JOBS = "/api/_test/jobs"
DEAD = "/api/kernel/admin/jobs/dead"
ADMIN_JOBS = "/api/kernel/admin/jobs"
DAY = 24 * 3600


async def _restored(api: Api, **body: Any) -> dict[str, Any]:
    done = await api.http.post(RESTORED, json=body)
    assert done.status_code == 200, done.text
    answer: dict[str, Any] = done.json()
    return answer


async def _job(api: Api, **body: Any) -> str:
    made = await api.http.post(JOBS, json=body)
    assert made.status_code == 201, made.text
    job: str = made.json()["id"]
    return job


async def _dead(owner: Api) -> dict[str, dict[str, Any]]:
    found = await owner.http.get(DEAD, params={"limit": 100})
    assert found.status_code == 200, found.text
    return {item["id"]: item for item in found.json()["items"]}


async def test_everyone_is_signed_out_and_can_sign_in_again(api: Api) -> None:
    person = await api.make_user()
    browser = api.another_browser()
    await browser.signed_in_as(person)
    settled = await _restored(api)
    assert settled["sessions_ended"] >= 1
    assert await browser.who() is None
    await browser.signed_in_as(person)
    assert await browser.who() is not None


async def test_a_link_sent_before_is_worth_nothing(api: Api) -> None:
    person = await api.make_user()
    asked = await api.http.post("/api/auth/password/reset-request", json={"email": person.email})
    assert asked.status_code == 202, asked.text
    token = await api.new_token(person.email, "/auth/reset", not_="")
    settled = await _restored(api)
    assert settled["links_ended"] >= 1
    used = await api.http.post(
        "/api/auth/password/reset", json={"token": token, "password": NEW_PASSWORD}
    )
    assert used.status_code == 400, used.text
    assert used.json()["code"] == "auth.token_invalid"


async def test_what_was_queued_waits_for_staff(api: Api) -> None:
    plain = await _job(api, name="probe.ok")
    sealed = await _job(api, name="probe.ok", sealed=True)
    settled = await _restored(api)
    assert settled["jobs_held"] >= 2
    await api.run_jobs()

    owner = api.another_browser()
    await owner.signed_in_as(await api.make_user(roles=["owner"], totp=True))
    waiting = await _dead(owner)
    for job in (plain, sealed):
        assert waiting[job]["last_error"] == "HeldByRestore"
        # A sealed one's contents are kept, unlike any other failed job's.
        assert waiting[job]["retryable"] is True
    again = await owner.http.post(f"{ADMIN_JOBS}/{sealed}/retry")
    assert again.status_code == 200, again.text
    assert (await owner.http.delete(f"{ADMIN_JOBS}/{plain}")).status_code == 204
    await api.run_jobs()
    left = await _dead(owner)
    assert not {plain, sealed, again.json()["id"]} & left.keys()


async def test_an_account_deleted_since_the_copy_goes_again_without_a_mail(api: Api) -> None:
    gone, kept = await api.make_user(), await api.make_user()
    settled = await _restored(api, erased=[gone.id, str(uuid.uuid4())])
    # The other was never in the copy, so there was nothing to erase.
    assert settled["accounts_erased"] == 1
    hooks = (await api.http.get("/api/_test/delete-hooks")).json()["deleted"]
    assert hooks == [gone.id]
    assert (await api.sign_in(gone)).status_code == 401
    assert (await api.sign_in(kept)).status_code == 200
    assert await api.mail(gone.email) == []


async def test_an_account_on_its_way_out_gets_its_14_days_again(api: Api) -> None:
    """Its person may have signed in since the copy, which keeps an account:
    the copy can't know, so nobody loses theirs to an old date."""
    person = await api.make_user()
    browser = api.another_browser()
    await browser.signed_in_as(person)
    assert (await browser.http.post("/api/auth/account/delete")).status_code == 202
    await api.advance(13 * DAY)
    before = len(await api.mail(person.email))
    settled = await _restored(api)
    assert settled["deletions_restarted"] >= 1
    assert len(await api.mail(person.email, at_least=before + 1)) == before + 1

    await api.advance(2 * DAY)  # past the old date
    await api.run_hourly("kernel.delete_accounts")
    assert (await api.sign_in(person)).status_code == 200


async def test_a_module_s_part_runs_and_says_what_is_left(api: Api) -> None:
    copied_at = datetime.now(UTC) - timedelta(days=2)
    settled = await _restored(api, copied_at=copied_at.isoformat())
    assert datetime.fromisoformat(settled["copied_at"]) == copied_at
    assert "probe" in settled["modules"]
    assert "probe-addon" not in settled["modules"]
    [said] = [line for line in settled["left"] if line.startswith("The probe holds")]
    assert copied_at.isoformat() in said


async def test_what_was_done_is_in_the_audit_log(api: Api) -> None:
    settled = await _restored(api)
    owner = api.another_browser()
    await owner.signed_in_as(await api.make_user(roles=["owner"], totp=True))
    found = await owner.http.get(
        "/api/kernel/admin/audit", params={"action": "kernel.recovery.settled", "limit": 1}
    )
    assert found.status_code == 200, found.text
    [entry] = found.json()["items"]
    assert entry["actor_id"] is None
    assert entry["details"]["jobs_held"] == settled["jobs_held"]
