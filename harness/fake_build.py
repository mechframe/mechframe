"""A built web app for the tests that need one: an entry script, and its source map made by
hand, so each place in it is known."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple

CART = "export function Cart() {\n  const cart = useCart();\n  return cart.lines.length;\n}\n"
HOME = 'throw new Error("No home page.");\n'
LIBRARY = "function render() {}\n"

_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


class Segment(NamedTuple):
    """From `column` of the built line, the source at `row` and `place`, all from 0."""

    column: int
    source: int | None
    row: int
    place: int


#: One built line: the library to column 100, `Cart.tsx`'s third line to 120, its fourth after;
#: then a second, `Home.tsx`.
LINES: Sequence[Sequence[Segment]] = (
    (Segment(0, 1, 0, 0), Segment(100, 0, 2, 6), Segment(120, 0, 3, 0)),
    (Segment(0, 2, 0, 0),),
)


def _written(number: int) -> str:
    value = (-number << 1) | 1 if number < 0 else number << 1
    text = ""
    while True:
        digit, value = value & 31, value >> 5
        text += _LETTERS[digit | 32 if value else digit]
        if not value:
            return text


def source_map(lines: Sequence[Sequence[Segment]] = LINES) -> dict[str, Any]:
    """A map as Vite writes one into `dist/assets/`."""
    source = row = place = 0
    written = []
    for line in lines:
        at = 0
        found = []
        for each in line:
            numbers = [each.column - at]
            at = each.column
            if each.source is not None:
                numbers += [each.source - source, each.row - row, each.place - place]
                source, row, place = each.source, each.row, each.place
            found.append("".join(_written(number) for number in numbers))
        written.append(",".join(found))
    return {
        "version": 3,
        "file": "index.js",
        "names": [],
        "sources": [
            "../../src/modules/shop/web/Cart.tsx",
            "../../node_modules/react-dom/index.js",
            "../../src/site/Home.tsx",
        ],
        "sourcesContent": [CART, LIBRARY, HOME],
        "ignoreList": [1],
        "mappings": ";".join(written),
    }


def built(root: Path, name: str, *, map_: Any = None) -> Path:
    """A built app at `root` whose entry is `name`, with its map when one's given; a second
    script beside one that's there already."""
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "assets" / name).write_text("console.log(1)", "utf-8")
    index = root / "index.html"
    if not index.exists():
        index.write_text(
            "<!doctype html><html><head><!-- page-head --><!-- /page-head -->"
            f'<script type="module" crossorigin src="/assets/{name}"></script></head>'
            '<body><div id="root"><!-- page-body --><!-- /page-body --></div></body></html>',
            "utf-8",
        )
    if map_ is not None:
        text = map_ if isinstance(map_, str) else json.dumps(map_)
        (root / "assets" / f"{name}.map").write_text(text, "utf-8")
    return root
