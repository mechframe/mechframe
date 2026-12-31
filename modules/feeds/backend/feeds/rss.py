"""RSS 2.0, written out: a channel and its items, every value escaped, what XML can't
hold left out, and the addresses in an item's words made whole, since a reader shows
them away from the site."""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import format_datetime
from urllib.parse import urljoin

MEDIA_TYPE = "application/rss+xml"

#: XML 1.0 has no way to write these, escaped or not: one would break the whole feed.
_NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
#: A tag in cleaned HTML, its quoted values read whole: a "<" in the words is `&lt;`.
_TAG = re.compile(r"""<[a-zA-Z](?:"[^"]*"|[^">])*>""")
_ADDRESS = re.compile(r"""(\s(?:href|src)=")([^"]*)(")""")


@dataclass(frozen=True)
class Enclosure:
    """A file that comes with an item, such as an episode's audio."""

    url: str
    #: In bytes, which RSS asks for.
    length: int
    media_type: str


@dataclass(frozen=True)
class Item:
    """One thing in a feed. Every address is whole. `id` never changes and is never
    used again: a reader tells by it alone what it has shown."""

    id: str
    title: str
    url: str
    at: datetime
    description: str = ""
    #: The words whole, as cleaned HTML.
    text: str = ""
    picture: str | None = None
    #: What sort of thing it is: "Posts".
    category: str = ""
    enclosure: Enclosure | None = None


@dataclass(frozen=True)
class Channel:
    title: str
    #: The page it's about.
    url: str
    #: Its own address.
    feed_url: str
    description: str = ""
    picture: str | None = None
    #: Another program's name for itself; some validators ask for one.
    generator: str = field(default="MechFrame", kw_only=True)


def _text(value: str) -> str:
    return html.escape(_NOT_XML.sub("", value), quote=False)


def _attr(value: str) -> str:
    return html.escape(_NOT_XML.sub("", value), quote=True)


def _tag(name: str, value: str) -> str:
    return f"<{name}>{_text(value)}</{name}>"


def _when(at: datetime) -> str:
    return format_datetime(at.astimezone(UTC), usegmt=True)


def whole(markup: str, url: str) -> str:
    """Cleaned HTML with each link and picture's address made whole from the page
    it's on, `url`: a `/path`, a `#place` and a `page-beside`. What reads like an
    address in the words themselves, in a code sample say, is left."""

    def address(found: re.Match[str]) -> str:
        opens, value, closes = found.groups()
        try:
            joined = urljoin(url, html.unescape(value))
        except ValueError:  # one no browser could follow either
            return found.group(0)
        return f"{opens}{html.escape(joined, quote=True)}{closes}"

    return _TAG.sub(lambda tag: _ADDRESS.sub(address, tag.group(0)), markup)


def _item(item: Item) -> list[str]:
    lines = [
        "<item>",
        _tag("title", item.title),
        _tag("link", item.url),
        f'<guid isPermaLink="false">{_text(item.id)}</guid>',
        _tag("pubDate", _when(item.at)),
    ]
    if item.category:
        lines.append(_tag("category", item.category))
    if item.description:
        lines.append(_tag("description", item.description))
    if item.text:
        lines.append(_tag("content:encoded", whole(item.text, item.url)))
    if item.picture:
        lines.append(f'<media:content url="{_attr(item.picture)}" medium="image" />')
    if item.enclosure is not None:
        lines.append(
            f'<enclosure url="{_attr(item.enclosure.url)}" length="{item.enclosure.length}" '
            f'type="{_attr(item.enclosure.media_type)}" />'
        )
    return [*lines, "</item>"]


def rss(channel: Channel, items: Iterable[Item]) -> str:
    """The feed, its items in the order given. Its own date is its newest item's, so a
    feed with nothing new is the same, letter for letter."""
    held = list(items)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:media="http://search.yahoo.com/mrss/">',
        "<channel>",
        _tag("title", channel.title),
        _tag("link", channel.url),
        # RSS asks for a description, so one with nothing to say says its name.
        _tag("description", channel.description or channel.title),
        f'<atom:link href="{_attr(channel.feed_url)}" rel="self" type="{MEDIA_TYPE}" />',
        _tag("generator", channel.generator),
    ]
    if held:
        lines.append(_tag("lastBuildDate", _when(max(item.at for item in held))))
    if channel.picture:
        lines += [
            "<image>",
            _tag("url", channel.picture),
            _tag("title", channel.title),
            _tag("link", channel.url),
            "</image>",
        ]
    for item in held:
        lines += _item(item)
    return "\n".join([*lines, "</channel>", "</rss>", ""])
