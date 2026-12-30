"""A post's versions and the trash (`blog.revisions`, hook 15, decision 0134):
what a version keeps and how it reads, what a version brought back leaves out
and says so, and a deleted post back as it was, as a draft."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from blog import service
from blog.models import MAX_RELATED, Post, Related, SlugMove
from blog.revisions import SENT
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, clock, revisions, taxonomy
from kernel.models import Revision, Trash

from ..conftest import make_image, make_person, slug

pytestmark = pytest.mark.db

TYPE = "blog.post"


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


async def _new(db: AsyncSession, by: uuid.UUID, *, live: bool = False, **fields: Any) -> Post:
    post = await service.create(
        db, {"title": "Spring tour", "slug": slug(), "body": "Twelve nights.", **fields}, by=by
    )
    if live:
        await service.publish(db, post.id, None, by=by)
    await db.commit()
    return post


async def _save(db: AsyncSession, post: Post, by: uuid.UUID, **fields: Any) -> Post:
    saved = await service.change(db, post.id, post.version, fields, by=by)
    await db.commit()
    return saved


async def _category(db: AsyncSession, label: str = "News") -> str:
    found = taxonomy.vocabulary(service.VOCABULARY)
    assert found is not None
    term = f"c-{uuid.uuid4().hex[:10]}"
    await taxonomy.create(
        db, found, slug=term, label=label, parent_id=None, position=0, actor=await make_person(db)
    )
    await db.commit()
    return term


async def _term_id(db: AsyncSession, term: str) -> uuid.UUID:
    """The category's id: its slug is the test's own, so no other has it."""
    found = await db.scalar(text("SELECT id FROM kernel_term WHERE slug = :slug"), {"slug": term})
    assert isinstance(found, uuid.UUID)
    return found


async def _versions(db: AsyncSession, post_id: uuid.UUID) -> list[Revision]:
    return list(
        await db.scalars(
            select(Revision)
            .where(Revision.type == TYPE, Revision.thing_id == post_id)
            .order_by(Revision.number)
        )
    )


async def _bring_back(
    db: AsyncSession, by: uuid.UUID, post_id: uuid.UUID, number: int
) -> tuple[Post, list[str]]:
    row = next(each for each in await _versions(db, post_id) if each.number == number)
    now = await service.get(db, post_id)
    restored = await revisions.bring_back(db, by, row.id, version=now.version)
    await db.commit()
    post = await service.get(db, post_id)
    assert restored.version == post.version
    return post, list(restored.left_out)


async def _delete(db: AsyncSession, by: uuid.UUID, post_id: uuid.UUID) -> uuid.UUID:
    """Deletes the post, and gives its row in the trash."""
    await service.remove(db, post_id, by=by)
    await db.commit()
    found = await db.scalar(select(Trash.id).where(Trash.type == TYPE, Trash.thing_id == post_id))
    assert found is not None
    return found


async def _restore(db: AsyncSession, by: uuid.UUID, trash_id: uuid.UUID) -> tuple[Post, list[str]]:
    row, _, restored = await revisions.restore(db, by, trash_id)
    await db.commit()
    return await service.get(db, row.thing_id), list(restored.left_out)


async def _drop_image(db: AsyncSession, image: uuid.UUID) -> None:
    await db.execute(text("DELETE FROM media_use WHERE image_id = :id"), {"id": image})
    await db.execute(text("DELETE FROM media_image WHERE id = :id"), {"id": image})
    await db.commit()


async def _related(db: AsyncSession, post_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            select(Related.related_id).where(Related.post_id == post_id).order_by(Related.position)
        )
    )


# --- versions -------------------------------------------------------------------------------


async def test_a_version_shows_what_changed_in_words(db: AsyncSession, later: Any) -> None:
    ana, ben = await _editor(db), await _editor(db, "Ben Writer")
    first, second = await make_image(db, "The crowd"), await make_image(db, "")
    news, poems = await _category(db, "News"), await _category(db, "Poetry")
    other = await _new(db, ana, live=True, title="Autumn tour")
    post = await _new(
        db, ana, cover_id=str(first), category=news, author_id=str(ana), related=[str(other.id)]
    )
    later(11)
    await _save(
        db,
        post,
        ana,
        title="Summer tour",
        slug=(address := slug()),
        cover_id=str(second),
        category=poems,
        author_id=str(ben),
        related=[],
        allow_comments=False,
    )

    was, _ = await _versions(db, post.id)
    _, changes, live = await revisions.shown(db, ana, was.id)
    assert live is False
    assert [(each.label, each.then, each.now) for each in changes] == [
        ("Title", "Spring tour", "Summer tour"),
        ("Category", "News", "Poetry"),
        ("Author", "Ana Editor", "Ben Writer"),
        ("Address", f"/blog/{was.fields['slug']}", f"/blog/{address}"),
        ("Cover image", "The crowd (cover.png)", "cover.png"),
        ("Related posts", "Autumn tour", ""),
        ("Allow comments", "On", "Off"),
    ]


async def test_a_deleted_cover_category_and_post_are_named_as_deleted(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    image, news = await make_image(db), await _category(db)
    other = await _new(db, ana, live=True)
    post = await _new(db, ana, cover_id=str(image), category=news, related=[str(other.id)])
    later(11)
    await _save(db, post, ana, cover_id=None, category=None, related=[])
    await _drop_image(db, image)
    await taxonomy.remove(db, await _term_id(db, news), actor=ana)
    await _delete(db, ana, other.id)

    was = (await _versions(db, post.id))[0]
    _, changes, _ = await revisions.shown(db, ana, was.id)
    assert {each.label: each.then for each in changes} == {
        "Category": "A deleted category",
        "Cover image": "A deleted picture",
        "Related posts": "A deleted post",
    }


async def test_a_version_comes_back_whole_through_the_blogs_own_save(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    first, second = await make_image(db), await make_image(db)
    news, poems = await _category(db, "News"), await _category(db, "Poetry")
    other = await _new(db, ana, live=True)
    post = await _new(
        db, ana, live=True, cover_id=str(first), category=news, related=[str(other.id)]
    )
    old = post.slug
    later(11)
    await _save(
        db,
        post,
        ana,
        title="Summer tour",
        slug=(moved := slug()),
        cover_id=str(second),
        category=poems,
        related=[],
    )

    back, left = await _bring_back(db, ana, post.id, 1)
    assert left == []
    assert (back.title, back.slug, back.cover_id) == ("Spring tour", old, first)
    assert (await service.categories_of(db, [post.id]))[post.id] == {"slug": news, "label": "News"}
    assert await _related(db, post.id) == [other.id]
    assert await service.moves_of(db, post.id) == [moved]  # live, so the newer address leads here
    uses = await db.scalars(
        text("SELECT image_id FROM media_use WHERE owner = :owner"),
        {"owner": service.owner(post.id)},
    )
    assert list(uses) == [first]
    assert [each.number for each in await _versions(db, post.id)] == [1, 2, 3]


async def test_a_category_renamed_since_comes_back_by_its_new_name(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    news = await _category(db)
    post = await _new(db, ana, category=news)
    later(11)
    await _save(db, post, ana, category=None)
    renamed = f"c-{uuid.uuid4().hex[:10]}"
    await taxonomy.change(
        db, await _term_id(db, news), {"slug": renamed, "label": "Dispatches"}, actor=ana
    )
    await db.commit()

    _, left = await _bring_back(db, ana, post.id, 1)
    assert left == []
    assert (await service.categories_of(db, [post.id]))[post.id] == {
        "slug": renamed,
        "label": "Dispatches",
    }


async def test_what_cant_come_back_stays_as_it_is_now_and_is_named(
    db: AsyncSession, later: Any
) -> None:
    ana, gone = await _editor(db), await _editor(db, "Gone Writer")
    image, now_image, news, poems = (
        await make_image(db),
        await make_image(db),
        await _category(db, "News"),
        await _category(db, "Poetry"),
    )
    hidden, dropped, kept = [await _new(db, ana, live=True) for _ in range(3)]
    post = await _new(
        db,
        ana,
        cover_id=str(image),
        category=news,
        author_id=str(gone),
        related=[str(hidden.id), str(dropped.id), str(kept.id)],
    )
    old = post.slug
    later(11)
    post = await _save(
        db,
        post,
        ana,
        title="Summer tour",
        slug=(address := slug()),
        cover_id=str(now_image),
        category=poems,
        author_id=str(ana),
        related=[],
    )
    await _new(db, ana, slug=old)
    await _drop_image(db, image)
    await taxonomy.remove(db, await _term_id(db, news), actor=ana)
    await db.execute(text("DELETE FROM auth_user_role WHERE user_id = :id"), {"id": gone})
    await service.unpublish(db, hidden.id, by=ana)
    await service.remove(db, dropped.id, by=ana)
    await db.commit()

    back, left = await _bring_back(db, ana, post.id, 1)
    assert left == [
        f"the address /blog/{old}",
        "the cover image",
        "the category",
        "the author",
        "2 related posts",
    ]
    assert (back.title, back.slug, back.cover_id, back.author_id) == (
        "Spring tour",
        address,
        now_image,
        ana,
    )
    category = (await service.categories_of(db, [post.id]))[post.id]
    assert category is not None
    assert category["slug"] == poems
    assert await _related(db, post.id) == [kept.id]


async def test_what_went_out_with_the_first_publish_doesnt_come_back(
    db: AsyncSession, later: Any
) -> None:
    ana = await _editor(db)
    draft = await _new(db, ana, email_subscribers=False)
    later(11)
    await _save(db, draft, ana, email_subscribers=True)
    back, left = await _bring_back(db, ana, draft.id, 1)
    assert (back.email_subscribers, left) == (False, [])  # nothing has gone out yet

    post = await _new(db, ana, title="First", email_subscribers=False)
    later(11)
    await _save(db, post, ana, title="Second", email_subscribers=True)
    await service.publish(db, post.id, None, by=ana)
    await db.commit()
    back, left = await _bring_back(db, ana, post.id, 1)
    assert (back.title, back.email_subscribers) == ("First", True)
    assert left == [SENT]


async def test_an_author_who_left_the_team_stays_on_a_post_they_are_still_on(
    db: AsyncSession, later: Any
) -> None:
    ana, gone = await _editor(db), await _editor(db, "Gone Writer")
    post = await _new(db, ana, author_id=str(gone))
    later(11)
    await _save(db, post, ana, title="Summer tour")
    await db.execute(text("DELETE FROM auth_user_role WHERE user_id = :id"), {"id": gone})
    await db.commit()
    back, left = await _bring_back(db, ana, post.id, 1)
    assert (back.title, back.author_id, left) == ("Spring tour", gone, [])


async def test_a_post_saved_meanwhile_isnt_written_over(db: AsyncSession, later: Any) -> None:
    ana = await _editor(db)
    post = await _new(db, ana)
    later(11)
    await _save(db, post, ana, title="Theirs")
    row = (await _versions(db, post.id))[0]
    with pytest.raises(Problem) as refused:
        await revisions.bring_back(db, ana, row.id, version=1)
    await db.rollback()
    assert (refused.value.code, refused.value.status) == ("blog.changed", 409)


async def test_an_older_post_loses_nothing_to_its_first_save(db: AsyncSession) -> None:
    ana = await _editor(db)
    post = await _new(db, ana)
    await db.execute(delete(Revision).where(Revision.thing_id == post.id))  # before hook 15
    await db.commit()
    await _save(db, post, ana, title="Summer tour")
    assert [(each.fields["title"], each.by_id) for each in await _versions(db, post.id)] == [
        ("Spring tour", None),
        ("Summer tour", ana),
    ]


# --- the trash ------------------------------------------------------------------------------


async def test_a_deleted_post_comes_back_whole_as_a_draft(db: AsyncSession) -> None:
    ana = await _editor(db)
    image, news = await make_image(db), await _category(db)
    other, lists_it = await _new(db, ana, live=True), await _new(db, ana)
    post = await _new(
        db,
        ana,
        live=True,
        summary="Every date.",
        cover_id=str(image),
        category=news,
        author_id=str(ana),
        related=[str(other.id)],
        search_title="Tour dates",
        search_description="Where to see us.",
        allow_comments=False,
        email_subscribers=True,
    )
    old = post.slug
    post = await _save(db, post, ana, slug=slug())
    await _save(db, lists_it, ana, related=[str(other.id), str(post.id)])
    post = await service.get(db, post.id)
    post.announced_at = clock.now()
    await db.commit()
    was, before = await service.full(db, post), await service.get(db, post.id)
    dates = (before.created_at, before.published_at, before.announced_at)

    trashed = await _delete(db, ana, post.id)
    assert await service.live(db, was["slug"]) is None
    assert await service.live(db, old) is None
    assert await _related(db, lists_it.id) == [other.id]

    back, left = await _restore(db, ana, trashed)
    assert left == []
    now = await service.full(db, back)
    changed = {key for key in was if was[key] != now[key]}
    assert changed == {"status", "version", "updated_at"}
    assert (now["status"], back.version) == ("draft", was["version"] + 1)
    assert (back.created_at, back.published_at, back.announced_at) == dates
    assert await service.moves_of(db, post.id) == [old]
    assert await _related(db, lists_it.id) == [other.id, post.id]
    assert await db.get(Trash, trashed) is None


async def test_published_again_a_restored_post_is_announced_to_nobody(db: AsyncSession) -> None:
    """A post emailed when it first went live isn't emailed again: what decides
    is `announced_at`, which comes back with it (`service.announce`)."""
    ana = await _editor(db)
    post = await _new(db, ana, live=True, email_subscribers=True)
    first = (await service.get(db, post.id)).published_at
    trashed = await _delete(db, ana, post.id)
    back, _ = await _restore(db, ana, trashed)
    await service.publish(db, back.id, None, by=ana)
    await db.commit()
    assert (await service.get(db, post.id)).published_at == first


async def test_a_restored_post_takes_nobodys_place(db: AsyncSession) -> None:
    """Its address, the ones that led to it, and its place in a list, each
    another post's since."""
    ana = await _editor(db)
    post = await _new(db, ana, live=True)
    earlier = post.slug
    post = await _save(db, post, ana, slug=(left_open := slug()))
    post = await _save(db, post, ana, slug=(current := slug()))
    lists_it = await _new(db, ana, related=[str(post.id)])
    trashed = await _delete(db, ana, post.id)

    taker = await _new(db, ana, live=True, slug=current)
    moved_on = await _new(db, ana, live=True, slug=earlier)
    await _save(db, moved_on, ana, slug=slug())
    await _save(db, lists_it, ana, related=[str(taker.id)])

    back, left = await _restore(db, ana, trashed)
    assert left == [f"the address /blog/{current}"]
    assert back.slug == f"{current}-2"
    assert await service.moves_of(db, post.id) == [left_open]
    move = await db.scalar(select(SlugMove).where(SlugMove.slug == earlier))
    assert move is not None
    assert move.post_id == moved_on.id
    assert await _related(db, lists_it.id) == [taker.id]


async def test_a_restored_post_doesnt_take_an_address_that_leads_to_another(
    db: AsyncSession,
) -> None:
    ana = await _editor(db)
    post = await _new(db, ana, live=True)
    old = post.slug
    trashed = await _delete(db, ana, post.id)
    other = await _new(db, ana, live=True, slug=old)
    await _save(db, other, ana, slug=slug())

    back, left = await _restore(db, ana, trashed)
    assert (back.slug, left) == (f"{old}-2", [f"the address /blog/{old}"])
    found = await service.live(db, old)
    assert isinstance(found, SlugMove)
    assert found.post_id == other.id


async def test_a_restored_post_names_what_is_gone(db: AsyncSession) -> None:
    ana, gone = await _editor(db), await _editor(db, "Gone Writer")
    image, news = await make_image(db), await _category(db)
    others = [await _new(db, ana, live=True) for _ in range(MAX_RELATED)]
    lists_it = await _new(db, ana)
    post = await _new(
        db,
        ana,
        live=True,
        cover_id=str(image),
        category=news,
        author_id=str(gone),
        related=[str(each.id) for each in others],
    )
    await _save(db, lists_it, ana, related=[str(post.id)])
    trashed = await _delete(db, ana, post.id)
    await _drop_image(db, image)
    await taxonomy.remove(db, await _term_id(db, news), actor=ana)
    await db.execute(text("DELETE FROM auth_user WHERE id = :id"), {"id": gone})
    await service.remove(db, others[0].id, by=ana)
    await service.remove(db, lists_it.id, by=ana)
    await db.commit()

    back, left = await _restore(db, ana, trashed)
    assert left == ["the cover image", "the author", "the category", "a related post"]
    assert (back.cover_id, back.author_id) == (None, None)
    assert await _related(db, post.id) == [each.id for each in others[1:]]


async def test_an_older_releases_post_comes_back_without_the_fields_it_never_had(
    db: AsyncSession,
) -> None:
    ana = await _editor(db)
    post = await _new(db, ana)
    trashed = await _delete(db, ana, post.id)
    row = await db.get(Trash, trashed)
    assert row is not None
    row.fields = {key: row.fields[key] for key in ("title", "slug")}
    row.aside = {}
    await db.commit()
    back, left = await _restore(db, ana, trashed)
    assert (back.title, back.body, back.allow_comments, left) == ("Spring tour", "", True, [])


async def test_the_picture_is_free_once_the_post_is_gone_for_good(db: AsyncSession) -> None:
    ana = await _editor(db)
    image = await make_image(db)
    post = await _new(db, ana, cover_id=str(image))
    trashed = await _delete(db, ana, post.id)
    held = text("SELECT count(*) FROM media_use WHERE image_id = :id")
    assert await db.scalar(held, {"id": image}) == 1
    await revisions.delete_forever(db, ana, trashed)
    await db.commit()
    assert await db.scalar(held, {"id": image}) == 0
    assert await _versions(db, post.id) == []
