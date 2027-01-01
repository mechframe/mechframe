"""`kernel.source_maps` (decision 0166): a place in the built web app, found in the source
it was made from."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from harness.fake_build import Segment, built, source_map
from kernel.source_maps import KEPT, Place, Spot, WebBuild, asset

NAME = "index-1a2b.js"


def _build(root: Path, **files: Any) -> WebBuild:
    built(root, NAME, **files)
    return WebBuild.of(root, (root / "index.html").read_text("utf-8"))


@pytest.mark.parametrize(
    ("address", "name"),
    [
        ("https://site.test/assets/index-1a2b.js", "index-1a2b.js"),
        ("/assets/index-1a2b.js", "index-1a2b.js"),
        ("https://site.test/assets/index-1a2b.js?x=1", "index-1a2b.js"),
        ("https://site.test/other/index-1a2b.js", None),
        ("https://site.test/blog/hello", None),
        ("https://site.test/assets/../secret.js", None),
        ("https://site.test/assets/%2e%2e%2fsecret.js", None),
        ("chrome-extension://abcdef/assets/index-1a2b.js", None),
        ("https://[bad/assets/a.js", None),
    ],
)
def test_only_the_site_s_own_built_scripts_have_a_name(address: str, name: str | None) -> None:
    assert asset(address) == name


def test_a_build_goes_by_its_entry_script(tmp_path: Path) -> None:
    build = _build(tmp_path)
    assert (build.name, build.has(NAME), build.has("index-old.js")) == (NAME, True, False)
    # Vite writes it another way round, and a site's own scripts may come first.
    text = (
        '<script src="/assets/early.js"></script>'
        f'<script crossorigin src="/assets/{NAME}" type="module"></script>'
    )
    assert WebBuild.of(tmp_path, text).name == NAME
    # In development the page's own script is a source, and there's no build.
    assert WebBuild.of(tmp_path, '<script type="module" src="/src/main.tsx"></script>').name == ""
    assert WebBuild.of(None, text).name == ""


async def test_a_place_is_found_in_its_source(tmp_path: Path) -> None:
    build = _build(tmp_path, map_=source_map())
    spots = [Spot(NAME, 1, 105), Spot(NAME, 1, 130), Spot(NAME, 1, 5), Spot(NAME, 2, 1)]
    cart, later, library, second = await build.places(spots)
    # A column between two belongs to the one before it.
    assert cart == Place(
        "src/modules/shop/web/Cart.tsx", 3, 7, "return cart.lines.length;", True, True
    )
    assert (later.file, later.line) == ("src/modules/shop/web/Cart.tsx", 4)
    # A library's is said to be one, and its words aren't kept.
    assert (library.file, library.own, library.code) == (
        "node_modules/react-dom/index.js",
        False,
        "",
    )
    assert (second.file, second.line) == ("src/site/Home.tsx", 1)


async def test_without_a_map_a_place_is_the_built_file_s(tmp_path: Path) -> None:
    (place,) = await _build(tmp_path).places([Spot(NAME, 1, 105)])
    assert place == Place(f"assets/{NAME}", 1, 105)


@pytest.mark.parametrize(
    "map_",
    [
        "not json",
        "[]",
        {"version": 2},
        {"version": 3, "sections": []},
        {"version": 3, "sources": ["a.ts"]},
        {"version": 3, "sources": ["a.ts"], "mappings": "A!A"},
        {"version": 3, "sources": None, "mappings": ""},
    ],
)
async def test_a_bad_map_is_as_none_and_said_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, map_: Any
) -> None:
    build = _build(tmp_path, map_=map_)
    with caplog.at_level(logging.WARNING, logger="kernel.source_maps"):
        for _ in range(2):
            (place,) = await build.places([Spot(NAME, 1, 105)])
            assert place.file == f"assets/{NAME}"
            assert not place.mapped
    assert len(caplog.records) == 1


async def test_a_place_the_map_says_nothing_of_is_the_built_file_s(tmp_path: Path) -> None:
    # A segment with no source, a line past the end, and a source that isn't listed.
    lost = source_map([[Segment(0, None, 0, 0), Segment(50, 9, 0, 0)]])
    build = _build(tmp_path, map_=lost)
    for spot in (Spot(NAME, 1, 10), Spot(NAME, 1, 60), Spot(NAME, 7, 1), Spot(NAME, 0, 1)):
        (place,) = await build.places([spot])
        assert not place.mapped


async def test_a_source_s_words_may_be_missing(tmp_path: Path) -> None:
    map_ = source_map()
    del map_["sourcesContent"]
    (place,) = await _build(tmp_path, map_=map_).places([Spot(NAME, 1, 105)])
    assert (place.line, place.code, place.mapped) == (3, "", True)
    # Older tools name libraries by their folder alone.
    del map_["ignoreList"]
    other = tmp_path / "other"
    (place,) = await _build(other, map_=map_).places([Spot(NAME, 1, 5)])
    assert not place.own


async def test_only_a_few_maps_are_kept_ready(tmp_path: Path) -> None:
    build = _build(tmp_path)
    for number in range(KEPT + 3):
        built(tmp_path, f"part-{number}.js", map_=source_map())
        await build.places([Spot(f"part-{number}.js", 1, 105)])
    assert len(build._maps) == KEPT
