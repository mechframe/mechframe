"""Made-up people (hook 21, decision 0168; contract `dev plans/contracts/test-copy.md` §2):
what a module may say, what stops a copy before it's made, and what becomes of each kind
of column. The tables here are made inside each test's transaction and go with it; that
every MechFrame module says enough is `tests/test_made_up.py`'s."""

from __future__ import annotations

import importlib.util
import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, load_module, made_up
from kernel.auth.models import User, UserRole
from kernel.db import Base, Database
from kernel.models import CopyMark, Job
from kernel.modules import InstalledModule, Manifest
from kernel.settings import settings

from .conftest import AppFactory

OWNER = "me@studio.test"


def _module(
    module_id: str, *tables: str, said: Any = None, about_people: bool = True
) -> InstalledModule:
    manifest = Manifest.from_dict(
        {
            "id": module_id,
            "name": module_id.title(),
            "version": "0.1.0",
            "tables": list(tables),
            "data_hooks": {"export": False, "delete": about_people},
        }
    )
    return InstalledModule(manifest, made_up=said)


def _say(*modules: InstalledModule) -> None:
    made_up.install(made_up.build(modules))


@pytest.fixture(autouse=True)
def _restore(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(made_up, "_modules", ())


@pytest_asyncio.fixture
async def copied(database: Database) -> AsyncIterator[AsyncSession]:
    """A session whose work, tables and all, is thrown away."""
    async with database.sessions() as db:
        yield db
        await db.rollback()


async def _table(db: AsyncSession, name: str, columns: str) -> None:
    await db.execute(text(f"CREATE TABLE {name} ({columns})"))


async def _person(db: AsyncSession, email: str, *, role: str | None = None, **fields: Any) -> User:
    user = User(email=email, email_normal=email.lower(), **fields)
    db.add(user)
    await db.flush()
    if role is not None:
        db.add(UserRole(user_id=user.id, role_id=role))
        await db.flush()
    return user


async def _make(db: AsyncSession, **given: Any) -> made_up.Done:
    """A copy made of the whole test database, on top of it: rolled back after."""
    return await made_up.make(
        db, await made_up.plan(db), **{"owner": OWNER, "of": "studio.test", **given}
    )


async def _owner(db: AsyncSession) -> User:
    """An owner who has been here longer than any other test's."""
    return await _person(
        db,
        f"owner-{uuid.uuid4().hex[:8]}@live.test",
        role="owner",
        created_at=clock.now().replace(year=2001),
    )


# --- what a module may say -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "why"),
    [
        ({}, "photos's MADE_UP is"),
        (["photos_photo"], "photos's MADE_UP is"),
        ({"blog_post": made_up.EMPTIED}, "names blog_post, which its module.json doesn't"),
        ({"photos_photo": "emptied"}, "what becomes of photos_photo"),
        ({"photos_photo": {"title": "kept"}}, "what becomes of photos_photo"),
        ({"photos_photo": {"title": made_up.EMPTIED}}, "what becomes of photos_photo"),
    ],
)
def test_what_isnt_one_is_refused(said: Any, why: str, app_factory: AppFactory) -> None:
    with pytest.raises(ValueError, match=why):
        made_up.build([_module("photos", "photos_photo", said=said)])
    with pytest.raises(RuntimeError, match=r"Refusing to start: .*MADE_UP"):
        app_factory([_module("photos", "photos_photo", said=said, about_people=False)])


def test_stand_ins_made_wrong_are_refused() -> None:
    with pytest.raises(ValueError, match="goes by a column"):
        made_up.name_by()
    for shape in ("LIC", "a'?", "a:?", "?" * 65):
        with pytest.raises(ValueError, match="is no shape"):
            made_up.code_like(shape)
    with pytest.raises(ValueError, match="no name for a fixed value"):
        made_up.fixed("Last four", "0000")


def test_a_module_s_made_up_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    module_id = f"made{uuid.uuid4().hex[:8]}"
    folder = tmp_path / "backend" / module_id
    folder.mkdir(parents=True)
    (folder / "__init__.py").write_text("", "utf-8")
    (folder / "privacy.py").write_text(
        f'from kernel import made_up\nMADE_UP = {{"{module_id}_note": made_up.EMPTIED}}\n', "utf-8"
    )
    manifest = tmp_path / "module.json"
    manifest.write_text(json.dumps({"id": module_id, "name": "Made", "version": "0.1.0"}), "utf-8")
    monkeypatch.syspath_prepend(str(tmp_path / "backend"))
    importlib.invalidate_caches()
    assert load_module(manifest).made_up == {f"{module_id}_note": made_up.EMPTIED}


# --- the plan --------------------------------------------------------------------------------


@pytest.mark.db
async def test_the_kernel_says_what_becomes_of_each_of_its_tables(copied: AsyncSession) -> None:
    """A column added to the kernel and not named here stops every copy: name it."""
    found = await made_up.plan(copied)
    own = {name for name in Base.metadata.tables if name.startswith(("auth_", "kernel_"))}
    assert own <= set(made_up.KERNEL)
    assert not {name for name in found.unsaid if name.startswith(("auth_", "kernel_", "alembic"))}
    gone = {table for _, table in found.emptied}
    assert {"auth_session", "auth_totp", "auth_token", "kernel_job", "kernel_audit_event"} <= gone


@pytest.mark.db
@pytest.mark.parametrize(
    ("columns", "said", "why"),
    [
        (
            "id uuid, nickname text",
            {},
            r"photos doesn't say what becomes of photos_photo\.nickname",
        ),
        ("id uuid, meta jsonb", {}, r"photos_photo\.meta"),
        ("id uuid, tags text[]", {}, r"photos_photo\.tags"),
        ("id uuid, ip inet", {}, r"photos_photo\.ip"),
        ("id uuid", {"gone": made_up.WORDS}, r"photos_photo\.gone, which isn't there"),
        ("meta jsonb", {"meta": made_up.WORDS}, "a stand-in for words, and it's jsonb"),
        ("nick text NOT NULL", {"nick": made_up.NOTHING}, "and it can't be empty"),
        ("nick text", {"nick": made_up.name_by("user_id")}, "goes by user_id, which isn't there"),
    ],
)
async def test_what_nobody_settled_stops_it(
    copied: AsyncSession, columns: str, said: Any, why: str
) -> None:
    await _table(copied, "photos_photo", columns)
    _say(_module("photos", "photos_photo", said={"photos_photo": said}))
    with pytest.raises(made_up.Unsure, match=why):
        await made_up.plan(copied)


@pytest.mark.db
async def test_ids_numbers_dates_and_switches_need_no_naming(copied: AsyncSession) -> None:
    await _table(
        copied,
        "photos_photo",
        "id uuid, n integer, big bigint, at timestamptz, day date, price numeric, shown boolean, "
        "words text, found tsvector GENERATED ALWAYS AS (to_tsvector('english', words)) STORED",
    )
    _say(_module("photos", "photos_photo", said={"photos_photo": made_up.kept("words")}))
    found = await made_up.plan(copied)
    assert ("public", "photos_photo") not in found.emptied
    assert ('"photos_photo"', '"words"') in found.words


@pytest.mark.db
async def test_a_table_nobody_speaks_for_comes_along_empty(copied: AsyncSession) -> None:
    for name in ("quiet_note", "plain_note", "stray_note", "said_note"):
        await _table(copied, name, "words text")
    await copied.execute(text("CREATE SCHEMA aside"))
    await _table(copied, "aside.plain_note", "words text")
    _say(
        _module("quiet", "quiet_note"),
        _module("plain", "plain_note", about_people=False),
        _module("said", "said_note", said={"said_note": made_up.EMPTIED}),
    )
    found = await made_up.plan(copied)
    gone, unsaid = set(found.emptied), set(found.unsaid)
    # It keeps something about people and doesn't say what becomes of it.
    assert ("public", "quiet_note") in gone
    assert "quiet_note" in unsaid
    # It keeps nothing about people.
    assert ("public", "plain_note") not in gone
    assert "plain_note" not in unsaid
    # No module's, in the site's own schema or another.
    assert ("public", "stray_note") in gone
    assert "stray_note" in unsaid
    assert ("aside", "plain_note") in gone
    assert "aside.plain_note" in unsaid
    # Emptied on its module's own word isn't a surprise.
    assert ("public", "said_note") in gone
    assert "said_note" not in unsaid


@pytest.mark.db
async def test_a_table_kept_cant_point_at_one_that_isnt(copied: AsyncSession) -> None:
    await _table(copied, "photos_album", "id uuid PRIMARY KEY")
    await _table(copied, "photos_photo", "album_id uuid REFERENCES photos_album")
    _say(
        _module(
            "photos",
            "photos_album",
            "photos_photo",
            said={"photos_album": made_up.EMPTIED, "photos_photo": {}},
        )
    )
    with pytest.raises(made_up.Unsure, match="photos_photo points at photos_album"):
        await made_up.plan(copied)


# --- what becomes of each column -------------------------------------------------------------

NOTE = {
    "email": made_up.EMAIL,
    "name": made_up.name_by("user_id", "email"),
    "body": made_up.WORDS,
    "html": made_up.html_of("body"),
    "token": made_up.CODE,
    "number": made_up.code_like("LIC-????-????"),
    "blanked": made_up.BLANK,
    "gone": made_up.NOTHING,
    "card": made_up.fixed("card", "0000"),
    "address": made_up.fixed("address", {"line1": "1 Example Street", "city": "Springfield"}),
    **made_up.kept("topic"),
}


async def _notes(db: AsyncSession) -> None:
    await _table(
        db,
        "said_note",
        "n integer, user_id uuid, email varchar(320), name varchar(80), body text, html text, "
        "token varchar(64), number varchar(24) UNIQUE, blanked text NOT NULL DEFAULT '', "
        "gone varchar(64), card varchar(4), address jsonb, topic text",
    )
    _say(_module("said", "said_note", said={"said_note": NOTE}))


async def _add(db: AsyncSession, n: int, **values: Any) -> None:
    row = {"n": n, "blanked": "secret", **values}
    names = ", ".join(row)
    given = ", ".join(
        f"CAST(CAST(:{name} AS text) AS jsonb)" if name == "address" else f":{name}" for name in row
    )
    await db.execute(text(f"INSERT INTO said_note ({names}) VALUES ({given})"), row)  # noqa: S608


async def _rows(db: AsyncSession) -> dict[int, Any]:
    rows = (await db.execute(text("SELECT * FROM said_note"))).mappings()
    return {int(row["n"]): dict(row) for row in rows}


@pytest.mark.db
async def test_one_person_is_one_made_up_person(copied: AsyncSession) -> None:
    await _owner(copied)
    who = await _person(copied, "Rosa.Diaz@mail.test", display_name="Rosa Diaz")
    await _notes(copied)
    body = "My number is 555 0100, call me after six. " * 9
    await _add(
        copied,
        1,
        user_id=who.id,
        email="rosa.diaz@MAIL.test",
        name="Rosa Diaz",
        body=body,
        html=f"<p>{body}</p>",
        token="a" * 40,
        number="LIC-ROSA-DIAZ",
        gone="Rosa",
        card="4242",
        address=json.dumps({"line1": "9 Rosa Lane", "city": "Austin"}),
        topic="Booking",
    )
    await _add(copied, 2, email="rosa.diaz@mail.test", name="R. Diaz", body="Hi", number="LIC-2")
    await _add(copied, 3, email="sam@mail.test", name="Sam", body="H", html="<p>H</p>")
    await _add(copied, 4, email="", name="", body="", html="", token="", card="")
    await _add(copied, 5, user_id=who.id)

    done = await _make(copied)
    await copied.refresh(who)
    rows = await _rows(copied)
    first, second, third, blank, none = (rows[n] for n in range(1, 6))

    # Everything of theirs still belongs together, and none of it is theirs.
    assert first["email"] == second["email"] == who.email == who.email_normal
    assert first["email"].startswith("person-")
    assert first["email"].endswith("@example.invalid")
    assert third["email"] not in (first["email"], "sam@mail.test")
    # By account where there is one, as their own name goes; else by address.
    assert first["name"] == who.display_name != "Rosa Diaz"
    assert second["name"] not in ("R. Diaz", "")
    assert len(first["name"].split()) == 2
    # The page is as long as it was.
    assert abs(len(first["body"]) - len(body)) <= 1
    assert "555" not in first["body"] + first["html"]
    assert first["html"].startswith("<p>These words")
    assert first["html"].endswith("</p>")
    assert second["body"] == "Th"
    assert third["body"] == "T"
    assert third["html"] == "<p>T</p>"
    # What opens something, or is checked somewhere, opens nothing.
    assert len(first["token"]) == 40
    assert set(first["token"]) != {"a"}
    assert made_up_like(first["number"])
    assert first["number"] != "LIC-ROSA-DIAZ"
    assert first["blanked"] == ""
    assert first["gone"] is None
    assert first["card"] == "0000"
    assert first["address"] == {"line1": "1 Example Street", "city": "Springfield"}
    # And what the site says itself stays.
    assert first["topic"] == "Booking"

    # Nothing stays nothing.
    assert {blank[name] for name in ("email", "name", "body", "html", "token", "card")} == {""}
    assert all(none[name] is None for name in NOTE if name != "blanked")
    assert done.rows["said_note"] == 5
    assert done.accounts >= 2


def made_up_like(number: str) -> bool:
    head, *groups = number.split("-")
    letters = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    return (
        head == "LIC"
        and [len(each) for each in groups] == [4, 4]
        and set("".join(groups)) <= letters
    )


@pytest.mark.db
async def test_two_copies_make_up_different_people(database: Database) -> None:
    seen = []
    for _ in range(2):
        async with database.sessions() as db:
            await _owner(db)
            await _notes(db)
            await _add(db, 1, email="rosa.diaz@mail.test", token="same")
            await _make(db)
            seen.append((await _rows(db))[1])
            await db.rollback()
    assert seen[0]["email"] != seen[1]["email"]
    assert seen[0]["token"] != seen[1]["token"]


# --- the kernel's own part -------------------------------------------------------------------


@pytest.mark.db
async def test_only_the_owner_can_get_in(copied: AsyncSession) -> None:
    owner = await _owner(copied)
    await _person(copied, "second-owner@live.test", role="owner")
    staff = await _person(copied, "editor@live.test", role="editor", password_hash="argon2")
    await _make(copied, owner=" Me@Studio.test ")
    await copied.refresh(owner)
    await copied.refresh(staff)
    assert (owner.email, owner.email_normal) == ("Me@Studio.test", OWNER)
    assert staff.password_hash is None
    assert staff.email.endswith("@example.invalid")
    real = await copied.scalar(
        select(func.count()).select_from(User).where(~User.email.like("%@example.invalid"))
    )
    assert real == 1


@pytest.mark.db
async def test_a_site_with_no_owner_isnt_copied(copied: AsyncSession) -> None:
    await copied.execute(text("DELETE FROM auth_user_role WHERE role_id = 'owner'"))
    with pytest.raises(made_up.Unsure, match="no owner yet"):
        await _make(copied)


@pytest.mark.db
async def test_its_saved_keys_stay_behind(copied: AsyncSession, app_factory: AppFactory) -> None:
    app_factory([])  # so the kernel's own sections are known, the AI's key among them
    await _owner(copied)
    for section, values in (
        ("kernel.ai", {"api_key": {"sealed": "v1:sealed", "changes": 2}, "model": "a-model"}),
        ("kernel.site", {"description": "A studio"}),
        ("gone-module", {"token": {"sealed": "v1:sealed"}}),
    ):
        await copied.execute(
            text(
                'INSERT INTO kernel_setting (module_id, "values", version) VALUES '
                "(:id, CAST(CAST(:values AS text) AS jsonb), 1) "
                'ON CONFLICT (module_id) DO UPDATE SET "values" = excluded."values"'
            ),
            {"id": section, "values": json.dumps(values)},
        )
    assert "kernel.ai" in settings.models
    done = await _make(copied)
    rows = (await copied.execute(text('SELECT module_id, "values" FROM kernel_setting'))).all()
    kept = {str(row[0]): row[1] for row in rows}
    assert kept["kernel.ai"] == {"model": "a-model"}
    assert kept["kernel.site"] == {"description": "A studio"}
    assert "gone-module" not in kept
    assert "kernel.ai" in done.secrets
    assert "kernel.site" not in done.secrets
    assert "sealed" not in json.dumps(kept)


@pytest.mark.db
async def test_it_says_what_it_is_and_search_is_made_again(copied: AsyncSession) -> None:
    await _owner(copied)
    made_at = clock.now()
    await _make(copied, buckets={"b" * 64, "a" * 64}, made_at=made_at)
    marks = list(await copied.scalars(select(CopyMark)))
    assert [(each.of, each.made_at, each.buckets) for each in marks] == [
        ("studio.test", made_at, ["a" * 64, "b" * 64])
    ]
    waiting = await copied.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.name == "kernel.search_reindex", Job.state == "queued")
    )
    assert waiting


@pytest.mark.db
async def test_an_address_left_in_the_site_s_own_words_is_told(copied: AsyncSession) -> None:
    """Not changed, since they're the site's words: said, so somebody looks."""
    await _owner(copied)
    await _person(copied, "Rosa.Diaz@mail.test")
    await _table(copied, "plain_note", "words text, more jsonb, tags text[]")
    rows = [
        ("Ask rosa.diaz@MAIL.test about it.", {"to": "rosa.diaz@mail.test"}, ["x"]),
        ("Write to hello@studio.test", {"to": "nobody@else.test"}, ["rosa.diaz@mail.test"]),
        ("notrosa.diaz@mail.test, rosa.diaz@mail.test.example", {}, []),
    ]
    for words, more, tags in rows:
        await copied.execute(
            text("INSERT INTO plain_note VALUES (:w, CAST(CAST(:m AS text) AS jsonb), :t)"),
            {"w": words, "m": json.dumps(more), "t": tags},
        )
    _say(_module("plain", "plain_note", about_people=False))
    done = await _make(copied, owner="hello@studio.test")
    found = {name: n for name, n in done.left.items() if name.startswith("plain_note")}
    assert found == {"plain_note.words": 1, "plain_note.more": 1, "plain_note.tags": 1}
