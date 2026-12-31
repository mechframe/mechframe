"""What a page points at, and which addresses are checked at all (contract §3)."""

from __future__ import annotations

import pytest
from link_check import players, reading
from link_check.reading import Found, Place

from kernel import server_copy, storage
from kernel.server_copy import Page

SITE = "https://studio.example"
PAGE = f"{SITE}/blog/bread?page=2"
OURS = "https://studio.example/"


def _place(raw: str) -> tuple[str, bool] | None:
    found = reading.place(raw, page=PAGE, site=SITE)
    return (found.address, found.inside) if found else None


@pytest.mark.parametrize(
    ("raw", "is_"),
    [
        ("/about", ("/about", True)),
        ("/about?from=mail#team", ("/about", True)),
        ("knives", ("/blog/knives", True)),
        (OURS, ("/", True)),
        ("https://studio.example", ("/", True)),
        ("HTTPS://Studio.Example/About", ("/About", True)),
        ("//studio.example/about", ("/about", True)),
        ("/caf%C3%A9", ("/café", True)),
        ("/100%2525", ("/100%25", True)),  # decoded once, as the shell is given it
        ("https://other.example", ("https://other.example/", False)),
        ("https://other.example?b=c", ("https://other.example/?b=c", False)),
        ("https://other.example/a?b=c#d", ("https://other.example/a?b=c", False)),
        ("http://studio.example:8080/x", ("http://studio.example:8080/x", False)),
        ("https://www.studio.example/", ("https://www.studio.example/", False)),
        ("https://bücher.example/", ("https://xn--bcher-kva.example/", False)),
        # A name browsers open and `idna` won't spell out: an emoji's.
        ("https://xn--ls8h.example/", ("https://xn--ls8h.example/", False)),
    ],
)
def test_an_address_is_this_site_s_or_another_s(raw: str, is_: tuple[str, bool]) -> None:
    assert _place(raw) == is_


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "#need",
        "mailto:hello@studio.example",
        "tel:+15550100",
        "javascript:alert(1)",
        "/api/blog/posts",
        "/api",
        "/sitemap.xml",
        "/robots.txt",
        "/llms.txt",
        "/a%00b",
        "https://[half",
        "https://other.example/" + "a" * 2000,
        "/" + "%C3%A9" * 1200,
    ],
)
def test_what_isn_t_checked(raw: str) -> None:
    assert _place(raw) is None


def test_the_site_s_public_files_are_asked_for_even_under_its_own_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(storage, "public_url", lambda key: f"{SITE}/files/{key}")
    assert _place("/files/media/1.png") == (f"{SITE}/files/media/1.png", False)
    assert _place("/filesystem") == ("/filesystem", True)


def _read(words: str, **more: str) -> list[Found]:
    given = server_copy.Read(
        "page", 200, page=Page("Bread", "", []), words=words, url=PAGE, **more  # type: ignore[arg-type]
    )
    return reading.read(given, site=SITE)


def test_a_page_points_at_its_links_its_pictures_and_what_it_s_shared_with() -> None:
    found = _read(
        '<h1>Bread</h1><p>See <a href="/about">the  <strong>two</strong>\n of us</a> or '
        '<a href="https://mill.example/">the mill</a>.</p>'
        '<p><img src="https://cdn.example/loaf.png" alt="A loaf"></p>'
        '<p><a href="/shop"><img src="/bag.png" alt="A bag of flour"></a></p>',
        image=f"{SITE}/own.png",
        image_from="page",
    )
    assert [(each.place.address, each.kind, each.says) for each in found] == [
        ("/about", "link", "the two of us"),
        ("https://mill.example/", "link", "the mill"),
        ("https://cdn.example/loaf.png", "picture", "A loaf"),
        ("/bag.png", "picture", "A bag of flour"),
        ("/shop", "link", "A bag of flour"),
        ("/own.png", "share", ""),
    ]


def test_an_address_is_said_once_with_the_first_words_it_has() -> None:
    found = _read(
        '<p><a href="/about"></a><a href="/about#team">Us</a><a href="/about">Them</a></p>'
    )
    assert found == [Found(Place("/about", True), "link", "Us")]


def test_the_site_s_own_share_picture_isn_t_each_page_s() -> None:
    assert _read("<p>Bread</p>", image=f"{SITE}/card.png", image_from="site") == []


def test_what_isn_t_a_page_points_at_nothing() -> None:
    for kind, status in (("none", 404), ("closed", 200), ("failed", 500), ("file", 200)):
        given = server_copy.Read(kind, status)  # type: ignore[arg-type]
        assert reading.read(given, site=SITE) == []


# --- players ----------------------------------------------------------------------------------

YOUTUBE = "https://www.youtube.com/oembed?format=json&url=https%3A%2F%2Fwww.youtube.com%2F"
VIMEO = "https://vimeo.com/api/oembed.json?url=https%3A%2F%2Fvimeo.com%2F"
SOUNDCLOUD = "https://soundcloud.com/oembed?format=json&url=https%3A%2F%2F"
SPOTIFY = "https://open.spotify.com/oembed?url=https%3A%2F%2Fopen.spotify.com%2F"


@pytest.mark.parametrize(
    ("address", "asks"),
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=4", YOUTUBE + "watch%3Fv%3DdQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ?si=x", YOUTUBE + "watch%3Fv%3DdQw4w9WgXcQ"),
        ("https://m.youtube.com/shorts/dQw4w9WgXcQ", YOUTUBE + "watch%3Fv%3DdQw4w9WgXcQ"),
        ("https://www.youtube.com/live/dQw4w9WgXcQ", YOUTUBE + "watch%3Fv%3DdQw4w9WgXcQ"),
        (
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
            YOUTUBE + "watch%3Fv%3DdQw4w9WgXcQ",
        ),
        ("https://www.youtube.com/playlist?list=PL12", YOUTUBE + "playlist%3Flist%3DPL12"),
        ("https://www.youtube.com/embed/videoseries?list=PL12", YOUTUBE + "playlist%3Flist%3DPL12"),
        ("https://vimeo.com/76979871", VIMEO + "76979871"),
        ("https://vimeo.com/76979871/ab12cd34ef", VIMEO + "76979871%2Fab12cd34ef"),
        ("https://player.vimeo.com/video/76979871?h=ab12", VIMEO + "76979871%2Fab12"),
        (
            "https://soundcloud.com/somebody/a-song",
            SOUNDCLOUD + "soundcloud.com%2Fsomebody%2Fa-song",
        ),
        (
            "https://soundcloud.com/somebody/sets/a-record",
            SOUNDCLOUD + "soundcloud.com%2Fsomebody%2Fsets%2Fa-record",
        ),
        (
            "https://w.soundcloud.com/player/?url=https%3A//api.soundcloud.com/tracks/1",
            SOUNDCLOUD + "api.soundcloud.com%2Ftracks%2F1",
        ),
        (
            "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=x",
            SPOTIFY + "track%2F4uLU6hMCjMI75M1A2tKUQC",
        ),
        ("https://open.spotify.com/intl-de/album/1a", SPOTIFY + "album%2F1a"),
        ("https://open.spotify.com/embed/show/1a", SPOTIFY + "show%2F1a"),
    ],
)
def test_a_player_s_own_page_isn_t_what_s_asked(address: str, asks: str) -> None:
    assert players.oembed(address) == asks


@pytest.mark.parametrize(
    "address",
    [
        "https://www.youtube.com/@somebody",
        "https://www.youtube.com/watch",
        "https://youtu.be/",
        "https://vimeo.com/somebody",
        "https://vimeo.com/channels/staffpicks/76979871",
        "https://soundcloud.com/somebody",
        "https://soundcloud.com/pages/contact",
        "https://open.spotify.com/",
        "https://open.spotify.com/user/somebody",
        "https://somebody.bandcamp.com/track/a-song",
        "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_any_other_link_is_asked_itself(address: str) -> None:
    assert players.oembed(address) is None
