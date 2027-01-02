"""Rehearsals (`kernel.rehearsal`, decision 0165, hook 18): what a visitor does, tried
with nothing kept. The ones here write to the kernel's own tables, commit, queue, tell
and fall over, and then the tables are looked at."""

from __future__ import annotations

import asyncio
import logging
import sys
import textwrap
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock, email, rehearsal
from kernel.db import Database
from kernel.errors import Problem
from kernel.models import Job
from kernel.modules import InstalledModule, Manifest, load_module

from .conftest import AppFactory, Client, unique_id

Run = Callable[[AsyncSession, Request], Any]


async def _fine(db: AsyncSession, request: Request) -> None:
    await db.execute(text("SELECT 1"))


def _module(module_id: str, *each: Any) -> InstalledModule:
    raw = {"id": module_id, "name": module_id.title(), "version": "0.1.0"}
    return InstalledModule(Manifest.from_dict(raw), rehearsals=each)


def _tries(run: Run, label: str = "The contact form") -> InstalledModule:
    module_id = unique_id("tries")
    return _module(module_id, rehearsal.Rehearsal(f"{module_id}.it", label, run))


async def _try(client: httpx.AsyncClient, module: InstalledModule) -> dict[str, Any]:
    answer = await client.post(f"/api/kernel/rehearsals/{module.id}.it")
    assert answer.status_code == 200, answer.text
    found: dict[str, Any] = answer.json()
    return found


# --- what a module gives ----------------------------------------------------------------


def test_every_module_s_are_found_by_key() -> None:
    one = rehearsal.Rehearsal("shop.checkout", "The checkout", _fine)
    other = rehearsal.Rehearsal("contact.message", "The contact form", _fine)
    found = rehearsal.build([_module("shop", one), _module("blog"), _module("contact", other)])
    assert found == {"contact.message": ("contact", other), "shop.checkout": ("shop", one)}


@pytest.mark.parametrize(
    ("wrong", "says"),
    [
        ("shop.checkout", "a tuple of"),
        (rehearsal.Rehearsal("Checkout", "The checkout", _fine), "isn't a key"),
        (rehearsal.Rehearsal("shop." + "a" * 90, "The checkout", _fine), "isn't a key"),
        (rehearsal.Rehearsal("blog.checkout", "The checkout", _fine), r"only give shop\.\*"),
        (rehearsal.Rehearsal("shop.checkout", " ", _fine), "needs a label"),
        (rehearsal.Rehearsal("shop.checkout", "a" * 61, _fine), "needs a label"),
        (rehearsal.Rehearsal("shop.checkout", "It", lambda db, request: None), "async def"),  # type: ignore[arg-type,return-value]
    ],
)
def test_one_that_isn_t_right_stops_the_start(wrong: Any, says: str) -> None:
    with pytest.raises(ValueError, match=rf"shop's rehearsals\.py.*{says}"):
        rehearsal.build([_module("shop", wrong)])


def test_a_key_given_twice_stops_the_start() -> None:
    each = rehearsal.Rehearsal("shop.checkout", "The checkout", _fine)
    with pytest.raises(ValueError, match=r"shop\.checkout twice"):
        rehearsal.build([_module("shop", each, each)])


def test_load_module_finds_rehearsals_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"tries_{uuid.uuid4().hex[:8]}"
    package = tmp_path / "backend" / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "rehearsals.py").write_text(textwrap.dedent(f"""
            from kernel import rehearsal

            async def _it(db, request): ...

            REHEARSALS = (rehearsal.Rehearsal("{name.replace("_", "-")}.it", "It", _it),)
            """))
    (tmp_path / "module.json").write_text(
        f'{{"id": "{name.replace("_", "-")}", "name": "Tries", "version": "0.1.0"}}'
    )
    monkeypatch.syspath_prepend(str(tmp_path / "backend"))
    try:
        found = load_module(tmp_path / "module.json").rehearsals
    finally:
        for each in [each for each in sys.modules if each.startswith(name)]:
            del sys.modules[each]
    assert [each.label for each in found] == ["It"]


# --- nothing is kept ----------------------------------------------------------------------


async def _rows(db: AsyncSession) -> tuple[int, int]:
    """The emails waiting to go, and the audit entries."""
    counted = await db.execute(
        text(
            "SELECT (SELECT count(*) FROM kernel_job WHERE name = 'kernel.send_mail'),"
            " (SELECT count(*) FROM kernel_audit_event)"
        )
    )
    emails, entries = counted.one()
    return emails, entries


@pytest.mark.parametrize("how", ["returns", "commits", "raises", "commits, then raises"])
async def test_nothing_it_does_is_kept(
    app_factory: AppFactory, database: Database, how: str
) -> None:
    """Its rows are there while it runs, an email's among them, and never after."""
    seen: list[tuple[int, int]] = []

    async def run(db: AsyncSession, request: Request) -> None:
        await email.queue_message(db, "reader@example.com", "Hello", "Words\n")
        audit.record(db, "auth.sign_up", actor=None)
        if "commits" in how:
            await db.commit()
        seen.append(await _rows(db))
        if "raises" in how:
            raise RuntimeError("It fell over.")

    module = _tries(run)
    async with Client(app_factory([module]), drain=False) as client:
        async with database.sessions() as db:
            emails, entries = await _rows(db)
        found = await _try(client, module)
        async with database.sessions() as db:
            after = await _rows(db)
    assert found["worked"] is ("raises" not in how)
    assert seen == [(emails + 1, entries + 1)]
    assert after == (emails, entries)


async def test_a_write_its_last_line_leaves_behind_is_tried_too(app_factory: AppFactory) -> None:
    """A row the database refuses only when it's written: a visitor's save would fail."""

    async def run(db: AsyncSession, request: Request) -> None:
        db.add(Job(name=None))

    module = _tries(run)
    async with Client(app_factory([module])) as client:
        assert (await _try(client, module))["worked"] is False


# --- what it says ----------------------------------------------------------------------------


async def test_anyone_may_ask_what_there_is(app_factory: AppFactory) -> None:
    module = _tries(_fine)
    async with Client(app_factory([module, _module(unique_id())])) as client:
        answer = await client.get("/api/kernel/rehearsals")
    assert answer.status_code == 200
    mine = {"key": f"{module.id}.it", "label": "The contact form"}
    assert mine in answer.json()["items"]


async def test_why_not_is_in_the_log_and_nowhere_else(
    app_factory: AppFactory, caplog: pytest.LogCaptureFixture
) -> None:
    async def run(db: AsyncSession, request: Request) -> None:
        raise Problem("shop.no_rate", 409, "We don't ship there.")

    module = _tries(run)
    with caplog.at_level(logging.ERROR, logger="kernel.rehearsal"):
        async with Client(app_factory([module])) as client:
            found = await _try(client, module)
    assert set(found) == {"key", "label", "worked", "at"}
    assert found["worked"] is False
    assert f"The rehearsal of {module.id}.it didn't work" in caplog.text
    assert "We don't ship there." in caplog.text


async def test_nothing_to_try_just_now_is_no_fault(
    app_factory: AppFactory, caplog: pytest.LogCaptureFixture
) -> None:
    async def run(db: AsyncSession, request: Request) -> None:
        raise rehearsal.NotNow("The shop is closed.")

    module = _tries(run)
    with caplog.at_level(logging.ERROR, logger="kernel.rehearsal"):
        async with Client(app_factory([module])) as client:
            assert (await _try(client, module))["worked"] is None
    assert not caplog.records


async def test_one_that_hangs_is_given_up_on(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rehearsal, "LONGEST", 0.05)

    async def run(db: AsyncSession, request: Request) -> None:
        await asyncio.sleep(30)

    module = _tries(run)
    async with Client(app_factory([module])) as client:
        assert (await _try(client, module))["worked"] is False


async def test_one_that_isn_t_there_or_whose_module_is_off_isn_t_found(
    app_factory: AppFactory,
) -> None:
    module = _tries(_fine)
    app: FastAPI = app_factory([module])
    async with Client(app) as client:
        answer = await client.post("/api/kernel/rehearsals/shop.checkout")
        assert (answer.status_code, answer.json()["code"]) == (404, "kernel.rehearsal_not_found")
        assert (await _try(client, module))["worked"] is True
    assert app.state.rehearsals.one(f"{module.id}.it", frozenset()) is None
    assert app.state.rehearsals.listed(frozenset()) == []


async def test_what_worked_twice_stands_half_an_hour_and_anything_else_half_a_minute(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Asked over and over, by anyone, it's tried again only when it's worth it."""
    tried: list[bool] = []
    breaks = True

    async def run(db: AsyncSession, request: Request) -> None:
        tried.append(breaks)
        if breaks:
            raise RuntimeError("It fell over.")

    module = _tries(run)
    start = clock.now()
    now = start
    monkeypatch.setattr(clock, "now", lambda: now)
    async with Client(app_factory([module]), drain=False) as client:

        async def after(seconds: float) -> tuple[bool, int]:
            nonlocal now
            now = start + timedelta(seconds=seconds)
            return (await _try(client, module))["worked"], len(tried)

        assert await after(0) == (False, 1)
        assert await after(29) == (False, 1)
        breaks = False
        assert await after(31) == (True, 2)
        # Once may be luck: whoever asks again soon after to be sure has it tried again.
        assert await after(60) == (True, 2)
        assert await after(62) == (True, 3)
        assert await after(62 + 29 * 60) == (True, 3)
        assert await after(62 + 31 * 60) == (True, 4)


async def test_a_site_that_s_just_started_doesn_t_say_over_again_that_it_worked_once(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It's started again to be mended, and has forgotten that it was broken: its first
    good answer said twice would be all that whoever watches it has to go by."""
    tried: list[int] = []

    async def run(db: AsyncSession, request: Request) -> None:
        tried.append(1)

    module = _tries(run)
    start = clock.now()
    now = start
    monkeypatch.setattr(clock, "now", lambda: now)
    async with Client(app_factory([module]), drain=False) as client:
        await _try(client, module)
        now = start + timedelta(seconds=45)
        await _try(client, module)
        assert len(tried) == 2
        now = start + timedelta(minutes=30)
        await _try(client, module)
        assert len(tried) == 2


async def test_two_at_once_are_one_after_the_other(app_factory: AppFactory) -> None:
    """The second has the first's answer: a crowd asking doesn't try it a crowd of times."""
    tried: list[int] = []

    async def run(db: AsyncSession, request: Request) -> None:
        tried.append(1)
        await asyncio.sleep(0.05)

    module = _tries(run)
    async with Client(app_factory([module])) as client:
        found = await asyncio.gather(*(_try(client, module) for _ in range(4)))
    assert [each["worked"] for each in found] == [True] * 4
    assert tried == [1]


async def test_one_that_waits_too_long_for_another_is_told_so(
    app_factory: AppFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever asks gives up at some point, and would take no answer for a form that's
    broken. What's known already is said at once, whatever else is being tried."""
    monkeypatch.setattr(rehearsal, "WAITS", 0.05)
    going, ended = asyncio.Event(), asyncio.Event()

    async def slow(db: AsyncSession, request: Request) -> None:
        going.set()
        await ended.wait()

    module, known, other = _tries(slow), _tries(_fine), _tries(_fine)
    async with Client(app_factory([module, known, other])) as client:
        assert (await _try(client, known))["worked"] is True
        first = asyncio.create_task(_try(client, module))
        await going.wait()
        assert (await asyncio.wait_for(_try(client, known), 5))["worked"] is True
        answer = await asyncio.wait_for(
            client.post(f"/api/kernel/rehearsals/{other.id}.it"), timeout=5
        )
        assert (answer.status_code, answer.json()["code"]) == (429, "kernel.rehearsal_busy")
        assert answer.headers["retry-after"] == "60"
        ended.set()
        assert (await first)["worked"] is True
        assert (await _try(client, other))["worked"] is True
