"""What's in each feed, and staff's choices of it (`dev plans/contracts/feeds.md`).

A feed is read afresh each time it's asked for, but for what each thing says, which
is its page's to answer: that is made at most once a minute for the same things, so a
reader asking every second costs a few small reads. What goes live or is taken down
shows at once; a word changed in a post, within the minute.
"""

from __future__ import annotations

import html
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from feeds.rss import MEDIA_TYPE, Channel, Item, rss
from feeds.schemas import FeedsSave, Settings
from kernel import clock, lifecycle, refs, search, server_copy
from kernel import settings as kernel_settings

log = logging.getLogger(__name__)

MODULE = "feeds"
MANAGE = "feeds.feed.manage"
#: Where WordPress keeps its own, so its readers find this one.
PATH = "/feed"
#: How long what each thing says is kept.
_KEPT = timedelta(seconds=60)


@dataclass(frozen=True)
class _Kind:
    type: str
    name: str
    module: str
    module_name: str

    @property
    def path(self) -> str:
        return f"{PATH}/{self.module}"


@dataclass(frozen=True)
class _Made:
    #: Everything it was made from but the words of each thing.
    of: tuple[Any, ...]
    at: datetime
    file: server_copy.File


#: The last one made for each address, in this process: as many as there are modules.
_made: dict[str, _Made] = {}


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await kernel_settings.for_module(db, MODULE))


async def _kinds(db: AsyncSession) -> list[_Kind]:
    """What the modules on publish and has a page of its own, which its search source
    knows, by name."""
    searched, called = set(search.searched()), await refs.types(db)
    found = [
        # Its own word for many ("Albums"), or its module's name ("Shop").
        _Kind(kind.type, called.get(kind.type, kind.module_name), kind.module, kind.module_name)
        for kind in await lifecycle.kinds(db)
        if kind.type in searched
    ]
    return sorted(found, key=lambda kind: (kind.name.casefold(), kind.type))


async def _in(db: AsyncSession, chosen: Settings) -> list[_Kind]:
    return [kind for kind in await _kinds(db) if kind.type not in chosen.left_out]


def _named(kinds: list[_Kind]) -> str:
    """What one module's feed is called: its only kind's name, or the module's."""
    return kinds[0].name if len(kinds) == 1 else kinds[0].module_name


def _titled(name: str, site: server_copy.Identity) -> str:
    return " · ".join(each for each in (name, site.name) if each) or "What's new"


def _words(preview: server_copy.Preview, *, whole: bool) -> str:
    """What an item says in full: its picture first, since few readers draw one that
    isn't among the words, then its page's own words, or its description."""
    if not whole:
        return ""
    picture = (
        server_copy.cleaned(f'<p><img src="{html.escape(preview.image)}" alt=""></p>')
        if preview.image and preview.image_from == "page"
        else ""
    )
    if preview.text is None:
        said = server_copy.p(preview.description) if picture and preview.description else ""
        return picture + said
    return picture + preview.text


async def _preview(db: AsyncSession, live: lifecycle.Live) -> server_copy.Preview | None:
    """What a thing says of itself, or None when its page isn't there, as a beat's may
    not be before its store opens, or can't be made: one broken page doesn't take
    everything else out of the feed. A database that's down does."""
    try:
        async with db.begin_nested():
            return await server_copy.preview(db, live.type, live.id)
    except OperationalError:
        raise
    except Exception as error:
        log.warning("%s %s couldn't be read (%s).", live.type, live.id, type(error).__name__)
        return None


async def _items(
    db: AsyncSession, live: list[lifecycle.Live], names: dict[str, str], chosen: Settings
) -> list[Item]:
    items: list[Item] = []
    for each in live:
        if len(items) == chosen.most:
            break
        preview = await _preview(db, each)
        if preview is None:
            continue
        items.append(
            Item(
                id=f"{each.type}:{each.id}",
                title=preview.title,
                url=preview.url,
                at=each.published_at,
                description=preview.description,
                text=_words(preview, whole=chosen.whole),
                picture=preview.image if preview.image_from == "page" else None,
                category=names[each.type],
            )
        )
    return items


async def feed(db: AsyncSession, module: str | None = None) -> server_copy.File | None:
    """The site's feed, or one module's. None for a module that isn't on, has nothing
    that goes live, or is left out."""
    chosen = await settings(db)
    kinds = [kind for kind in await _in(db, chosen) if module in (None, kind.module)]
    if module is not None and not kinds:
        return None
    # More than it holds, for the ones whose page turns out not to be there, and of each
    # kind, so a store that isn't open yet doesn't keep the rest out. Never all there is:
    # it's read while somebody waits.
    live = await lifecycle.newest(db, [kind.type for kind in kinds], each=chosen.most * 3)
    site = await server_copy.identity(db)
    path = PATH if module is None else kinds[0].path
    of = (site, tuple(kinds), tuple(live), chosen.whole, chosen.most)
    held, now = _made.get(path), clock.now()
    if held is not None and held.of == of and held.at <= now < held.at + _KEPT:
        return held.file
    title = _titled("" if module is None else _named(kinds), site)
    items = await _items(db, live, {kind.type: kind.name for kind in kinds}, chosen)
    file = server_copy.File(
        rss(
            Channel(
                title,
                f"{site.url}/",
                server_copy.absolute(path, site.url),
                site.description if module is None else "",
                server_copy.absolute(site.logo, site.url) if site.logo else None,
            ),
            items,
        ),
        MEDIA_TYPE,
    )
    _made[path] = _Made(of, now, file)
    return file


async def alternates(db: AsyncSession) -> list[server_copy.Alternate]:
    """The feeds each public page's head names: the one of everything, then each
    module's when there's more than one."""
    kinds = await _in(db, await settings(db))
    if not kinds:
        return []
    site = await server_copy.identity(db)
    by_path: dict[str, list[_Kind]] = {}
    for kind in kinds:
        by_path.setdefault(kind.path, []).append(kind)
    found = [server_copy.Alternate(_titled("", site), PATH, MEDIA_TYPE)]
    if len(by_path) > 1:
        found += [
            server_copy.Alternate(_titled(_named(held), site), path, MEDIA_TYPE)
            for path, held in by_path.items()
        ]
    return found


# --- staff's page -------------------------------------------------------------------------


async def _newest(db: AsyncSession, kind: _Kind) -> dict[str, Any] | None:
    for each in await lifecycle.newest(db, [kind.type], each=3):
        preview = await _preview(db, each)
        if preview is not None:
            return {"title": preview.title, "url": preview.url, "at": each.published_at.isoformat()}
    return None


async def view(db: AsyncSession) -> dict[str, Any]:
    form = await kernel_settings.form(db, MODULE)
    chosen, site = await settings(db), await server_copy.identity(db)
    return {
        "version": form["version"],
        "url": server_copy.absolute(PATH, site.url),
        "kinds": [
            {
                "type": kind.type,
                "name": kind.name,
                "module": kind.module_name,
                "on": kind.type not in chosen.left_out,
                "url": server_copy.absolute(kind.path, site.url),
                "newest": await _newest(db, kind),
            }
            for kind in await _kinds(db)
        ],
        "whole": chosen.whole,
        "most": chosen.most,
    }


async def save(db: AsyncSession, body: FeedsSave, *, by: uuid.UUID | None) -> None:
    """Saves the choices in the caller's transaction. A kind whose module is off, which
    the page doesn't show, stays as it was."""
    shown = {kind.type for kind in await _kinds(db)}
    before = (await settings(db)).left_out
    left_out = sorted({*(shown - set(body.kinds)), *(set(before) - shown)})
    await kernel_settings.save(
        db,
        MODULE,
        {"left_out": left_out, "whole": body.whole, "most": body.most},
        version=body.version,
        by=by,
        via="feeds",
        commit=False,
    )
