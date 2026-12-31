"""How an old address is read, matched and followed (contract §3), with no database."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from redirects import addresses
from redirects.addresses import Book, Refused

from kernel import server_copy


@dataclass
class Rule:
    key: str
    to: str
    under: bool = False
    rest: bool = False


@pytest.fixture(autouse=True)
def _this_site() -> Iterator[None]:
    before = server_copy._site
    server_copy._site = server_copy._Installed()
    server_copy.install(
        site_name="Studio", site_url="https://studio.example", old_hosts=["old.example"]
    )
    yield
    server_copy._site = before


@pytest.mark.parametrize(
    ("asked", "key"),
    [
        ("/About-Us/", "/about-us"),
        ("//shop///shoes//", "/shop/shoes"),
        ("/Cafe\u0301", "/caf\u00e9"),
        ("/", "/"),
        ("", "/"),
    ],
)
def test_capitals_and_slashes_make_no_difference(asked: str, key: str) -> None:
    assert addresses.key(asked) == key


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("/about-us", "/about-us"),
        (" /About%20Us/?from=mail#top ", "/About Us"),
        ("https://anything.example/shop/Blue%2FGreen/", "/shop/Blue/Green"),
        ("HTTP://old.example/index.php?page=2", "/index.php"),
        # As the page spells a kept one when it's changed (web/api.ts, `typed`).
        ("/100%25/caf\u00e9/a%23b%3Fc%20", "/100%/caf\u00e9/a#b?c "),
    ],
)
def test_an_old_address_is_kept_as_a_path(written: str, kept: str) -> None:
    assert addresses.old(written) == kept


@pytest.mark.parametrize(
    ("written", "why"),
    [
        ("", "Write the old address."),
        ("about-us", "Start it with /"),
        ("//old.example/a", "Start it with /"),
        ("https://[old", "isn't an address"),
        ("/", "home page"),
        ("https://old.example", "home page"),
        ("/?p=123", "after the ?"),
        ("/shop/*", "Everything under it too"),
        ("/api/things", "for itself"),
        ("/Admin", "for itself"),
        ("/" + "a" * 500, "longer than 500"),
        ("/a%00b", "no address can"),
        ("/x/../a", "without /./"),
        ("https://old.example/a/%2E%2e", "without /./"),
    ],
)
def test_what_can_t_be_an_old_address_says_why(written: str, why: str) -> None:
    with pytest.raises(Refused, match=r".") as refused:
        addresses.old(written)
    assert refused.value.field == "old"
    assert why in refused.value.why


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("/blog", "/blog"),
        ("/blog/Spring notes?x=1#top", "/blog/Spring%20notes?x=1#top"),
        ("/caf\u00e9/%C3%A9", "/caf%C3%A9/%C3%A9"),
        ("https://www.studio.example/blog?x=1", "/blog?x=1"),
        ("http://old.example", "/"),
        ("https://other.example/a?b=c", "https://other.example/a?b=c"),
        ("/\\other.example", "/%5Cother.example"),  # still this site
        ("https://other.example/a/../b", "https://other.example/a/../b"),  # theirs to read
        ("/blog/..a/.well-known/b.", "/blog/..a/.well-known/b."),
    ],
)
def test_where_it_goes_is_a_page_here_or_a_whole_address(written: str, kept: str) -> None:
    assert addresses.goes_to(written) == kept


@pytest.mark.parametrize(
    ("written", "why"),
    [
        ("", "Write where it goes."),
        ("blog", "Start it with /"),
        ("//other.example", "Start it with /"),
        ("javascript:alert(1)", "Start it with /"),
        ("http://other.example/", "with https://"),
        ("https://other.example/" + "a" * 2000, "longer than 2,000"),
        ("/x/../a", "without /./"),
        ("/%2e/a?b=c", "without /./"),
        ("/a/.%2E", "without /./"),
        ("https://www.studio.example/x/../a", "without /./"),
        ("http://old.example/x/../a", "without /./"),
    ],
)
def test_where_it_can_t_go_says_why(written: str, why: str) -> None:
    with pytest.raises(Refused, match=r".") as refused:
        addresses.goes_to(written)
    assert refused.value.field == "to"
    assert why in refused.value.why


def test_its_own_comes_before_the_longest_it_is_under() -> None:
    rules = [
        Rule("/shop", "/a", under=True),
        Rule("/shop/shoes", "/b", under=True),
        Rule("/shop/shoes/red", "/c"),
    ]

    def went(asked: str) -> str | None:
        taken = addresses.takes(asked)
        found = addresses.best(asked, [each for each in rules if each.key in taken])
        return found.to if found else None

    assert went("/shop/shoes/red") == "/c"
    assert went("/shop/shoes/red/laces") == "/b"  # the exact one takes only itself
    assert went("/shop/hats") == went("/shop") == "/a"
    assert went("/shoppers") is None


def test_a_very_long_address_costs_little() -> None:
    assert len(addresses.takes("/a" * 30_000)) == 250


def test_the_rest_goes_along_and_never_to_another_host() -> None:
    here = Rule("/journal", "/blog?from=old#top", under=True, rest=True)
    assert addresses.where(here, "/Journal/Spring Notes/1") == "/blog/Spring%20Notes/1?from=old#top"
    assert addresses.where(here, "/journal") == "/blog?from=old#top"
    home = Rule("/journal", "/", under=True, rest=True)
    assert addresses.where(home, "/journal//evil.example/a") == "/evil.example/a"
    assert addresses.where(home, "/journal/\\evil.example") == "/%5Cevil.example"
    assert addresses.where(home, "/journal/a?b#c") == "/a%3Fb%23c"
    away = Rule("/journal", "https://other.example", under=True, rest=True)
    assert (
        addresses.where(away, "/journal/@evil.example") == "https://other.example/%40evil.example"
    )
    for climbs in ("/journal/../admin", "/journal/a/./b"):
        assert addresses.where(away, climbs) is None


def test_one_that_is_there_already_goes_nowhere() -> None:
    rule = Rule("/shop", "/Shop/all?x=1", under=True)
    assert addresses.where(rule, "/shop/hats") == "/Shop/all?x=1"
    assert addresses.where(rule, "/shop/ALL/") is None


@pytest.mark.parametrize(
    ("path", "counted"),
    [
        ("/About/", "/about"),
        ("/wp-content/uploads/menu.pdf", "/wp-content/uploads/menu.pdf"),
        ("/", None),
        ("/.env", None),
        ("/a/.git/config", None),
        ("/wp-login.php", None),
        ("/WP-Admin/options.php", None),
        ("/unsubscribe/sam@mail.example", None),
        ("/" + "a" * 500, None),
        ("/a\x07b", None),
    ],
)
def test_only_what_somebody_may_have_meant_is_counted(path: str, counted: str | None) -> None:
    assert addresses.countable(path) == counted


# --- circles --------------------------------------------------------------------------------------


def _round(*rules: Rule) -> str | None:
    """What the last one added makes of the rest."""
    book = Book(rules)
    return book.goes_round(rules[-1])


def test_a_chain_ends_and_a_circle_is_found() -> None:
    a, b = Rule("/a", "/b"), Rule("/b", "/c")
    assert _round(a, b) is None
    assert _round(a, b, Rule("/c", "/A/?again")) == "/c"
    assert _round(a, b, Rule("/c", "https://studio.other.example/a")) is None


def test_a_folder_may_lead_into_itself_once() -> None:
    assert _round(Rule("/shop", "/shop", under=True)) is None
    assert _round(Rule("/shop", "/shop/all", under=True)) is None
    assert _round(Rule("/shop", "/shop/all", under=True, rest=True)) == "/shop"


def test_a_circle_that_grows_or_needs_one_address_is_found() -> None:
    grows = Rule("/a", "/b/c", under=True, rest=True), Rule("/b", "/a", under=True, rest=True)
    assert _round(*grows) is not None
    back = Rule("/b/special", "/a/special")
    folder = Rule("/a", "/b", under=True, rest=True)
    assert _round(back, folder) == "/b/special"
    assert _round(folder, back) == "/b/special"


def test_more_moves_than_a_browser_makes_is_a_circle() -> None:
    def chain(moves: int) -> list[Rule]:
        return [Rule(f"/{n}", f"/{n + 1}") for n in range(moves, 0, -1)]

    assert _round(*chain(19)) is None
    assert _round(*chain(20)) == "/1"


def test_taking_one_away_can_leave_a_circle() -> None:
    book = Book([Rule("/a", "/b/c"), Rule("/b", "/a", under=True), Rule("/b/c", "/z")])
    assert book.goes_round() is None
    book.drop("/b/c")
    assert book.goes_round() is not None
