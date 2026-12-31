"""RSS written out (`dev plans/contracts/feeds.md` §2), read back by a parser: whatever
is in a title or a post, what comes out is what went in, or it's left out."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta, timezone

import pytest
from feeds.public import Channel, Enclosure, Item, rss
from feeds.rss import whole

from .conftest import NS

AT = datetime(2029, 12, 1, 9, 30, tzinfo=UTC)
CHANNEL = Channel("Example Studio", "https://studio.example/", "https://studio.example/feed")
AWKWARD = "Fish & chips <b>\"hot\"</b> ]]> 'n' café 🎷 &amp;"


def _read(text: str) -> ET.Element:
    channel = ET.fromstring(text.encode()).find("channel")  # noqa: S314 - our own
    assert channel is not None
    return channel


def test_every_value_comes_back_as_it_went_in() -> None:
    item = Item(
        id="blog.post:1",
        title=AWKWARD,
        url="https://studio.example/blog/fish-%26-chips?a=1&b=2",
        at=AT.astimezone(timezone(timedelta(hours=-5))),
        description=AWKWARD,
        text=f"<p>{'x' * 10} ]]&gt; &amp;amp; café</p>",
        picture="https://cdn.example/a.png?w=1&h=2",
        category="Posts & more",
        enclosure=Enclosure("https://cdn.example/a.mp3?x=1&y=2", 1204, "audio/mpeg"),
    )
    channel = _read(rss(CHANNEL, [item]))
    [found] = channel.findall("item")
    assert found.findtext("title") == AWKWARD
    assert found.findtext("link") == item.url
    assert found.findtext("description") == AWKWARD
    assert found.findtext("content:encoded", namespaces=NS) == item.text
    assert found.findtext("category") == "Posts & more"
    assert found.findtext("pubDate") == "Sat, 01 Dec 2029 09:30:00 GMT"
    guid = found.find("guid")
    assert guid is not None
    assert (guid.text, guid.attrib) == ("blog.post:1", {"isPermaLink": "false"})
    picture = found.find("media:content", NS)
    assert picture is not None
    assert picture.attrib == {"url": item.picture, "medium": "image"}
    enclosure = found.find("enclosure")
    assert enclosure is not None
    assert enclosure.attrib == {
        "url": "https://cdn.example/a.mp3?x=1&y=2",
        "length": "1204",
        "type": "audio/mpeg",
    }


def test_what_xml_cant_hold_is_left_out() -> None:
    item = Item(
        "1", "a\x00b\x0bc\ud800d\ufffee\tf", "https://studio.example/a", AT, text="<p>\x07!</p>"
    )
    [found] = _read(rss(CHANNEL, [item])).findall("item")
    assert found.findtext("title") == "abcde\tf"
    assert found.findtext("content:encoded", namespaces=NS) == "<p>!</p>"


def test_the_channel_says_what_it_is_and_is_the_same_until_somethings_new() -> None:
    older = Item("1", "Older", "https://studio.example/a", AT)
    newer = Item("2", "Newer", "https://studio.example/b", AT + timedelta(days=2))
    said = rss(CHANNEL, [newer, older])
    assert said == rss(CHANNEL, [newer, older])
    channel = _read(said)
    assert channel.findtext("title") == channel.findtext("description") == "Example Studio"
    assert channel.findtext("lastBuildDate") == "Mon, 03 Dec 2029 09:30:00 GMT"
    link = channel.find("atom:link", NS)
    assert link is not None
    assert link.attrib == {
        "href": "https://studio.example/feed",
        "rel": "self",
        "type": "application/rss+xml",
    }
    assert channel.find("image") is None
    # A thing with nothing more to say has no empty tags.
    first = channel.find("item")
    assert first is not None
    assert [each.tag for each in first] == ["title", "link", "guid", "pubDate"]

    full = Channel(
        "S", "https://s.example/", "https://s.example/feed", "New here.", "https://s.example/l.png"
    )
    channel = _read(rss(full, []))
    assert channel.findtext("description") == "New here."
    assert channel.findtext("image/url") == "https://s.example/l.png"
    assert channel.find("lastBuildDate") is None


@pytest.mark.parametrize(
    ("markup", "made"),
    [
        (
            '<a href="/about?a=1&amp;b=2">x</a>',
            '<a href="https://s.example/about?a=1&amp;b=2">x</a>',
        ),
        (
            '<img src="/media/a.png" alt="a > b">',
            '<img src="https://s.example/media/a.png" alt="a > b">',
        ),
        ('<a href="#part">x</a>', '<a href="https://s.example/blog/hello#part">x</a>'),
        (
            '<a title="t" href="beside">x</a>',
            '<a title="t" href="https://s.example/blog/beside">x</a>',
        ),
        ('<a href="https://other.example/a">x</a>', '<a href="https://other.example/a">x</a>'),
        ('<a href="mailto:a@b.example">x</a>', '<a href="mailto:a@b.example">x</a>'),
        # Words that read like an address: a code sample, and a picture's own words.
        ('<code>&lt;a href="/a"&gt;</code>', '<code>&lt;a href="/a"&gt;</code>'),
        ('<p>say href="/a" src="/b"</p>', '<p>say href="/a" src="/b"</p>'),
        ('<a href="https://[bad">x</a>', '<a href="https://[bad">x</a>'),
    ],
)
def test_addresses_are_made_whole_and_words_are_left(markup: str, made: str) -> None:
    assert whole(markup, "https://s.example/blog/hello") == made
