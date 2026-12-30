"""A piece's versions and the trash (`portfolio.revisions`, hook 15, decision
0134): a version brought back whole and what stays when it can't come, an
artist's hold on their own pieces, and a deleted piece back as it was, a draft."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from portfolio import service
from portfolio.models import Piece
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions, taxonomy
from kernel.models import Revision, Trash

from ..conftest import make_image, make_person, make_role, new_discipline, slug

pytestmark = pytest.mark.db

TYPE = service.CONTENT_TYPE


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """`later(minutes)`: the clock that much on, past the ten minutes that make
    one person's saves one version."""
    ahead = timedelta(0)
    real = clock.now

    def move(minutes: float) -> None:
        nonlocal ahead
        ahead += timedelta(minutes=minutes)

    monkeypatch.setattr(clock, "now", lambda: real() + ahead)
    return move


async def _editor(db: AsyncSession, name: str = "Ana Editor") -> uuid.UUID:
    return await make_person(db, name, role="editor")


async def _artist(db: AsyncSession, name: str = "petro") -> uuid.UUID:
    return await make_person(db, name, role=await make_role(db, service.ADD))


async def _new(db: AsyncSession, by: uuid.UUID, *, manages: bool = True, **fields: Any) -> Piece:
    piece = await service.create(
        db,
        {
            "title": "Harbour at dusk",
            "slug": slug(),
            "discipline": fields.pop("discipline", None) or await new_discipline(db),
            "image_id": str(await make_image(db)),
            **fields,
        },
        by=by,
        manages=manages,
    )
    await db.commit()
    return piece


async def _save(
    db: AsyncSession, piece: Piece, by: uuid.UUID, *, manages: bool = True, **fields: Any
) -> Piece:
    saved = await service.change(
        db, piece.id, piece.version, fields, by=by, manages=manages, adds=True
    )
    await db.commit()
    return saved


async def _version(db: AsyncSession, piece_id: uuid.UUID, number: int) -> uuid.UUID:
    found = await db.scalar(
        select(Revision.id).where(
            Revision.type == TYPE, Revision.thing_id == piece_id, Revision.number == number
        )
    )
    assert found is not None
    return found


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, piece_id: uuid.UUID, number: int
) -> tuple[Piece, list[str]]:
    now = await service.get(db, piece_id)
    restored = await revisions.bring_back(
        db, by, await _version(db, piece_id, number), version=now.version
    )
    await db.commit()
    piece = await service.get(db, piece_id)
    assert restored.version == piece.version
    return piece, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, piece_id: uuid.UUID) -> uuid.UUID:
    """Deletes the piece, and gives its row in the trash."""
    await service.remove(db, piece_id, by=by, manages=True, adds=True)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == piece_id))
    assert found is not None
    return found


async def _restore(db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID) -> tuple[Piece, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _uses(db: AsyncSession, piece_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            text("SELECT image_id FROM media_use WHERE owner = :owner"),
            {"owner": service.owner(piece_id)},
        )
    )


async def _drop_term(db: AsyncSession, by: uuid.UUID, term_slug: str) -> None:
    term = next(each for each in await service.terms(db) if each["slug"] == term_slug)
    await taxonomy.remove(db, uuid.UUID(term["id"]), actor=by)
    await db.commit()


async def _filed(db: AsyncSession, piece: Piece) -> str | None:
    found = (await service.disciplines_of(db, [piece.id]))[piece.id]
    return found["slug"] if found else None


# --- a version -------------------------------------------------------------------------------


async def test_a_version_shows_what_changed_and_comes_back_whole(
    db: AsyncSession, later: Any
) -> None:
    ana, petro = await _editor(db), await _artist(db)
    paint, video = await new_discipline(db, "Paintings"), await new_discipline(db, "Video")
    piece = await _new(
        db, ana, discipline=paint, year=2024, about="Oil on canvas.", artist_id=str(ana)
    )
    old, picture = piece.slug, piece.image_id
    later(11)
    new, image = slug(), await make_image(db, "Boats, later")
    await _save(
        db,
        piece,
        ana,
        title="Harbour, again",
        slug=new,
        discipline=video,
        artist_id=str(petro),
        year=None,
        about="",
        image_id=str(image),
        video_url="https://youtu.be/dQw4w9WgXcQ",
    )
    _, changes, _ = await revisions.shown(db, ana, await _version(db, piece.id, 1))
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Title", "Harbour at dusk", "Harbour, again"),
        ("Address", f"/art/piece/{old}", f"/art/piece/{new}"),
        ("Discipline", "Paintings", "Video"),
        ("By", "Ana Editor", "petro"),
        ("Year", "2024", ""),
        ("About the piece", "Oil on canvas.", ""),
        ("Picture", "A painting (piece.png)", "Boats, later (piece.png)"),
        ("Video", "", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ]
    back, left = await _bring_back(db, ana, piece.id, 1)
    assert left == []
    assert (back.title, back.slug, back.artist_id, back.year, back.about) == (
        "Harbour at dusk",
        old,
        ana,
        2024,
        "Oil on canvas.",
    )
    assert (back.image_id, back.video_url, back.video_id) == (picture, None, None)
    assert await _filed(db, back) == paint
    assert await _uses(db, piece.id) == [picture]


async def test_what_cant_come_stays_as_it_is_and_is_named(
    db: AsyncSession, later: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana, petro = await _editor(db), await _artist(db)
    paint, video = await new_discipline(db), await new_discipline(db)
    piece = await _new(db, ana, discipline=paint, artist_id=str(petro))
    old, first = piece.slug, piece.image_id
    later(11)
    image, now = await make_image(db), slug()
    piece = await _save(
        db,
        piece,
        ana,
        slug=now,
        discipline=video,
        artist_id=str(ana),
        image_id=str(image),
        year=2000,
    )
    await _new(db, ana, slug=old)
    await _drop_term(db, ana, paint)
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": first})
    await db.execute(text("DELETE FROM auth_user_role WHERE user_id = :id"), {"id": petro})
    await db.commit()

    _, changes, _ = await revisions.shown(db, ana, await _version(db, piece.id, 1))
    then = {each.label: each.then for each in changes}
    assert (then["Discipline"], then["Picture"]) == ("A deleted discipline", "A deleted picture")
    back, left = await _bring_back(db, ana, piece.id, 1)
    assert left == [f"the address /art/piece/{old}", "the discipline", "who it's by", "the picture"]
    assert (back.slug, back.artist_id, back.image_id, back.year) == (now, ana, image, None)
    assert await _filed(db, back) == video


async def test_a_piece_keeps_its_discipline_when_the_version_has_none(
    db: AsyncSession, later: Any
) -> None:
    """A version from while the piece had lost its discipline: a save needs one."""
    ana = await _editor(db)
    gone, kept = await new_discipline(db), await new_discipline(db)
    piece = await _new(db, ana, discipline=gone)
    await _drop_term(db, ana, gone)
    later(11)
    piece = await _save(db, piece, ana, title="Harbour, again")
    later(11)
    await _save(db, piece, ana, discipline=kept, title="Harbour, once more")
    # The second is the piece as it stood without one, before that save.
    back, left = await _bring_back(db, ana, piece.id, 3)
    assert (back.title, await _filed(db, back), left) == (
        "Harbour, again",
        kept,
        ["the discipline"],
    )


async def test_an_artist_brings_back_their_own_piece_but_never_who_its_by(
    db: AsyncSession, later: Any
) -> None:
    ana, petro, other = await _editor(db), await _artist(db), await _artist(db, "J Tone")
    piece = await _new(db, ana, artist_id=str(ana), about="Ana's words.")
    later(11)
    await _save(db, piece, ana, artist_id=str(petro), about="Petro's words.")
    version = await _version(db, piece.id, 1)
    back, left = await _bring_back(db, petro, piece.id, 1)
    assert (back.about, back.artist_id, left) == ("Ana's words.", petro, ["who it's by"])
    for ask in (
        revisions.shown(db, other, version),
        revisions.bring_back(db, other, version, version=back.version),
    ):
        with pytest.raises(Problem) as refused:
            await ask
        assert refused.value.status == 403


# --- the trash -------------------------------------------------------------------------------


async def test_a_deleted_piece_comes_back_as_it_was_a_draft(db: AsyncSession) -> None:
    ana, petro = await _editor(db), await _artist(db)
    piece = await _new(
        db,
        ana,
        artist_id=str(petro),
        year=2025,
        about="Oil on canvas.",
        video_url="https://youtu.be/dQw4w9WgXcQ",
    )
    await service.publish(db, piece.id, None, by=ana, manages=True, adds=True)
    await db.commit()
    was, discipline = await service.one(db, piece), await _filed(db, piece)
    image = piece.image_id
    trashed = await _delete(db, petro, piece.id)
    assert await service.live(db, was["slug"]) is None
    assert await _uses(db, piece.id) == [image], "the library keeps its picture meanwhile"

    back, left = await _restore(db, petro, trashed)
    assert left == []
    now = await service.one(db, back)
    moved = {"status", "version", "updated_at", "path"}
    assert {key: now[key] for key in now if key not in moved} == {
        key: was[key] for key in was if key not in moved
    }
    assert (now["status"], now["version"]) == ("draft", was["version"] + 1)
    assert await _filed(db, back) == discipline
    assert await _uses(db, back.id) == [image]


async def test_a_restored_piece_takes_the_next_address_and_goes_without_what_left(
    db: AsyncSession,
) -> None:
    ana, petro = await _editor(db), await _artist(db)
    term = await new_discipline(db)
    piece = await _new(db, ana, discipline=term, artist_id=str(petro))
    old = piece.slug
    trashed = await _delete(db, ana, piece.id)
    await _new(db, ana, slug=old)
    await _drop_term(db, ana, term)
    back, left = await _restore(db, ana, trashed)
    assert back.slug == f"{old}-2"
    assert left == [f"the address /art/piece/{old}", "the discipline"]
    assert (back.artist_id, await _filed(db, back)) == (petro, None)


async def test_a_piece_whose_picture_left_the_library_stays_in_the_trash(db: AsyncSession) -> None:
    ana = await _editor(db)
    piece = await _new(db, ana)
    trashed, image = await _delete(db, ana, piece.id), piece.image_id
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()
    with pytest.raises(Problem) as refused:
        await revisions.restore(db, ana, trashed)
    assert (refused.value.code, refused.value.status) == ("portfolio.image_not_found", 409)
    await db.rollback()
    assert await db.scalar(select(Trash.id).where(Trash.id == trashed)) == trashed


async def test_let_go_the_picture_is_free_and_others_are_told(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    ana = await _editor(db)
    piece = await _new(db, ana)
    trashed = await _delete(db, ana, piece.id)
    said.clear()
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await _uses(db, piece.id) == []
    assert [(name, payload.id) for name, payload in said] == [("portfolio.piece.deleted", piece.id)]


async def test_an_erased_artist_is_in_no_version_and_their_deleted_pieces_go(
    db: AsyncSession, later: Any
) -> None:
    ana, petro = await _editor(db), await _artist(db)
    kept = await _new(db, ana, artist_id=str(petro))
    gone = await _new(db, petro, manages=False)
    trashed = await _delete(db, petro, gone.id)
    await revisions.forget_person(db, petro)
    await db.commit()
    assert await db.scalar(select(Trash.id).where(Trash.id == trashed)) is None
    assert await _uses(db, gone.id) == []
    held = list(await db.scalars(select(Revision).where(Revision.thing_id == kept.id)))
    assert held == []
    assert (await service.get(db, kept.id)).title == "Harbour at dusk"
