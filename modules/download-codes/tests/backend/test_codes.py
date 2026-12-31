"""What a code opens, on the service (`dev plans/contracts/download-codes.md` §4 and §6).

**Real races.** Two people open one code at the same instant, and two the last place of a
shared one: each waits on the code's row, so the second reads what the first did. Without
the lock both would make a claim."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import timedelta
from typing import Any

import pytest
from download_codes import codes, service
from download_codes.models import Claim, Code
from downloads.models import Grant
from sqlalchemy import func, select, update

from kernel import Problem, clock, crypto

from .conftest import Desk, Later

pytestmark = pytest.mark.db


async def _claims(desk: Desk, code: str) -> list[Claim]:
    async with desk.database.sessions() as db:
        found = await db.scalars(
            select(Claim)
            .join(Code, Code.id == Claim.code_id)
            .where(Code.digest == codes.digest(code))
            .order_by(Claim.opened_at)
        )
        return list(found)


async def _grants(desk: Desk, claim: Claim) -> list[Grant]:
    async with desk.database.sessions() as db:
        found = await db.scalars(select(Grant).where(Grant.source == service.source_of(claim.id)))
        return list(found)


def test_a_code_reads_however_its_typed() -> None:
    made = codes.make()
    assert re.fullmatch(r"[2-9B-DF-HJ-NP-TV-Z]{4}(-[2-9B-DF-HJ-NP-TV-Z]{4}){2}", made)
    for typed in (made.lower(), made.replace("-", ""), f"  {made.replace('-', ' \u2013 ')} "):
        assert codes.read(typed) == made
    # No vowel, no 0, 1, I, L or O, nothing short, nothing long.
    for wrong in ("", "K7TM-2XWP-9BH", f"{made}7", "A7TM-2XWP-9BHQ", "K0TM-2XWP-9BHQ"):
        assert codes.read(wrong) is None


async def test_a_code_opens_again_on_any_device_with_whats_left(desk: Desk) -> None:
    wav, art = await desk.file("Night Drive (WAV)"), await desk.file("Artwork (PDF)")
    batch = await desk.make(wav, art, note="Thanks for coming out.", uses=3)
    [code] = await desk.codes(batch)

    first = await desk.open(code.lower())
    assert (first["code"], first["name"], first["note"]) == (
        code,
        "Tour CD",
        "Thanks for coming out.",
    )
    # As the batch lists them, not by title.
    assert [each["title"] for each in first["files"]] == ["Night Drive (WAV)", "Artwork (PDF)"]
    assert {each["uses_left"] for each in first["files"]} == {3}
    # The code is its own key, and nobody signed in.
    assert (first["key"], first["in_account"]) == (None, False)

    [claim] = await _claims(desk, code)
    async with desk.database.sessions() as db:
        await db.execute(
            update(Grant)
            .where(Grant.source == service.source_of(claim.id), Grant.file_id == wav)
            .values(uses_left=2, uses=1)
        )
        await db.commit()
    again = await desk.open(code)
    assert [each["uses_left"] for each in again["files"]] == [2, 3]
    assert len(await _claims(desk, code)) == 1
    assert (await desk.view(batch["id"]))["opened"] == 1


async def test_two_who_open_one_code_at_once_share_its_downloads(desk: Desk) -> None:
    batch = await desk.make()
    [code] = await desk.codes(batch)
    opened = await asyncio.gather(*(desk.open(code) for _ in range(4)))
    assert all(each["files"] == opened[0]["files"] for each in opened)
    [claim] = await _claims(desk, code)
    assert len(await _grants(desk, claim)) == 1


async def test_the_last_place_of_a_shared_code_goes_to_one(desk: Desk) -> None:
    batch = await desk.make(shared=True, count=2)
    await desk.open(batch["code"])

    async def one() -> str:
        try:
            await desk.open(batch["code"])
        except Problem as refused:
            return refused.code
        return "opened"

    assert sorted(await asyncio.gather(one(), one(), one())) == [
        "download-codes.all_used",
        "download-codes.all_used",
        "opened",
    ]
    assert len(await _claims(desk, batch["code"])) == 2
    assert (await desk.view(batch["id"]))["state"] == "used"


async def test_a_shared_code_knows_who_comes_back(desk: Desk) -> None:
    batch = await desk.make(shared=True, count=10)
    code = batch["code"]
    first = await desk.open(code)
    assert first["key"]
    # Back with its key: no second place, and no new key.
    assert (await desk.open(code, key=first["key"]))["key"] is None
    assert len(await _claims(desk, code)) == 1
    # Without it, or with one that means nothing, it's another person.
    await desk.open(code)
    await desk.open(code, key="nothing-we-made")
    assert len(await _claims(desk, code)) == 3

    ada, ben = await desk.account(), await desk.account()
    mine = await desk.open(code, user=ada)
    assert mine["in_account"] is True
    # An account needs no key, on any device.
    await desk.open(code, user=ada)
    # Ben, on Ada's computer: her key is hers.
    await desk.open(code, key=mine["key"], user=ben)
    assert len(await _claims(desk, code)) == 5


async def test_a_guest_who_signs_in_keeps_it_in_their_account(desk: Desk) -> None:
    batch = await desk.make()
    [code] = await desk.codes(batch)
    await desk.open(code)
    ada, ben = await desk.account(), await desk.account()
    assert (await desk.open(code, user=ada))["in_account"] is True
    [claim] = await _claims(desk, code)
    assert claim.user_id == ada
    assert [each.user_id for each in await _grants(desk, claim)] == [ada]
    # A friend with the same card opens it, and it stays Ada's.
    assert (await desk.open(code, user=ben))["in_account"] is False
    [claim] = await _claims(desk, code)
    assert claim.user_id == ada


async def test_files_change_after_the_cards_are_printed(desk: Desk) -> None:
    song, bonus = await desk.file("Song"), await desk.file("Bonus track")
    batch = await desk.make(song, count=2)
    first, second = await desk.codes(batch)
    await desk.open(first)
    batch = await desk.change(batch, files=[str(bonus)])
    # Added later: there. Taken off: still theirs, after what the codes give now.
    assert [each["title"] for each in (await desk.open(first))["files"]] == ["Bonus track", "Song"]
    assert [each["title"] for each in (await desk.open(second))["files"]] == ["Bonus track"]


async def test_stopped_ended_and_used_only_stop_whoever_is_new(desk: Desk, later: Later) -> None:
    ends = (clock.now() + timedelta(days=1)).isoformat()
    batch = await desk.make(count=2, ends_at=ends)
    first, second = await desk.codes(batch)
    await desk.open(first)

    batch_id = uuid.UUID(batch["id"])
    await desk.run(service.stop, batch_id, True, by=desk.staff)
    assert (await desk.view(batch_id))["state"] == "stopped"
    assert await desk.refused(service.open_code, second, None, None) == "download-codes.stopped"
    assert (await desk.open(first))["files"]
    await desk.run(service.stop, batch_id, False, by=desk.staff)
    assert (await desk.view(batch_id))["state"] == "on"

    later.go(timedelta(days=2))
    assert (await desk.view(batch_id))["state"] == "ended"
    assert await desk.refused(service.open_code, second, None, None) == "download-codes.ended"
    assert (await desk.open(first))["files"]
    # Its words change, its last day stays the one gone by; a new one can't be in the past.
    batch = await desk.change(await desk.view(batch_id), name="Tour CD, second pressing")
    past = (clock.now() - timedelta(hours=1)).isoformat()
    assert (
        await desk.refused(service.change, *desk.changing(batch, ends_at=past), by=desk.staff)
        == "download-codes.not_usable"
    )
    await desk.change(batch, ends_at=None)
    assert (await desk.open(second))["name"] == "Tour CD, second pressing"
    assert (await desk.view(batch_id))["state"] == "used"


async def test_what_isnt_a_code_is_refused_the_same(desk: Desk) -> None:
    for typed in ("hello", codes.make(), ""):
        assert (
            await desk.refused(service.open_code, typed, None, None) == "download-codes.not_found"
        )
        assert await desk.refused(service.find, typed) == "download-codes.not_found"


async def test_nothing_downloads_before_the_code_is_opened(desk: Desk) -> None:
    file = await desk.file()
    batch = await desk.make(file, shared=True, count=5)
    refused = await desk.refused(service.link, batch["code"], None, file, None)
    assert refused == "download-codes.not_opened"
    opened = await desk.open(batch["code"])
    other = await desk.file()
    refused = await desk.refused(service.link, batch["code"], opened["key"], other, None)
    assert refused == "downloads.file_not_found"


async def test_someone_else_changed_them_first(desk: Desk) -> None:
    batch = await desk.make(shared=True, count=3)
    await desk.open(batch["code"])
    await desk.open(batch["code"])
    now = await desk.change(batch, name="Shirts", count=4)
    assert (now["name"], now["count"], now["opened"], now["version"]) == ("Shirts", 4, 2, 2)
    old = desk.changing(batch, name="Hats")
    assert await desk.refused(service.change, *old, by=desk.staff) == "download-codes.changed"
    fewer = desk.changing(now, count=1)
    assert await desk.refused(service.change, *fewer, by=desk.staff) == "download-codes.not_usable"
    assert (await desk.change(now, count=2))["state"] == "used"


async def test_deleted_only_while_nobody_has_opened_one(desk: Desk) -> None:
    batch = await desk.make(count=3)
    batch_id = uuid.UUID(batch["id"])
    await desk.run(service.delete, batch_id, by=desk.staff)
    assert await desk.refused(service.view, batch_id) == "download-codes.batch_not_found"

    batch = await desk.make(count=3)
    [_, code, _] = await desk.codes(batch)
    await desk.open(code)
    kept = await desk.refused(service.delete, uuid.UUID(batch["id"]), by=desk.staff)
    assert kept == "download-codes.opened"


async def test_a_file_the_codes_give_cant_be_deleted(desk: Desk) -> None:
    from downloads.service import delete_file

    file = await desk.file()
    batch = await desk.make(file, name="Hang tags")
    async with desk.database.sessions() as db:
        with pytest.raises(Problem) as caught:
            await delete_file(db, file, by=desk.staff)
    assert caught.value.code == "downloads.in_use"
    assert "Given by the codes for Hang tags" in str(caught.value.extra) + caught.value.detail

    other = await desk.file()
    await desk.change(batch, files=[str(other)])
    await desk.run(delete_file, file, by=desk.staff)
    gone = desk.changing(await desk.view(batch["id"]), files=[str(file)])
    assert await desk.refused(service.change, *gone, by=desk.staff) == "download-codes.not_usable"


async def test_the_list_pages_newest_first(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    made = [await desk.make(name=f"Batch {n}") for n in range(3)]
    monkeypatch.setattr(service, "PAGE_SIZE", 2)
    first = await desk.run(service.batches)
    assert [each["id"] for each in first["items"]] == [made[2]["id"], made[1]["id"]]
    second = await desk.run(service.batches, cursor=first["next_cursor"])
    assert second["items"][0]["id"] == made[0]["id"]
    assert await desk.refused(service.batches, cursor="x") == "download-codes.not_usable"


async def test_staff_look_up_a_code_and_get_the_list(desk: Desk) -> None:
    batch = await desk.make(count=2)
    first, second = await desk.codes(batch)
    await desk.open(first)
    found = await desk.run(service.find, first)
    assert (found["name"], found["state"], found["opened"]) == ("Tour CD", "used", 1)
    assert found["opened_at"]
    assert found["files"][0]["uses_left"] == 5
    unused = await desk.run(service.find, second)
    assert (unused["state"], unused["opened"], unused["files"]) == ("on", 0, [])

    listed = await desk.run(service.listed, uuid.UUID(batch["id"]), by=desk.staff)
    head, *rows = listed.splitlines()
    assert head == "code,link,opened"
    assert re.fullmatch(rf"{first},https?://[^,]+/code#{first},\d{{4}}-\d\d-\d\d", rows[0])
    assert rows[1].endswith(f"/code#{second},")


async def test_staff_allow_more_to_whoever_ran_out(desk: Desk) -> None:
    batch = await desk.make(uses=2)
    [code] = await desk.codes(batch)
    early = await desk.refused(service.allow_more, code, by=desk.staff)
    assert early == "download-codes.not_opened"
    await desk.open(code)
    found = await desk.run(service.allow_more, code, by=desk.staff)
    assert [each["uses_left"] for each in found["files"]] == [4]
    shared = await desk.make(shared=True, count=9)
    await desk.open(shared["code"])
    refused = await desk.refused(service.allow_more, shared["code"], by=desk.staff)
    assert refused == "download-codes.not_opened"


async def test_no_code_is_kept_or_said_in_the_open(desk: Desk) -> None:
    from kernel.models import AuditEvent

    batch = await desk.make(count=2)
    all_codes = await desk.codes(batch)
    await desk.run(service.printed, uuid.UUID(batch["id"]), by=desk.staff)
    async with desk.database.sessions() as db:
        rows = list(await db.scalars(select(Code).where(Code.batch_id == uuid.UUID(batch["id"]))))
        said = list(await db.scalars(select(AuditEvent).where(AuditEvent.target_id == batch["id"])))
        claims = await db.scalar(select(func.count()).select_from(Claim))
    assert claims is not None
    assert {crypto.open(row.sealed) for row in rows} == set(all_codes)
    kept = " ".join(f"{row.digest} {row.sealed}" for row in rows)
    kept += " ".join(f"{row.action} {row.details}" for row in said)
    assert len(said) == 3
    assert not [code for code in all_codes if code in kept or code.replace("-", "") in kept]


async def test_what_an_account_opened_is_exported_and_forgotten(desk: Desk) -> None:
    from download_codes import privacy

    from kernel.privacy import Subject

    ada = await desk.account()
    batch = await desk.make(name="Shirts", shared=True, count=5)
    await desk.open(batch["code"], user=ada)
    subject = Subject(user_id=ada, email="ada@site.test")
    told: Any = await desk.run(privacy.export_user_data, subject)
    assert [each["for"] for each in told["codes_opened"]] == ["Shirts"]
    await desk.run(privacy.delete_user_data, subject)
    [claim] = await _claims(desk, batch["code"])
    assert claim.user_id is None
    assert (await desk.view(batch["id"]))["opened"] == 1
