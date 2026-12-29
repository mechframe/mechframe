"""New Release's own checks, beside the ones every theme has (test_themes.py): its README's
rule for words on the color blocks, and its design's two flat rules, no drop shadow and no
gradient."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools import themes

THEME = themes.load(Path(__file__).resolve().parents[1] / "themes" / "new-release")
LIGHT_BLOCKS = ["sky", "pink", "mint", "lilac", "yellow", "lime", "peach", "blush"]
DARK_BLOCKS = ["navy", "tomato", "magenta"]


def hex_of(path: str) -> str:
    value = themes.literal(THEME.by_path[path], THEME.by_path)
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value), f"{path} is {value!r}, not an opaque hex"
    return value


def luminance(color: str) -> float:
    channels = [int(color[at : at + 2], 16) / 255 for at in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


#: (words, block, minimum): what the README lets a page write on a block. Navy keeps the README's
#: own 8.2:1 on the light blocks; the rest 4.5:1 (WCAG 2.2, 1.4.3).
WORDS = (
    [("color.brand.navy", f"color.brand.{block}", 8.2) for block in LIGHT_BLOCKS]
    + [("color.palette.white", f"color.brand.{block}", 4.5) for block in DARK_BLOCKS]
    + [
        (f"color.brand.{words}", ground, 4.5)
        for words in ["tomato", "magenta"]
        for ground in ["color.palette.white", "color.brand.blush"]
    ]
)


def test_every_block_is_checked() -> None:
    blocks = {path.removeprefix("color.brand.") for path in THEME.by_path if "color.brand." in path}
    assert blocks == {*LIGHT_BLOCKS, *DARK_BLOCKS}


@pytest.mark.parametrize(("words", "block", "minimum"), WORDS)
def test_words_read_on_the_blocks(words: str, block: str, minimum: float) -> None:
    got = ratio(hex_of(words), hex_of(block))
    assert got >= minimum, f"{words} on {block} is {got:.2f}:1, needs {minimum}:1"


def test_it_is_flat() -> None:
    shadows = {token.path[1] for token in THEME.tokens if token.path[0] == "shadow"}
    assert shadows == {name.split(".")[1] for name in themes.REQUIRED if name.startswith("shadow.")}
    css = themes.render_css(THEME).lower()  # a CSS function's name is the same in any case
    assert "gradient(" not in css
    assert "drop-shadow(" not in css
