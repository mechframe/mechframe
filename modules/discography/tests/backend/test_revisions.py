"""A release's and a track's versions, and the trash (`discography.revisions`,
hook 15, decision 0134): what a version keeps and how it reads, what one brought
back leaves out and says so, a deleted release back with its tracks, files,
addresses and linked names, and a deleted track back where it was."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from audio_player import public as audio_player
from discography import service
from discography.models import MAX_TRACKS, Move, Person, Release, Track
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, lifecycle, revisions
from kernel.models import Revision, SearchDocument, Trash

from ..conftest import make_image, make_person, slug
from .conftest import Collective

pytestmark = pytest.mark.db

RELEASE, TRACK = service.CONTENT_TYPE, service.TRACK_TYPE
LINK = "https://soundcloud.com/petrodestroys/catalyst"
ALBUM = "https://petro.bandcamp.com/album/catalyst#bandcamp-album=123"
SPOTIFY = "https://open.spotify.com/album/1"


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


async def _new(db: AsyncSession, by: uuid.UUID, *titles: str, **fields: Any) -> Release:
    """A draft album with a linked track for each of `titles`."""
    release = await service.create_release(
        db, {"title": "Catalyst", "slug": slug(), "artist_line": "The band", **fields}, by=by
    )
    for title in titles:
        await service.create_track(db, release.id, title, LINK, by=by)
    await db.commit()
    return release


async def _save(db: AsyncSession, release: Release, by: uuid.UUID, **fields: Any) -> Release:
    now = await service.get_release(db, release.id)
    saved = await service.change_release(db, now.id, now.version, fields, by=by)
    await db.commit()
    return saved


async def _change(db: AsyncSession, track: Track, by: uuid.UUID, **fields: Any) -> Track:
    now = await service.get_track(db, track.id)
    saved = await service.change_track(db, now.id, now.version, fields, by=by)
    await db.commit()
    return saved


async def _publish(db: AsyncSession, release: Release, by: uuid.UUID) -> None:
    await service.publish(db, release.id, None, by=by)
    await db.commit()


async def _tracks(db: AsyncSession, release: Release) -> list[Track]:
    return (await service.tracks_of(db, [release.id]))[release.id]


async def _titles(db: AsyncSession, release: Release) -> list[str]:
    return [track.title for track in await _tracks(db, release)]


async def _role(db: AsyncSession, name: str) -> str:
    """The id of a role on the list, made if it isn't there."""
    listed = await service.every_role(db)
    if not any(each["name"] == name for each in listed):
        items = [{"id": each["id"], "name": each["name"]} for each in listed]
        await service.put_roles(db, [*items, {"name": name}], by=None)
        await db.commit()
    return next(str(each["id"]) for each in await service.every_role(db) if each["name"] == name)


async def _drop_role(db: AsyncSession, role_id: str) -> None:
    listed = await service.every_role(db)
    items = [{"id": each["id"], "name": each["name"]} for each in listed if each["id"] != role_id]
    await service.put_roles(db, items, by=None)
    await db.commit()


async def _versions(db: AsyncSession, kind: str, ident: uuid.UUID) -> list[Revision]:
    return list(
        await db.scalars(
            select(Revision)
            .where(Revision.type == kind, Revision.thing_id == ident)
            .order_by(Revision.number)
            .execution_options(populate_existing=True)
        )
    )


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, kind: str, ident: uuid.UUID, number: int
) -> list[str]:
    """Brings back a version of the release or track, and gives what it left out."""
    row = next(each for each in await _versions(db, kind, ident) if each.number == number)
    thing: Release | Track = (
        await service.get_release(db, ident)
        if kind == RELEASE
        else await service.get_track(db, ident)
    )
    restored = await revisions.bring_back(db, by, row.id, version=thing.version)
    await db.commit()
    await db.refresh(thing)
    assert restored.version == thing.version
    return list(restored.left_out)


async def _held(db: AsyncSession, ident: uuid.UUID) -> uuid.UUID:
    """The row in the trash that is this thing."""
    found = await db.scalar(select(Trash.id).where(Trash.thing_id == ident))
    assert found is not None
    return found


async def _delete(db: AsyncSession, by: uuid.UUID, thing: Release | Track) -> uuid.UUID:
    ident = thing.id
    remove = service.remove_release if isinstance(thing, Release) else service.remove_track
    await remove(db, ident, by=by)
    await db.commit()
    return await _held(db, ident)


async def _restore(
    db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID
) -> tuple[revisions.Restored, list[str]]:
    db.expunge_all()  # another request's session: a delete's own would hold its tracks yet
    _, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return restored, list(restored.left_out)


async def _drop_image(db: AsyncSession, image: uuid.UUID) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()


async def _queued(db: AsyncSession, name: str, key: str) -> int:
    """How many jobs called `name` name the file `key`."""
    found = await db.scalar(
        text("SELECT count(*) FROM kernel_job WHERE name = :name AND payload::text LIKE :key"),
        {"name": name, "key": f"%{key}%"},
    )
    return int(found or 0)


def _but(thing: dict[str, Any], *moving: str) -> dict[str, Any]:
    """What a page reads of the thing, without `moving` and its names' own ids: a
    name whose last credit went is written again under a new one."""
    kept = {key: value for key, value in thing.items() if key not in moving}
    credits = [{**each, "person_id": None} for each in thing["credits"]]
    return {**kept, "credits": credits}


def _name(stem: str = "petro") -> str:
    """A name no other test credits."""
    return f"{stem} {uuid.uuid4().hex[:8]}"


async def _uploaded(db: AsyncSession, track: Track, state: str = "ready") -> tuple[str, str]:
    """The track with a master and a stream file, as an upload and its job leave them."""
    master, stream = f"discography/masters/{uuid.uuid4()}.wav", f"discography/{uuid.uuid4()}.mp3"
    row = await service.get_track(db, track.id)
    row.master_key, row.master_name, row.master_bytes = master, "Night.wav", 5000
    row.audio_state = state
    if state == "ready":
        row.stream_key, row.duration_ms, row.peaks = stream, 185_000, [0, 128, 255]
    await db.commit()
    return master, stream


# --- a version of a release ------------------------------------------------------------------


async def test_a_release_comes_back_as_its_version_had_it_and_says_what_differs(
    db: AsyncSession, later: Any
) -> None:
    ana, ben = await _editor(db), await _editor(db, "Ben Editor")
    front, back = await make_image(db, "Front"), await make_image(db, "Back")
    produced, name = await _role(db, "Produced by"), _name()
    release = await _new(
        db,
        ana,
        "One",
        "Two",
        kind="ep",
        year=2024,
        credit_line="Produced by Petro.",
        summary="On CD.",
        cover_id=str(front),
        back_cover_id=str(back),
    )
    first = [str(track.id) for track in await _tracks(db, release)]
    await _save(
        db,
        release,
        ana,
        bandcamp_url=ALBUM,
        tracklist_to_come=True,
        credits=[{"role_id": produced, "name": name}],
        links=[SPOTIFY],
    )
    old = release.slug
    await _save(
        db,
        release,
        ben,
        title="Catalyst, again",
        slug=slug(),
        kind="album",
        year=None,
        artist_line="",
        credit_line="",
        summary="",
        cover_id=None,
        back_cover_id=None,
        bandcamp_url=None,
        tracklist_to_come=False,
        credits=[],
        links=[],
        track_ids=list(reversed(first)),
    )
    [was, now] = await _versions(db, RELEASE, release.id)
    assert (was.by_id, now.by_id) == (ana, ben), "one person's saves close together are one"

    _, changes, live = await revisions.shown(db, ana, was.id)
    assert live is False
    assert {each.key: (each.then, each.now) for each in changes} == {
        "cover_id": ("Front (cover.png)", ""),
        "back_cover_id": ("Back (cover.png)", ""),
        "title": ("Catalyst", "Catalyst, again"),
        "kind": ("EP", "Album"),
        "year": ("2024", ""),
        "artist_line": ("The band", ""),
        "credit_line": ("Produced by Petro.", ""),
        "summary": ("On CD.", ""),
        "bandcamp_url": (ALBUM, ""),
        "slug": (f"/music/{old}", f"/music/{release.slug}"),
        "tracklist_to_come": ("On", "Off"),
        "track_ids": ("One\nTwo", "Two\nOne"),
        "credits": (f"Produced by: {name}", ""),
        "links": (SPOTIFY, ""),
    }

    assert await _bring_back(db, ana, RELEASE, release.id, 1) == []
    [_, _, back_again] = await _versions(db, RELEASE, release.id)
    assert back_again.fields == was.fields
    assert await _titles(db, release) == ["One", "Two"]


async def test_what_cant_come_leaves_the_release_as_it_is_there_and_is_named(
    db: AsyncSession, later: Any
) -> None:
    by = await _editor(db)
    front, role = await make_image(db, "Front"), await _role(db, _name("Sung by"))
    release = await _new(db, by, "One", "Two", "Three", cover_id=str(front))
    await _save(db, release, by, credits=[{"role_id": role, "name": _name()}])
    old = release.slug
    later(11)
    await _save(db, release, by, title="Later", slug=slug(), cover_id=None, credits=[])
    now = release.slug
    # Since then: another release at its address, its cover and its role gone, two
    # tracks taken off and one put on.
    await _new(db, by, slug=old)
    await _drop_image(db, front)
    await _drop_role(db, role)
    one, two, _ = await _tracks(db, release)
    await service.remove_track(db, one.id, by=by)
    await service.remove_track(db, two.id, by=by)
    await service.create_track(db, release.id, "Four", LINK, by=by)
    await db.commit()

    [first, *_] = await _versions(db, RELEASE, release.id)
    _, changes, _ = await revisions.shown(db, by, first.id)
    read = {each.key: each.then for each in changes}
    assert read["cover_id"] == "A deleted picture"
    assert read["track_ids"] == "A deleted track\nA deleted track\nThree"
    assert read["credits"].startswith("A deleted role: ")

    left = await _bring_back(db, by, RELEASE, release.id, 1)
    assert left == [f"the address /music/{old}", "the front cover", "2 tracks", "a credit"]
    assert (release.title, release.slug, release.cover_id) == ("Catalyst", now, None)
    assert await _titles(db, release) == ["Three", "Four"], "one put on since stays, last"


async def test_a_track_put_on_or_taken_off_is_a_version_of_its_release(
    db: AsyncSession, later: Any
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    later(11)
    await service.create_track(db, release.id, "Two", LINK, by=by)
    await db.commit()
    later(11)
    [one, _] = await _tracks(db, release)
    await _delete(db, by, one)
    versions = await _versions(db, RELEASE, release.id)
    assert [len((each.fields or {})["track_ids"]) for each in versions] == [1, 2, 1]


async def test_a_release_from_before_versions_loses_nothing_to_its_first_save(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    await db.execute(delete(Revision).where(Revision.thing_id == release.id))
    await db.commit()
    await _save(db, release, by, title="Renamed")
    [was, now] = await _versions(db, RELEASE, release.id)
    assert (was.title, was.by_id) == ("Catalyst", None)
    assert (now.title, now.by_id) == ("Renamed", by)


# --- a release and the trash -----------------------------------------------------------------


async def test_a_deleted_release_comes_back_with_its_tracks_files_addresses_and_links(
    db: AsyncSession, collective: Collective, said: list[tuple[str, Any]]
) -> None:
    by, front, role = await _editor(db), await make_image(db, "Front"), await _role(db, "Artist")
    member, other = collective.members.add(), _name("J Tone")
    linked = _name()
    release = await _new(db, by, "One", "Two", cover_id=str(front), year=2024)
    one, two = await _tracks(db, release)
    await _save(db, release, by, credits=[{"role_id": role, "name": linked}], links=[SPOTIFY])
    await _change(
        db, two, by, lyrics="La la", credits=[{"role_id": role, "name": other}], explicit=True
    )
    person = await db.scalar(select(Person).where(Person.name == linked))
    outside = await db.scalar(select(Person).where(Person.name == other))
    assert person is not None
    assert outside is not None
    await service.change_person(db, person.id, 1, {"member_id": str(member)}, by=by)
    await service.change_person(db, outside.id, 1, {"profile": "not_member"}, by=by)
    master, stream = await _uploaded(db, one)
    await _publish(db, release, by)
    old, moved = release.slug, slug()
    await _save(db, release, by, slug=moved)
    row = await service.get_release(db, release.id)
    row.announced_at = clock.now()
    day = date(2700, 1, 1) + timedelta(days=uuid.uuid4().int % 300_000)
    await audio_player.add_daily(db, service.PLAYS, one.id, day, 4)
    await db.commit()
    was = await service.full_release(db, row)
    tracks = [await service.full_track(db, each) for each in await _tracks(db, release)]
    announced = row.announced_at
    said.clear()

    held = await _delete(db, by, release)
    assert await db.scalar(select(Release.id).where(Release.id == release.id)) is None
    assert await db.scalar(select(Person.id).where(Person.name.in_([linked, other]))) is None
    assert (
        await db.scalar(select(SearchDocument).where(SearchDocument.content_id == release.id))
        is None
    )
    assert await revisions.trashed(db, TRACK, [one.id, two.id]) == {one.id, two.id}
    assert said == [], "nobody's told it's gone while it may come back"
    assert await _queued(db, service.DELETE_FILES, master) == 0

    restored, left = await _restore(db, by, held)
    assert (left, restored.live) == ([], False)
    back = await service.get_release(db, release.id)
    now = await service.full_release(db, back)
    moving = ("version", "updated_at", "status")
    assert _but(now, *moving) == _but(was, *moving)
    assert (now["status"], now["version"]) == (lifecycle.DRAFT, was["version"] + 1)
    assert back.announced_at == announced, "publishing it again tells nobody twice"
    again = [await service.full_track(db, each) for each in await _tracks(db, release)]
    assert [_but(each, "release_status") for each in again] == [
        _but(each, "release_status") for each in tracks
    ]
    kept = await service.get_track(db, one.id)
    assert (kept.master_key, kept.stream_key, kept.peaks) == (master, stream, [0, 128, 255])
    assert (await audio_player.plays(db, service.PLAYS, since=day, until=day)) == {one.id: 4}
    assert now["moves"] == [f"/music/{old}"]
    tracks_moved = await db.scalars(select(Move.track_id).where(Move.old_path == f"{old}/one"))
    assert list(tracks_moved) == [one.id]
    people = {each.name: each for each in await db.scalars(select(Person))}
    assert (people[linked].profile, people[linked].roster_profile_id) == ("member", member)
    assert people[other].profile == "not_member"


async def test_a_restored_release_leaves_out_what_is_gone_and_whats_been_decided_since(
    db: AsyncSession, collective: Collective
) -> None:
    by, front, back = await _editor(db), await make_image(db, "Front"), await make_image(db, "Back")
    gone_role, role = await _role(db, _name("Sung by")), await _role(db, "Artist")
    gone_member, kept_member = collective.members.add(), collective.members.add("J Tone")
    lost, decided = _name("Lost"), _name("Decided")
    release = await _new(db, by, "One", cover_id=str(front), back_cover_id=str(back))
    await _save(
        db,
        release,
        by,
        credits=[
            {"role_id": role, "name": lost},
            {"role_id": role, "name": decided},
            {"role_id": gone_role, "name": lost},
        ],
    )
    for name, member in ((lost, gone_member), (decided, kept_member)):
        person = await db.scalar(select(Person).where(Person.name == name))
        assert person is not None
        await service.change_person(db, person.id, 1, {"member_id": str(member)}, by=by)
    await _publish(db, release, by)
    first, second = release.slug, slug()
    await _save(db, release, by, slug=second)
    held = await _delete(db, by, release)

    collective.members.drop(gone_member)
    await _drop_image(db, back)
    await _drop_role(db, gone_role)
    # Another release takes the address it had, and one credits a name staff leave unlinked.
    await _new(db, by, slug=second)
    elsewhere = await _new(db, by, slug=first)
    await _save(db, elsewhere, by, credits=[{"role_id": role, "name": decided}])

    _, left = await _restore(db, by, held)
    assert left == [f"the address /music/{second}", "the back cover", "a credit"]
    back_now = await service.get_release(db, release.id)
    assert back_now.slug == f"{second}-2"
    assert (back_now.cover_id, back_now.back_cover_id) == (front, None)
    assert await db.scalar(select(Move.release_id).where(Move.old_path == first)) is None
    people = await db.scalars(select(Person).where(Person.name.in_([lost, decided])))
    profiles = {each.name: each.profile for each in people}
    assert profiles == {lost: "unlinked", decided: "unlinked"}


async def test_an_address_that_leads_to_another_release_now_stays_that_releases(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    first, second = release.slug, slug()
    held = await _delete(db, by, release)
    other = await _new(db, by, "One", slug=first)
    await _publish(db, other, by)
    await _save(db, other, by, slug=second)

    _, left = await _restore(db, by, held)
    assert left == [f"the address /music/{first}"]
    assert (await service.get_release(db, release.id)).slug == f"{first}-2"
    assert await db.scalar(select(Move.release_id).where(Move.old_path == first)) == other.id


async def test_a_release_gone_for_good_takes_its_files_covers_and_tracks_versions(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    by, front = await _editor(db), await make_image(db, "Front")
    release = await _new(db, by, "One", "Two", cover_id=str(front))
    one, two = await _tracks(db, release)
    master, stream = await _uploaded(db, one)
    held = await _delete(db, by, release)
    used = text("SELECT count(*) FROM media_use WHERE image_id = :id")
    assert await db.scalar(used, {"id": front}) == 1, "its cover waits with it"

    await revisions.delete_forever(db, by, held)
    await db.commit()
    assert await db.scalar(used, {"id": front}) == 0
    assert await _queued(db, service.DELETE_FILES, master) == 1
    assert await _queued(db, service.DELETE_FILES, stream) == 1
    for kind, ident in ((RELEASE, release.id), (TRACK, one.id), (TRACK, two.id)):
        assert await _versions(db, kind, ident) == []
    [(name, payload)] = [each for each in said if each[0].endswith(".deleted")]
    assert name == "discography.release.deleted"
    assert (payload.release_id, payload.track_ids) == (release.id, [one.id, two.id])


# --- a version of a track --------------------------------------------------------------------


async def test_a_track_comes_back_as_its_version_had_it_and_says_what_differs(
    db: AsyncSession, later: Any
) -> None:
    by, role, name = await _editor(db), await _role(db, "Artist"), _name()
    release = await _new(db, by, "One", "Two")
    [one, _] = await _tracks(db, release)
    await _change(
        db,
        one,
        by,
        explicit=True,
        lyrics="La la\nLa",
        duration_ms=185_000,
        credits=[{"role_id": role, "name": name}],
    )
    later(11)
    await _change(
        db,
        one,
        by,
        title="Uno",
        slug="uno",
        explicit=False,
        lyrics=None,
        soundcloud_url=None,
        duration_ms=None,
        credits=[],
    )
    [was, _] = await _versions(db, TRACK, one.id)
    _, changes, _ = await revisions.shown(db, by, was.id)
    assert {each.key: (each.then, each.now) for each in changes} == {
        "title": ("One", "Uno"),
        "slug": ("one", "uno"),
        "explicit": ("On", "Off"),
        "soundcloud_url": (LINK, ""),
        "duration_ms": ("3:05", ""),
        "lyrics": ("La la\nLa", ""),
        "credits": (f"Artist: {name}", ""),
    }
    assert await _bring_back(db, by, TRACK, one.id, 1) == []
    assert (await _versions(db, TRACK, one.id))[-1].fields == was.fields

    # Its address taken by another of the release's since, it stays where it is.
    later(11)
    await _change(db, one, by, slug="uno")
    await service.create_track(db, release.id, "One", LINK, by=by)
    await db.commit()
    left = await _bring_back(db, by, TRACK, one.id, 1)
    assert left == [f"the address /music/{release.slug}/one"]
    assert one.slug == "uno"


async def test_an_uploads_length_is_its_files_and_no_versions(db: AsyncSession, later: Any) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    [one] = await _tracks(db, release)
    await _change(db, one, by, duration_ms=60_000)
    later(11)
    _, stream = await _uploaded(db, one)
    await _change(db, one, by, title="Uno")
    [was, now] = await _versions(db, TRACK, one.id)
    assert "duration_ms" in (was.fields or {})
    assert "duration_ms" not in (now.fields or {})
    await _bring_back(db, by, TRACK, one.id, 1)
    assert (one.title, one.stream_key, one.duration_ms) == ("One", stream, 185_000)


async def test_the_title_in_a_files_tags_is_a_version_nobody_saved(db: AsyncSession) -> None:
    by = await _editor(db)
    release = await _new(db, by, "take one")
    [track] = await _tracks(db, release)
    track.file_named = {"title": "take one", "slug": "take-one"}
    await service.title_from_tags(db, release, track, "Gather Around")
    await db.commit()
    [was, now] = await _versions(db, TRACK, track.id)
    assert (was.title, was.by_id) == ("take one", by)
    assert (now.title, now.by_id) == ("Gather Around", None)


async def test_what_visitors_read_of_a_track_stays_once_its_release_comes_down(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    [one] = await _tracks(db, release)
    await _publish(db, release, by)
    await _change(db, one, by, lyrics="As it was sung")
    await service.unpublish(db, release.id, by=by)
    await db.commit()
    await _change(db, one, by, lyrics="")
    lyrics = [(each.fields or {})["lyrics"] for each in await _versions(db, TRACK, one.id)]
    assert lyrics[-2:] == ["As it was sung", None]


async def test_what_visitors_read_of_a_track_stays_once_its_release_was_deleted(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    [one] = await _tracks(db, release)
    await _change(db, one, by, lyrics="As it was sung")
    await _publish(db, release, by)
    held = await _delete(db, by, release)
    await _restore(db, by, held)
    await _change(db, await service.get_track(db, one.id), by, lyrics="")
    lyrics = [(each.fields or {})["lyrics"] for each in await _versions(db, TRACK, one.id)]
    assert lyrics[-2:] == ["As it was sung", None]


# --- a track and the trash -------------------------------------------------------------------


async def test_a_deleted_track_goes_back_where_it_was_and_shows_at_once(
    db: AsyncSession, collective: Collective, said: list[tuple[str, Any]], later: Any
) -> None:
    by, role, name = await _editor(db), await _role(db, "Artist"), _name()
    member = collective.members.add()
    release = await _new(db, by, "One", "Two", "Three")
    _, two, _ = await _tracks(db, release)
    await _change(db, two, by, lyrics="La la", credits=[{"role_id": role, "name": name}])
    person = await db.scalar(select(Person).where(Person.name == name))
    assert person is not None
    await service.change_person(db, person.id, 1, {"member_id": str(member)}, by=by)
    master, _ = await _uploaded(db, two)
    await _publish(db, release, by)
    await _change(db, two, by, slug="deux")
    was = await service.full_track(db, two)
    later(11)
    held = await _delete(db, by, two)
    assert await _titles(db, release) == ["One", "Three"]
    assert not [each for each in said if each[0].endswith(".deleted")]
    assert await _queued(db, service.DELETE_FILES, master) == 0
    found = select(SearchDocument).where(SearchDocument.content_id == release.id)

    restored, left = await _restore(db, by, held)
    assert (left, restored.live) == ([], True), "a track has no draft of its own"
    assert await _titles(db, release) == ["One", "Two", "Three"]
    back = await service.get_track(db, two.id)
    now = await service.full_track(db, back)
    assert _but(now, "version") == _but(was, "version")
    assert now["version"] == was["version"] + 1
    moves = await db.scalars(select(Move.old_path).where(Move.track_id == two.id))
    assert list(moves) == [f"{release.slug}/two"]
    again = await db.scalar(select(Person).where(Person.name == name))
    assert again is not None
    assert again.roster_profile_id == member
    document = await db.scalar(found)
    assert document is not None
    assert "La la" in document.body
    counts = [len((v.fields or {})["track_ids"]) for v in await _versions(db, RELEASE, release.id)]
    assert counts[-3:] == [3, 2, 3], "its release's history has it off, then on again"


async def test_a_restored_track_takes_the_next_address_and_the_last_place(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One", "Two", "Three")
    one, two, three = await _tracks(db, release)
    held = await _delete(db, by, three)
    await _delete(db, by, one)
    await service.create_track(db, release.id, "Three", LINK, by=by)
    await service.remove_track(db, two.id, by=by)
    await db.commit()
    restored, left = await _restore(db, by, held)
    assert left == [f"the address /music/{release.slug}/three"]
    assert restored.live is False, "its release is a draft"
    assert [(t.slug, t.position) for t in await _tracks(db, release)] == [
        ("three", 0),
        ("three-2", 1),
    ]


async def test_an_address_that_leads_to_another_track_now_stays_that_tracks(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    [one] = await _tracks(db, release)
    await _publish(db, release, by)
    held = await _delete(db, by, one)
    other = await service.create_track(db, release.id, "One", LINK, by=by)
    await db.commit()
    await _change(db, other, by, slug="uno")
    old = f"{release.slug}/one"

    _, left = await _restore(db, by, held)
    assert left == [f"the address /music/{old}"]
    assert (await service.get_track(db, one.id)).slug == "one-2"
    assert await db.scalar(select(Move.track_id).where(Move.old_path == old)) == other.id


async def test_a_track_waits_for_the_release_it_was_on(db: AsyncSession) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One", "Two")
    [one, _] = await _tracks(db, release)
    track_held = await _delete(db, by, one)
    release_held = await _delete(db, by, release)

    async def refused() -> Problem:
        with pytest.raises(Problem) as found:
            await revisions.restore(db, by, track_held)
        await db.rollback()
        return found.value

    waits = await refused()
    assert (waits.code, waits.status) == ("discography.release_trashed", 409)
    assert waits.detail == "It was on Catalyst, which is in the trash too. Restore that first."

    await _restore(db, by, release_held)
    _, left = await _restore(db, by, track_held)
    assert left == []
    assert await _titles(db, release) == ["One", "Two"]

    track_held = await _delete(db, by, await service.get_track(db, one.id))
    release_held = await _delete(db, by, await service.get_release(db, release.id))
    await revisions.delete_forever(db, by, release_held)
    await db.commit()
    gone = await refused()
    assert (gone.code, gone.status) == ("discography.release_gone", 409)


async def test_a_full_release_takes_no_track_back(db: AsyncSession) -> None:
    by = await _editor(db)
    release = await _new(db, by, *(f"T{n}" for n in range(3)))
    [one, *_] = await _tracks(db, release)
    held = await _delete(db, by, one)
    now = clock.now()
    db.add_all(
        Track(
            id=uuid.uuid4(),
            version=1,
            release_id=release.id,
            position=position,
            title="Filler",
            slug=f"filler-{position}",
            created_at=now,
            updated_at=now,
        )
        for position in range(2, MAX_TRACKS)
    )
    await db.commit()
    with pytest.raises(Problem) as refused:
        await revisions.restore(db, by, held)
    await db.rollback()
    assert refused.value.code == "discography.too_many_tracks"


async def test_a_stream_file_still_being_made_is_made_once_its_track_is_back(
    db: AsyncSession,
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One", "Two")
    one, two = await _tracks(db, release)
    first, _ = await _uploaded(db, one, "processing")
    second, _ = await _uploaded(db, two, "processing")
    await _restore(db, by, await _delete(db, by, one))
    assert await _queued(db, service.PROCESS, first) == 1
    await _restore(db, by, await _delete(db, by, await service.get_release(db, release.id)))
    assert await _queued(db, service.PROCESS, first) == 2
    assert await _queued(db, service.PROCESS, second) == 1


async def test_a_track_gone_for_good_takes_its_files_and_is_said(
    db: AsyncSession, said: list[tuple[str, Any]]
) -> None:
    by = await _editor(db)
    release = await _new(db, by, "One")
    [one] = await _tracks(db, release)
    master, stream = await _uploaded(db, one)
    await revisions.delete_forever(db, by, await _delete(db, by, one))
    await db.commit()
    assert await _queued(db, service.DELETE_FILES, master) == 1
    assert await _queued(db, service.DELETE_FILES, stream) == 1
    [(name, payload)] = [each for each in said if each[0].endswith(".deleted")]
    assert name == "discography.track.deleted"
    assert (payload.track_id, payload.release_id) == (one.id, release.id)
