"""community's public pages, readable by crawlers that run no JavaScript
(kernel.server_copy, SPEC.md section 9; `dev plans/contracts/community.md` §8, 8).

`/community` names every open channel anyone may read, with its topic, and the
newest announcement cards as links; `/community/<slug>` is one channel's
heading and topic, and its own newest cards. Members' messages are left out:
what people say there is theirs, not the site's to hand to a crawler. A channel
only some roles may read is a real 404, as it is on the page; one for members
or a plan's members shows its heading and topic alone.

Each page carries JSON-LD (SPEC 16's Public pages row): `/community` is a
`CollectionPage` whose parts are the channels anyone reads, and a channel's is
a `CollectionPage` that's part of it, with the page's own name and line.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from community import service
from community.models import Channel, Message
from community.things import things
from kernel import refs, server_copy

#: The most announcement cards a page names.
CARDS = 20
#: The page's line, the Community board's lead (VM Website's CM6).
DESCRIPTION = "Talk music, art and battles with the collective and other fans. Free to join."


def _title(heading: str, site: str) -> str:
    return f"{heading} · {site}" if site else heading


async def _open(db: AsyncSession) -> list[Channel]:
    return list(
        await db.scalars(
            select(Channel)
            .where(Channel.archived_at.is_(None))
            .order_by(Channel.position, Channel.created_at)
        )
    )


async def _cards(db: AsyncSession, channels: Sequence[Channel]) -> list[Any]:
    """The newest live cards of the channels, each thing once, as links."""
    if not channels:
        return []
    rows = list(
        await db.scalars(
            select(Message)
            .where(
                Message.channel_id.in_([each.id for each in channels]),
                Message.ref_type.is_not(None),
                Message.status == "shown",
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(CARDS * 3)
        )
    )
    wanted = [(row.ref_type, row.ref_id) for row in rows if row.ref_type and row.ref_id]
    found = await things(db, wanted)
    labels = await refs.types(db) if found else {}
    items: list[Any] = []
    for kind, ident in dict.fromkeys(wanted):
        ref = found.get((kind, ident))
        if ref is None or not ref.live or ref.path is None:
            continue
        items.append(
            server_copy.p(
                f"{service.heading(kind, labels.get(kind))}: ",
                server_copy.link(ref.title, ref.path),
            )
        )
        if len(items) == CARDS:
            break
    return items


def _context() -> dict[str, str]:
    return {"@context": "https://schema.org", "@type": "CollectionPage"}


def _channel_data(channel: Channel, line: str, url: str) -> dict[str, Any]:
    return {
        "@type": "CollectionPage",
        "name": f"#{channel.slug}",
        "description": line,
        "url": server_copy.absolute(f"/community/{channel.slug}", url),
    }


def _channel_item(channel: Channel) -> Any:
    words: list[Any] = [server_copy.link(f"#{channel.slug}", f"/community/{channel.slug}")]
    if channel.topic:
        words.append(f": {channel.topic}")
    return words


class CommunityPages(server_copy.Pages):
    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> server_copy.Page | server_copy.Moved | None:
        named = server_copy.named()
        site = named.name
        hub_url = server_copy.absolute("/community", named.url)
        channels = await _open(db)
        everyone = [each for each in channels if each.read == "everyone"]
        slug = params.get("slug")
        if slug is None:
            cards = await _cards(db, everyone)
            return server_copy.Page(
                _title("Community", site),
                DESCRIPTION,
                [
                    server_copy.h1("Community"),
                    server_copy.p(DESCRIPTION),
                    server_copy.section(
                        server_copy.h2("Channels"),
                        server_copy.ul(*[_channel_item(each) for each in everyone]),
                    ),
                    *([server_copy.section(server_copy.h2("What's new"), *cards)] if cards else []),
                ],
                data=(
                    {
                        **_context(),
                        "name": "Community",
                        "description": DESCRIPTION,
                        "url": hub_url,
                        "hasPart": [
                            _channel_data(
                                each, each.topic or f"The #{each.slug} channel.", named.url
                            )
                            for each in everyone
                        ],
                    },
                ),
            )
        channel = next((each for each in channels if each.slug == slug), None)
        if channel is None or channel.read == "roles":
            return None
        line = channel.topic or f"The #{channel.slug} channel."
        cards = await _cards(db, [channel]) if channel.read == "everyone" else []
        return server_copy.Page(
            _title(f"#{channel.slug}", site),
            line,
            [
                server_copy.h1(f"#{channel.slug}"),
                server_copy.p(line),
                *cards,
                server_copy.p(server_copy.link("All channels", "/community")),
            ],
            data=(
                {
                    "@context": "https://schema.org",
                    **_channel_data(channel, line, named.url),
                    "isPartOf": {"@type": "CollectionPage", "name": "Community", "url": hub_url},
                },
            ),
        )

    async def sitemap(self, db: AsyncSession) -> Iterable[server_copy.Entry]:
        channels = [each for each in await _open(db) if each.read == "everyone"]
        return [
            server_copy.Entry("/community", title="Community", description=DESCRIPTION),
            *[
                server_copy.Entry(
                    f"/community/{each.slug}",
                    title=f"#{each.slug}",
                    description=each.topic or None,
                )
                for each in channels
            ],
        ]


PAGES: server_copy.Pages | None = CommunityPages()
