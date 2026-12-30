"""Hook 15, versions and a trash (decision 0134; `dev plans/contracts/revisions.md`),
over HTTP only, on the probe's notes and then on every type of the harness's
modules that gives a source.

A save is a version, which can be looked at and brought back; a delete puts the
thing in the trash for 30 days, from which it comes back as a draft with its old
id; and who may do any of it is what the type's own permissions say."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest

from .conftest import Api

pytestmark = pytest.mark.db

NOTES = "/api/probe/notes"
REVISIONS = "/api/kernel/admin/revisions"
TRASH = "/api/kernel/admin/trash"
PROBE = "/api/kernel/admin/modules/probe"
EMPTY = "kernel.empty_trash"
DAY = 24 * 60 * 60


async def _staff(api: Api, role: str = "admin") -> Api:
    """A browser of its own, signed in as a new account with `role`."""
    browser = api.another_browser()
    await browser.signed_in_as(await api.make_user(roles=[role], totp=True))
    return browser


async def _note(browser: Api, title: str = "Gather", **more: Any) -> tuple[str, dict[str, Any]]:
    """A new note, and its words as `_save` sends them."""
    words = {"slug": f"note-{uuid.uuid4().hex[:12]}", "title": title, "body": "First words."}
    words |= more
    made = await browser.http.post(NOTES, json=words)
    assert made.status_code == 201, made.text
    return made.json()["id"], words


async def _save(browser: Api, note: str, words: dict[str, Any], version: int) -> int:
    saved = await browser.http.put(f"{NOTES}/{note}", json={**words, "version": version})
    assert saved.status_code == 200, saved.text
    now: int = saved.json()["version"]
    return now


async def _versions(browser: Api, note: str) -> dict[str, Any]:
    found = await browser.http.get(REVISIONS, params={"type": "probe.note", "id": note})
    assert found.status_code == 200, found.text
    page: dict[str, Any] = found.json()
    return page


async def _in_trash(browser: Api, note: str) -> list[dict[str, Any]]:
    found = await browser.http.get(TRASH, params={"type": "probe.note", "thing": note})
    assert found.status_code == 200, found.text
    items: list[dict[str, Any]] = found.json()["items"]
    return items


async def _delete(browser: Api, note: str) -> dict[str, Any]:
    gone = await browser.http.delete(f"{NOTES}/{note}")
    assert gone.status_code == 204, gone.text
    [held] = await _in_trash(browser, note)
    return held


async def _opens(browser: Api, note: str) -> int:
    """Whether what the note's delete puts off is still there (the probe's hook 9)."""
    return (await browser.http.get(f"/api/probe/things/note-{note}")).status_code


# --- versions --------------------------------------------------------------------------------


async def test_a_changed_note_reads_as_it_did_after_its_version_is_brought_back(api: Api) -> None:
    staff, other = await _staff(api), await _staff(api)
    note, words = await _note(staff)
    tagged = await staff.http.put(
        f"{NOTES}/{note}/terms", json={"vocabulary": "topics", "slugs": ["dub"]}
    )
    assert tagged.status_code == 200, tagged.text
    changed = {**words, "title": "Scatter", "body": "Second words."}
    version = await _save(other, note, changed, 1)
    page = await _versions(staff, note)
    assert [(each["number"], each["now"]) for each in page["items"]] == [(2, True), (1, False)]
    assert page["live"] is False

    old = page["items"][1]["id"]
    shown = await staff.http.get(f"{REVISIONS}/{old}")
    assert shown.status_code == 200, shown.text
    assert shown.json()["changes"] == [
        {"key": "title", "label": "Title", "then": "Gather", "now": "Scatter"},
        {"key": "body", "label": "Note", "then": "First words.", "now": "Second words."},
    ]
    back = await staff.http.post(f"{REVISIONS}/{old}/restore", json={"version": version})
    assert back.status_code == 200, back.text
    assert back.json() == {"version": version + 1, "left_out": []}

    page = await _versions(staff, note)
    assert [each["number"] for each in page["items"]] == [3, 2, 1]
    again = await staff.http.get(f"{REVISIONS}/{old}")
    assert again.json()["changes"] == [], "it reads as it did, its topic too"
    undone = await staff.http.get(f"{REVISIONS}/{page['items'][1]['id']}")
    assert len(undone.json()["changes"]) == 2, "and bringing it back can itself be undone"


async def test_a_save_that_changes_nothing_keeps_nothing(api: Api) -> None:
    staff = await _staff(api)
    note, words = await _note(staff)
    await _save(staff, note, words, 1)
    assert [each["number"] for each in (await _versions(staff, note))["items"]] == [1]


async def test_one_persons_saves_within_ten_minutes_are_one_version(api: Api) -> None:
    staff, other = await _staff(api), await _staff(api)
    note, words = await _note(staff)
    version = 1
    for body in ("Second.", "Third."):
        version = await _save(staff, note, {**words, "body": body}, version)
    assert len((await _versions(staff, note))["items"]) == 1
    version = await _save(other, note, {**words, "body": "Somebody else's."}, version)
    version = await _save(staff, note, {**words, "body": "Mine again."}, version)
    assert len((await _versions(staff, note))["items"]) == 3
    published = await staff.http.post(f"{NOTES}/{note}/publish")
    assert published.status_code == 204, published.text
    version = await _save(staff, note, {**words, "body": "Once it was live."}, version)
    assert len((await _versions(staff, note))["items"]) == 4, "it went live between the two"
    await api.advance(11 * 60)
    await _save(staff, note, {**words, "body": "Eleven minutes on."}, version)
    page = await _versions(staff, note)
    assert len(page["items"]) == 5
    assert page["live"] is True


async def test_what_visitors_saw_is_a_version_still_after_its_taken_down_and_changed(
    api: Api,
) -> None:
    """Published and taken down within the ten minutes, neither of which is a
    save: the words it was live with stay a version of their own (Codex on #347)."""
    staff = await _staff(api)
    note, words = await _note(staff)
    for step in ("publish", "unpublish"):
        done = await staff.http.post(f"{NOTES}/{note}/{step}")
        assert done.status_code == 204, done.text
    await _save(staff, note, {**words, "body": "What nobody saw."}, 1)
    [_, seen] = (await _versions(staff, note))["items"]
    was = await staff.http.get(f"{REVISIONS}/{seen['id']}")
    assert [each["then"] for each in was.json()["changes"]] == [words["body"]]


async def test_a_version_never_goes_over_somebody_elses_save(api: Api) -> None:
    staff, other = await _staff(api), await _staff(api)
    note, words = await _note(staff)
    await _save(other, note, {**words, "body": "Theirs."}, 1)
    old = (await _versions(staff, note))["items"][1]["id"]
    refused = await staff.http.post(f"{REVISIONS}/{old}/restore", json={"version": 1})
    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "probe.note_changed", "the module's own words"
    page = await _versions(staff, note)
    assert [(each["number"], each["now"]) for each in page["items"]] == [(2, True), (1, False)]


async def test_the_versions_are_for_who_may_edit_the_type(api: Api) -> None:
    editor, member = await _staff(api, "editor"), api.another_browser()
    await member.signed_in_as(await api.make_user())
    note, _ = await _note(editor)
    version = (await _versions(editor, note))["items"][0]["id"]
    for path in (f"{REVISIONS}?type=probe.note&id={note}", f"{REVISIONS}/{version}", TRASH):
        assert (await member.http.get(path)).status_code == 403
        assert (await api.http.get(path)).status_code == 401
    restore = f"{REVISIONS}/{version}/restore"
    assert (await member.http.post(restore, json={"version": 1})).status_code == 403
    assert (await editor.http.get(f"{REVISIONS}/{uuid.uuid4()}")).status_code == 404
    nothing = {"type": "probe.nothing", "id": note}
    assert (await editor.http.get(REVISIONS, params=nothing)).status_code == 404


# --- the trash --------------------------------------------------------------------------------


async def test_a_deleted_note_comes_back_as_a_draft_with_its_id_and_what_was_kept(api: Api) -> None:
    staff = await _staff(api)
    note, words = await _note(staff, "Held")
    person = await api.make_user()
    assert (await staff.http.post(f"{NOTES}/{note}/publish")).status_code == 204
    reader = api.another_browser()
    granted = await staff.http.put(
        f"/api/probe/things/note-{note}/grants", json={"user_id": person.id}
    )
    assert granted.status_code == 204, granted.text
    await reader.signed_in_as(person)
    assert (await api.http.get(f"{NOTES}/{words['slug']}")).status_code == 200

    held = await _delete(staff, note)
    assert (held["label"], held["title"]) == ("Note", "Held")
    assert held["by"] is not None
    assert (await api.http.get(f"{NOTES}/{words['slug']}")).status_code == 404, "gone at once"
    assert await _opens(reader, note) == 200, "what its delete puts off is still there"

    back = await staff.http.post(f"{TRASH}/{held['id']}/restore")
    assert back.status_code == 200, back.text
    assert back.json() == {
        "type": "probe.note",
        "label": "Note",
        "thing_id": note,
        "title": "Held",
        "link": f"/admin/probe/{note}",
        "version": 1,
        "live": False,
        "left_out": [],
    }
    assert await _in_trash(staff, note) == []
    assert (await api.http.get(f"{NOTES}/{words['slug']}")).status_code == 404, "a draft"
    assert (await staff.http.post(f"{NOTES}/{note}/publish")).status_code == 204
    assert (await api.http.get(f"{NOTES}/{words['slug']}")).status_code == 200, "the same id"
    assert await _opens(reader, note) == 200


async def test_what_couldnt_come_back_is_named_and_a_taken_address_is_left_alone(api: Api) -> None:
    staff = await _staff(api)
    note, words = await _note(staff)
    gone = f"t{uuid.uuid4().hex[:8]}"
    tagged = await staff.http.put(
        f"{NOTES}/{note}/terms", json={"vocabulary": "topics", "slugs": [gone]}
    )
    assert tagged.status_code == 200, tagged.text
    held = await _delete(staff, note)
    terms = await staff.http.get("/api/kernel/terms", params={"vocabulary": "topics", "limit": 500})
    [term] = [each["id"] for each in terms.json()["items"] if each["slug"] == gone]
    dropped = await staff.http.delete(f"/api/kernel/admin/terms/{term}")
    assert dropped.status_code == 204, dropped.text
    taken, _ = await _note(staff, "The new one", slug=words["slug"])
    assert (await staff.http.post(f"{NOTES}/{taken}/publish")).status_code == 204

    back = await staff.http.post(f"{TRASH}/{held['id']}/restore")
    assert back.status_code == 200, back.text
    assert back.json()["left_out"] == [f"the topic {gone}"]
    assert (await staff.http.post(f"{NOTES}/{note}/publish")).status_code == 204
    assert (await api.http.get(f"{NOTES}/{words['slug']}")).json()["title"] == "The new one"
    assert (await api.http.get(f"{NOTES}/{words['slug']}-2")).json()["title"] == "Gather"


async def test_of_two_people_restoring_one_thing_one_does(api: Api) -> None:
    one, two = await _staff(api), await _staff(api)
    note, _ = await _note(one)
    held = await _delete(one, note)
    path = f"{TRASH}/{held['id']}/restore"
    answers = await asyncio.gather(one.http.post(path), two.http.post(path))
    assert sorted(each.status_code for each in answers) == [200, 404]
    [late] = [each for each in answers if each.status_code == 404]
    assert late.json()["code"] == "kernel.trash_not_found"


async def test_who_may_not_delete_the_type_never_sees_it_in_the_trash(api: Api) -> None:
    admin, editor = await _staff(api), await _staff(api, "editor")
    theirs, _ = await _note(admin, "The admin's")
    own, _ = await _note(editor, "The editor's own")
    held = await _delete(admin, theirs)
    mine = await _delete(editor, own)
    kinds = await editor.http.get(f"{TRASH}/kinds")
    assert {"type": "probe.note", "label": "Note"} in kinds.json()["kinds"]
    assert await _in_trash(editor, theirs) == []
    assert len(await _in_trash(admin, own)) == 1
    for refused in (
        await editor.http.post(f"{TRASH}/{held['id']}/restore"),
        await editor.http.delete(f"{TRASH}/{held['id']}"),
    ):
        assert refused.status_code == 403, refused.text
    assert (await editor.http.post(f"{TRASH}/{mine['id']}/restore")).status_code == 200


async def test_deleted_forever_nothing_of_it_is_left(api: Api) -> None:
    staff, person = await _staff(api), await api.make_user()
    note, _ = await _note(staff)
    grant = f"/api/probe/things/note-{note}/grants"
    assert (await staff.http.put(grant, json={"user_id": person.id})).status_code == 204
    reader = api.another_browser()
    await reader.signed_in_as(person)
    version = (await _versions(staff, note))["items"][0]["id"]
    held = await _delete(staff, note)
    assert (await staff.http.delete(f"{TRASH}/{held['id']}")).status_code == 204
    assert await _in_trash(staff, note) == []
    assert (await staff.http.get(f"{REVISIONS}/{version}")).status_code == 404
    assert (await staff.http.post(f"{TRASH}/{held['id']}/restore")).status_code == 404
    assert await _opens(reader, note) == 403, "what its delete put off is done"


async def test_the_trash_lets_go_after_thirty_days_and_one_that_fails_waits(api: Api) -> None:
    staff = await _staff(api)
    note, _ = await _note(staff, "Let go")
    stuck, _ = await _note(staff, "explode, this one")
    await _delete(staff, note)
    await _delete(staff, stuck)
    await api.advance(29 * DAY)
    await api.run_hourly(EMPTY)
    staff = await _staff(api)
    assert len(await _in_trash(staff, note)) == 1, "a day to go"
    await api.advance(1 * DAY + 60)
    await api.run_hourly(EMPTY)
    staff = await _staff(api)
    assert await _in_trash(staff, note) == []
    [still] = await _in_trash(staff, stuck)
    back = await staff.http.post(f"{TRASH}/{still['id']}/restore")
    assert back.status_code == 200, "its letting go raised, so it's all still there"


async def test_a_module_switched_off_keeps_its_things_and_shows_none(api: Api) -> None:
    owner = await _staff(api, "owner")
    note, _ = await _note(owner)
    held = await _delete(owner, note)
    assert (await owner.http.put(PROBE, json={"on": False})).status_code == 200
    try:
        await api.advance(31 * DAY)
        await api.run_hourly(EMPTY)
        # Back to today before the switch is thrown again: the audit log is the suite's.
        assert (await api.http.post("/api/_test/reset")).status_code == 204
        owner = await _staff(api, "owner")
        assert (await owner.http.post(f"{TRASH}/{held['id']}/restore")).status_code == 404
        params = {"type": "probe.note", "id": note}
        assert (await owner.http.get(REVISIONS, params=params)).status_code == 404
    finally:
        assert (await owner.http.put(PROBE, json={"on": True})).status_code == 200
    assert (await owner.http.post(f"{TRASH}/{held['id']}/restore")).status_code == 200


async def test_an_erased_persons_things_are_in_no_version_and_no_trash(api: Api) -> None:
    staff, person = await _staff(api), await api.make_user(roles=["editor"], totp=True)
    author = api.another_browser()
    await author.signed_in_as(person)
    kept, words = await _note(author, "Theirs, still up")
    await _save(author, kept, {**words, "body": "Changed."}, 1)
    trashed, _ = await _note(author, "Theirs, in the trash")
    await _delete(author, trashed)
    asked = await author.http.post("/api/auth/account/delete")
    assert asked.status_code == 202, asked.text
    await api.advance(14 * DAY + 60)
    await api.run_hourly("kernel.delete_accounts")
    staff = await _staff(api)
    assert await _in_trash(staff, trashed) == []
    assert (await _versions(staff, kept))["items"] == []
