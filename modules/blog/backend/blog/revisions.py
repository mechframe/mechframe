"""A post's versions, and the trash (kernel.revisions, hook 15, decision 0134;
`dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the words, the address, the cover, the
author, the category by its term's id (staff may rename it), the related posts
and the three switches. When a post went live isn't in it.

**Brought back,** what can't come leaves the post as it is now there, and is
named: a cover or a category deleted since, an address another post took, an
author who may not write any more, a related post that isn't live. Post it in
Community and Email it to subscribers went with the post when it first went
live, so a post that has been live keeps its own.

**Out of the trash,** a post is a draft with its id, the day it first went live
and whether it was announced: publishing it again tells nobody twice. The
addresses that led to it lead to it again, and the posts that listed it as
related list it again, where nobody has taken the place since.

**Let go,** its cover is free. A delete leaves it placed until then, so the
library keeps the picture while the post may come back.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any, ClassVar

from media import public as media
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from blog import service
from blog.models import MAX_RELATED, Post, Related, SlugMove
from kernel import clock, lifecycle, revisions, taxonomy
from kernel import people as kernel_people

#: What went out with the first publish, as the editor's own panel names it.
SENT = "the After publishing choices, which went out when it first went live"


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _ids(values: Iterable[str]) -> list[uuid.UUID]:
    return [uuid.UUID(each) for each in values]


def _gone(count: int) -> list[str]:
    """The words for `count` related posts that couldn't come."""
    if count == 0:
        return []
    return ["a related post" if count == 1 else f"{count} related posts"]


async def _category(db: AsyncSession, term_id: str | None) -> str | None:
    """The slug the category has now, or None: there's none, or it was deleted."""
    if term_id is None:
        return None
    ident = uuid.UUID(term_id)
    term = (await taxonomy.by_ids(db, [ident])).get(ident)
    return term.slug if term is not None and term.vocabulary == service.VOCABULARY else None


class Posts(revisions.Source):
    type = service.CONTENT_TYPE
    label = "Post"
    edit = "blog.post.write"
    delete = "blog.post.publish"
    link = "/admin/blog/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "title": "Title",
        "body": "Post",
        "category": "Category",
        "author_id": "Author",
        "slug": "Address",
        "summary": "Summary",
        "cover_id": "Cover image",
        "related": "Related posts",
        "search_title": "Search title",
        "search_description": "Search description",
        "allow_comments": "Allow comments",
        "post_to_community": "Post it in Community",
        "email_subscribers": "Email it to subscribers",
    }
    people = ("author_id",)

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        post = await db.get(Post, id)
        if post is None:
            return None
        terms = (await taxonomy.terms_for(db, service.CONTENT_TYPE, [id]))[id]
        category = next((each for each in terms if each.vocabulary == service.VOCABULARY), None)
        related = await db.scalars(
            select(Related.related_id).where(Related.post_id == id).order_by(Related.position)
        )
        listed_by = await db.execute(
            select(Related.post_id, Related.position).where(Related.related_id == id)
        )
        return revisions.Fields(
            title=post.title,
            live=post.status == lifecycle.PUBLISHED,
            values={
                "title": post.title,
                "slug": post.slug,
                "summary": post.summary,
                "body": post.body,
                "cover_id": str(post.cover_id) if post.cover_id else None,
                "author_id": str(post.author_id) if post.author_id else None,
                "category": str(category.id) if category else None,
                "related": [str(each) for each in related],
                "search_title": post.search_title,
                "search_description": post.search_description,
                "allow_comments": post.allow_comments,
                "post_to_community": post.post_to_community,
                "email_subscribers": post.email_subscribers,
            },
            aside={
                "version": post.version,
                "created_at": _when(post.created_at),
                "published_at": _when(post.published_at),
                "announced_at": _when(post.announced_at),
                "moves": await service.moves_of(db, id),
                "listed_by": [[str(row.post_id), row.position] for row in listed_by],
            },
            saved_at=post.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        found = {"slug": f"{service.PREFIX}{values['slug']}"} if values.get("slug") else {}
        if values.get("cover_id"):
            cover = uuid.UUID(values["cover_id"])
            found["cover_id"] = (await media.names(db, [cover])).get(cover, "A deleted picture")
        if values.get("category"):
            term_id = uuid.UUID(values["category"])
            term = (await taxonomy.by_ids(db, [term_id])).get(term_id)
            found["category"] = term.label if term else "A deleted category"
        related = _ids(values.get("related") or [])
        if related:
            titles = {
                row.id: row.title
                for row in await db.execute(select(Post.id, Post.title).where(Post.id.in_(related)))
            }
            found["related"] = "\n".join(titles.get(each, "A deleted post") for each in related)
        return found

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        post = await service.get(db, id, lock=True)
        kept, left = dict(values), []
        if kept["slug"] != post.slug and await service.taken_by(db, kept["slug"], id) is not None:
            left.append(f"the address {service.PREFIX}{kept.pop('slug')}")
        if kept["cover_id"] and await media.picture(db, uuid.UUID(kept["cover_id"])) is None:
            left.append("the cover image")
            del kept["cover_id"]
        term_id = kept.pop("category")
        category = await _category(db, term_id)
        if term_id is not None and category is None:
            left.append("the category")
        else:
            kept["category"] = category
        author = kept["author_id"]
        if (
            author
            and author != str(post.author_id)
            and not await kernel_people.holding(db, service.WRITE, [uuid.UUID(author)])
        ):
            left.append("the author")
            del kept["author_id"]
        related = _ids(kept["related"])
        live = set(
            await db.scalars(
                select(Post.id).where(Post.id.in_(related), lifecycle.visible(Post), Post.id != id)
            )
        )
        kept["related"] = [str(each) for each in related if each in live]
        left += _gone(len(related) - len(kept["related"]))
        if post.published_at is not None:
            if any(kept[name] != getattr(post, name) for name in service.ANNOUNCED):
                left.append(SENT)
            for name in service.ANNOUNCED:
                del kept[name]
        saved = await service.change(db, id, version, kept, by=by)
        return revisions.Restored(saved.version, left)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, left = fields.values, fields.aside, []
        slug = await service.unique_slug(db, values["slug"], moved=True)
        if slug != values["slug"]:
            left.append(f"the address {service.PREFIX}{values['slug']}")
        cover = uuid.UUID(values["cover_id"]) if values.get("cover_id") else None
        if cover is not None and await media.picture(db, cover) is None:
            left.append("the cover image")
            cover = None
        author = uuid.UUID(values["author_id"]) if values.get("author_id") else None
        if author is not None and not await kernel_people.by_ids(db, [author]):
            left.append("the author")
            author = None
        category = await _category(db, values.get("category"))
        if values.get("category") and category is None:
            left.append("the category")
        related = _ids(values.get("related") or [])
        there = set(await db.scalars(select(Post.id).where(Post.id.in_(related))))
        left += _gone(len(related) - len(there))
        post = Post(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            title=values["title"],
            slug=slug,
            summary=values.get("summary", ""),
            body=values.get("body", ""),
            cover_id=cover,
            author_id=author,
            search_title=values.get("search_title"),
            search_description=values.get("search_description"),
            allow_comments=values.get("allow_comments", True),
            post_to_community=values.get("post_to_community", False),
            email_subscribers=values.get("email_subscribers", False),
            published_at=_at(aside.get("published_at")),
            announced_at=_at(aside.get("announced_at")),
            created_at=_at(aside.get("created_at")) or clock.now(),
            updated_at=clock.now(),
        )
        db.add(post)
        await db.flush()
        if category is not None:
            await taxonomy.tag(db, service.CONTENT_TYPE, id, service.VOCABULARY, [category])
        await service.place_cover(db, post)
        await service.replace_related(db, id, [each for each in related if each in there])
        await _lead_here_again(db, id, aside.get("moves") or [])
        await _list_again(db, id, aside.get("listed_by") or [])
        return revisions.Restored(post.version, left)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        await media.release(db, owner=service.owner(id))


async def _lead_here_again(db: AsyncSession, post_id: uuid.UUID, moves: list[str]) -> None:
    """The addresses that led to the post, but those a post has or left since."""
    taken = set(await db.scalars(select(Post.slug).where(Post.slug.in_(moves))))
    for slug in moves:
        if slug not in taken:
            await db.execute(
                insert(SlugMove)
                .values(slug=slug, post_id=post_id, created_at=clock.now())
                .on_conflict_do_nothing()
            )


async def _list_again(db: AsyncSession, post_id: uuid.UUID, listed: list[list[Any]]) -> None:
    """The posts that listed it as related, but one gone since or whose place is taken."""
    places = {uuid.UUID(other): position for other, position in listed}
    there = await db.scalars(select(Post.id).where(Post.id.in_(places)))
    for other in list(there):
        if places[other] < MAX_RELATED:
            await db.execute(
                insert(Related)
                .values(post_id=other, related_id=post_id, position=places[other])
                .on_conflict_do_nothing()
            )


REVISIONS: tuple[revisions.Source, ...] = (Posts(),)
