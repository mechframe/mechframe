"""A page's share picture (contract §2): its title, the site's name and an accent
bar, drawn by this code in the kernel's own Inter, with no AI, so the same page
gives the same picture each time.

1200 by 630, the size Facebook asks for and everyone else takes. Each is a new
file: the places a link is shared keep a picture by its address, so one drawn
again under the old address would never show.
"""

from __future__ import annotations

import unicodedata
from typing import Final
from xml.sax.saxutils import escape

from kernel import svg
from seo.schemas import Colours

WIDTH: Final = 1200
HEIGHT: Final = 630
#: Room for the words, right of the bar.
LEFT: Final = 96
ROOM: Final = WIDTH - 2 * LEFT
#: The title's sizes, the largest that fits taken, its line height and the room it has down.
LARGEST: Final = 96
SMALLEST: Final = 48
LEADING: Final = 1.12
DEPTH: Final = 370
FOOT: Final = 34

#: Inter Bold's advance for each character, in thousandths of its size (Inter 4,
#: `kernel/fonts/Inter-Bold.ttf`), so a line is broken where the drawing needs it.
_MEASURED: Final = (
    "237 338 552 649 655 1016 672 339 377 377 559 679 334 468 334 388 "  # the space to /
    "674 431 630 646 676 622 649 582 651 649 334 343 679 679 679 560 1016 "  # 0 to @
    "747 662 740 722 607 587 750 747 281 584 719 565 932 "  # A to M
    "762 771 648 777 657 655 667 732 747 1038 738 731 664 "  # N to Z
    "377 388 377 487 476 365 "  # [ to `
    "581 630 588 630 596 398 632 623 271 271 580 271 913 "  # a to m
    "623 613 630 630 407 560 366 623 600 850 580 602 573 "  # n to z
    "469 372 469 679"  # { to ~
)
_ADVANCE: Final = {chr(32 + n): int(each) for n, each in enumerate(_MEASURED.split())}
#: A letter with no measure here: wider than most, so a line of them still fits.
_WIDE: Final = 860
#: The alphabets Inter has. A title in another one would be drawn as empty boxes.
_ALPHABETS: Final = ("LATIN", "GREEK", "CYRILLIC")
#: Symbols Inter has; the rest, emoji among them, are left out of the picture.
_SYMBOLS: Final = frozenset("©®™°")
#: What stands between a title and the site's name: a dot, a bar, a dash or a colon.
_BETWEEN: Final = "\u00b7|\u2013\u2014-:\u2022"


def _drawn(text: str) -> str | None:
    """`text` as Inter can draw it, on one line, or None when a letter isn't in it."""
    kept = []
    for char in unicodedata.normalize("NFC", text):
        kind = unicodedata.category(char)
        if kind[0] == "L" and not unicodedata.name(char, "").startswith(_ALPHABETS):
            return None
        if kind[0] in "LNPZ" or char in _SYMBOLS or kind in ("Sm", "Sc", "Mn"):
            kept.append(char)
        elif kind[0] == "S" or kind in ("Cc", "Cf"):
            kept.append(" " if kind == "Cc" else "")
    said = " ".join("".join(kept).split())
    return said if any(char.isalnum() for char in said) else None


def says(title: str, name: str, url: str) -> str | None:
    """What a page's picture says: its title, without the site's name at its end,
    and under it the name, or the address on the page that's titled with the name
    alone. None when there's no title, or no letters for it."""
    title, name = " ".join(title.split()), " ".join(name.split())
    if name and title.endswith(name) and title != name:
        rest = title.removesuffix(name).rstrip()
        if rest and rest[-1] in _BETWEEN:
            title = rest.rstrip(_BETWEEN + " ") or title
    host = url.partition("://")[2].partition("/")[0]
    said = _drawn(title)
    if said is None:
        return None
    foot = (host if title == name else _drawn(name)) or host
    return f"{said}\n{foot}"


def _advance(text: str) -> float:
    """How wide `text` is in Inter Bold, in its own size."""
    total = 0
    for char in unicodedata.normalize("NFD", text):
        if unicodedata.combining(char) == 0:
            total += _ADVANCE.get(char, _WIDE)
    return total / 1000


def _broken(word: str, room: float) -> list[str]:
    """A word wider than a line, in pieces that fit one."""
    pieces = [""]
    for char in word:
        if pieces[-1] and _advance(pieces[-1] + char) > room:
            pieces.append("")
        pieces[-1] += char
    return pieces


def _wrapped(words: list[str], room: float) -> list[str]:
    lines: list[str] = []
    for word in words:
        if lines and _advance(f"{lines[-1]} {word}") <= room:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def lines(title: str) -> tuple[list[str], int]:
    """The title's lines, and the largest size they fit at. Lines are evened out:
    broken as narrow as the same number of lines allows."""
    words = title.split()
    for size in range(LARGEST, SMALLEST - 1, -4):
        room, most = ROOM / size, int(DEPTH / (size * LEADING))
        if max(_advance(word) for word in words) > room:
            continue
        found = _wrapped(words, room)
        if len(found) > most:
            continue
        narrow, wide = room / 2, room
        for _ in range(12):
            middle = (narrow + wide) / 2
            fits = max(_advance(word) for word in words) <= middle
            if fits and len(_wrapped(words, middle)) == len(found):
                wide = middle
            else:
                narrow = middle
        return _wrapped(words, wide), size
    room, most = ROOM / SMALLEST, int(DEPTH / (SMALLEST * LEADING))
    found = _wrapped([piece for word in words for piece in _broken(word, room)], room)
    if len(found) > most:
        last = found[most - 1]
        while _advance(f"{last}…") > room:
            last = last[:-1]
        found = [*found[: most - 1], f"{last.rstrip()}…"]
    return found, SMALLEST


def drawing(said: str, colours: Colours) -> str:
    """The picture as an SVG, through the kernel's cleaner as any drawing is."""
    title, _, foot = said.partition("\n")
    held, size = lines(title)
    text = f'font-family="{svg.FONT_FAMILY}" fill="{colours.ink}"'
    step = size * LEADING
    first = 88 + size * 0.86
    room = ROOM * 1000 // (FOOT * 640)  # SemiBold is a little narrower than Bold
    foot = foot if len(foot) <= room else f"{foot[: room - 1].rstrip()}…"
    parts = [
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{colours.ground}"/>',
        f'<rect width="20" height="{HEIGHT}" fill="{colours.accent}"/>',
        *(
            f'<text x="{LEFT}" y="{first + n * step:.1f}" font-size="{size}" font-weight="700" '
            f"{text}>{escape(line)}</text>"
            for n, line in enumerate(held)
        ),
        f'<rect x="{LEFT}" y="{HEIGHT - 150}" width="72" height="6" fill="{colours.accent}"/>',
        f'<text x="{LEFT}" y="{HEIGHT - 84}" font-size="{FOOT}" font-weight="600" {text}>'
        f"{escape(foot)}</text>",
    ]
    whole = (
        f'<svg xmlns="{svg.SVG_NS}" viewBox="0 0 {WIDTH} {HEIGHT}">'
        f"<title>{escape(title)}</title>{''.join(parts)}</svg>"
    )
    return svg.clean(whole, width=WIDTH, height=HEIGHT)


async def png(said: str, colours: Colours) -> bytes:
    return await svg.png(drawing(said, colours), width=WIDTH, height=HEIGHT)
