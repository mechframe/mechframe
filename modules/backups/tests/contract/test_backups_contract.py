"""backups over HTTP (`dev plans/contracts/backups.md` §2): who may see and do
what, what each answer says, and that no answer holds a secret or a way to
take the database away."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import httpx
import pytest
from backups import copying, dump, store
from backups.router import router
from fastapi.routing import APIRoute

from kernel import clock, storage

from ..conftest import SECOND, STORAGE, names
from .conftest import API, Browser


def _refused(response: httpx.Response, status: int, code: str) -> None:
    assert (response.status_code, response.json()["code"]) == (status, code), response.text


async def test_only_who_may_sees_the_copies_and_makes_one(browser: Browser) -> None:
    routes = [
        ("GET", f"{API}/status"),
        ("GET", f"{API}/copies"),
        ("POST", f"{API}/copies"),
        ("POST", f"{API}/copies/{uuid.uuid4()}/test"),
    ]
    for method, path in routes:
        assert (await browser.stranger().http.request(method, path)).status_code == 401
    for role in ("member", "editor"):
        person = browser.stranger()
        await person.as_new(role)
        for method, path in routes:
            assert (await person.http.request(method, path)).status_code == 403
    await browser.as_new("admin")
    assert (await browser.http.get(f"{API}/status")).status_code == 200
    assert (await browser.http.post(f"{API}/copies")).status_code == 202


async def test_a_copy_asked_for_is_made_and_tested_and_the_page_says_so(browser: Browser) -> None:
    await browser.as_new("owner")
    await storage.put("media/one", b"words", content_type="text/plain")
    before = await browser.status()
    assert (before["state"], before["last_copy"], before["copying"]) == ("not_tested", None, False)

    asked = await browser.http.post(f"{API}/copies")
    assert asked.status_code == 202
    _refused(await browser.http.post(f"{API}/copies"), 409, "backups.busy")
    (row,) = await browser.copies()
    assert (row["id"], row["state"]) == (asked.json()["id"], "running")
    assert (await browser.status())["copying"] is True

    await browser.run_jobs()
    (row,) = await browser.copies()
    assert (row["state"], row["test_state"], row["reason"]) == ("done", "passed", None)
    assert row["bytes"] > 1000
    assert row["files_at"]
    assert row["kept"] == ["daily", "weekly", "monthly"]
    now = await browser.status()
    assert (now["state"], now["why"], now["copying"], now["testing"]) == (
        "working",
        None,
        False,
        False,
    )
    assert (now["files"], now["files_bytes"]) == (1, 5)
    assert now["last_copy"] == now["last_test"] == row

    again = await browser.http.post(f"{API}/copies/{row['id']}/test")
    assert (again.status_code, again.json()) == (202, {"id": row["id"]})
    # It shows at once, whenever a worker gets to it.
    assert (await browser.status())["testing"] is True
    assert (await browser.copies())[0]["test_state"] == "running"
    _refused(await browser.http.post(f"{API}/copies/{row['id']}/test"), 409, "backups.busy")
    await browser.run_jobs()
    (after,) = await browser.copies()
    assert after["tested_at"] > row["tested_at"]

    # This copy's own entries: other tests leave theirs in the log, some dated years ahead.
    log = await browser.http.get(
        "/api/kernel/admin/audit",
        params={"target_type": "backups.copy", "target_id": str(row["id"])},
    )
    assert log.status_code == 200, log.text
    said = {entry["action"] for entry in log.json()["items"]}
    assert said == {"backups.copy.asked", "backups.copy.test_asked", "backups.copy.tested"}


async def test_what_can_t_be_tested_says_why(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    await browser.as_new("owner")
    _refused(
        await browser.http.post(f"{API}/copies/{uuid.uuid4()}/test"), 404, "backups.copy_not_found"
    )
    assert (await browser.http.post(f"{API}/copies/nope/test")).status_code == 422
    asked = (await browser.http.post(f"{API}/copies")).json()["id"]
    _refused(await browser.http.post(f"{API}/copies/{asked}/test"), 409, "backups.no_copy")
    monkeypatch.setenv(store.KEY_ID, "")
    _refused(await browser.http.post(f"{API}/copies/{asked}/test"), 409, "backups.not_set_up")
    _refused(await browser.http.post(f"{API}/copies"), 409, "backups.not_set_up")
    assert (await browser.http.get(f"{API}/copies", params={"cursor": "x"})).status_code == 422


async def test_the_page_says_what_s_still_to_set_and_never_what_s_set(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    await browser.as_new("owner")
    for name in (store.BUCKET, store.SECRET):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv(store.SEAL_KEY, "a-key-that-is-not-one")
    now = await browser.status()
    assert now["state"] == "not_set_up"
    assert now["missing"] == [store.BUCKET, store.SECRET]
    assert any(store.SEAL_KEY in each for each in now["problems"])
    answers = (await browser.http.get(f"{API}/status")).text
    steps = await browser.http.get("/api/kernel/admin/setup")
    assert "Copy the site somewhere safe" in steps.text
    answers += steps.text
    for secret in (
        "a-key-that-is-not-one",
        "second-key-id",
        "second-secret",
        STORAGE["STORAGE_SECRET_ACCESS_KEY"],
        SECOND,
    ):
        assert secret not in answers


async def test_whoever_manages_backups_is_mailed_once_when_they_fail_and_once_when_they_work(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await browser.as_new("owner")
    editor = browser.stranger()
    other = await editor.as_new("editor")

    async def broken(*args: Any, **kwargs: Any) -> None:
        raise dump.DumpFailed("pg_dump stopped before the end (exit code 1).")

    async def subjects(to: str) -> list[str]:
        return [each["subject"] for each in await browser.mail(to) if "backups" in each["subject"]]

    with monkeypatch.context() as patched:
        patched.setattr(copying, "make", broken)
        await browser.http.post(f"{API}/copies")
        await browser.run_jobs()
        (sent,) = await subjects(owner.email)
        assert sent.endswith("backups aren't working")
        (mail,) = [each for each in await browser.mail(owner.email) if each["subject"] == sent]
        assert "pg_dump stopped before the end (exit code 1)." in mail["text"]
        assert "/admin/backups" in mail["text"]
        now = await browser.status()
        assert (now["state"], now["why"]) == (
            "failing",
            "pg_dump stopped before the end (exit code 1).",
        )
        clock.advance(31 * 60)
        await browser.run_jobs()  # the second try, half an hour on
        assert len(await browser.copies()) == 2
        assert len(await subjects(owner.email)) == 1
    clock.advance(31 * 60)
    await browser.run_jobs()
    assert [each["state"] for each in await browser.copies()] == ["done", "failed", "failed"]
    first, second = await subjects(owner.email)
    assert {first, second} >= {sent}
    assert any(each.endswith("backups work again") for each in (first, second))
    assert await subjects(other.email) == []


async def test_an_account_erased_is_told_to_the_store(browser: Browser, buckets: Any) -> None:
    person = browser.stranger()
    made = await person.as_new()
    assert (await person.http.post("/api/auth/account/delete")).status_code == 202
    clock.advance(15 * 86400)
    queued = await browser.http.post("/api/_test/jobs", json={"name": "kernel.delete_accounts"})
    assert queued.status_code == 201, queued.text
    await browser.run_jobs()
    told = [each for each in names(buckets) if "/erased/" in each]
    held = store.Store(store.place())
    since = clock.now() - timedelta(days=2)
    assert uuid.UUID(made.id) in await copying.erased_since(held, since)
    assert not any(made.id in each for each in told)


def test_no_route_hands_out_a_copy_or_brings_one_back() -> None:
    offered = {
        f"{method} {route.path}"
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    assert offered == {
        "GET /admin/status",
        "GET /admin/copies",
        "POST /admin/copies",
        "POST /admin/copies/{copy_id}/test",
    }
