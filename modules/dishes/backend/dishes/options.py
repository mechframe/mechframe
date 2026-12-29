"""What the site's code gives dishes (hook 12, decision 0082), in its
`backend/app/site/options.py`:

    from dishes.public import Color, Options, Place, Render

    OPTIONS: dict[str, object] = {
        "dishes": Options(
            renders=(
                Render("tomato-tart", "Tomato tart", "/renders/tomato-tart.webp", 1200, 900,
                       alt="A tomato tart, whole", blink="/renders/tomato-tart-blink.webp"),
            ),
            colors=(Color("mint", "Mint", "#bfe8d0"),),
            home=(Place("wide", "Wide tile"), Place("small", "Small tile")),
        ),
    }

A render's file is in the site's `web/public/`, so its address stays the
same from one build to the next. A colour is a name the site's own pages map
to a theme token: `swatch` only paints the admin's choice. Each value checks
itself as it's made, so a site with a bad one fails at its import. With no
options, dishes work on media's photos alone.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from kernel import site_options

#: A key: lowercase letters and digits, single hyphens between them.
KEY = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_KEY = 80
MAX_LABEL = 80
MAX_ALT = 300
MAX_PATH = 500
#: The longest side a render may say it has.
MAX_SIDE = 10_000
_HEX = re.compile(r"#[0-9a-f]{6}")


def _key(value: object, what: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_KEY or not KEY.fullmatch(value):
        raise ValueError(
            f"{what} is lowercase letters and digits with single hyphens between, "
            f"{MAX_KEY} at most, not {value!r}."
        )
    return value


def _words(value: object, what: str, most: int, *, least: int = 1) -> str:
    flat = " ".join(value.split()) if isinstance(value, str) else None
    if flat is None or not least <= len(flat) <= most:
        raise ValueError(f"{what} is {least} to {most} characters, not {value!r}.")
    return flat


def _path(value: object, what: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) > MAX_PATH
        or ".." in value.split("/")
        or not value.startswith("/")
        or value.startswith("//")
        or value.endswith("/")
        or any(each in value for each in "\\?#")
        or any(ord(each) <= 32 or ord(each) == 127 for each in value)
    ):
        raise ValueError(f"{what} is a file on the site, such as /renders/x.webp, not {value!r}.")
    return value


@dataclass(frozen=True)
class Render:
    """A picture shipped with the site: its `key` (what a dish keeps), its
    `label` on the admin, the file's path on the site and its size in pixels.
    `alt` says what it shows, empty for one that's only decoration, and
    `blink` is a second frame of the same size, shown for a moment."""

    key: str
    label: str
    src: str
    width: int
    height: int
    alt: str = ""
    blink: str | None = None

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "key", _key(self.key, "A render's key"))
        set_(self, "label", _words(self.label, f"The render {self.key}'s label", MAX_LABEL))
        set_(self, "alt", _words(self.alt, f"The render {self.key}'s alt", MAX_ALT, least=0))
        _path(self.src, f"The render {self.key}'s src")
        if self.blink is not None:
            _path(self.blink, f"The render {self.key}'s blink")
        for side in (self.width, self.height):
            if isinstance(side, bool) or not isinstance(side, int) or not 1 <= side <= MAX_SIDE:
                raise ValueError(f"The render {self.key}'s size is in whole pixels, not {side!r}.")


@dataclass(frozen=True)
class Color:
    """A colour the site's pages know by its `key`; `swatch`, `#rrggbb`, is
    what the admin's choice of it looks like."""

    key: str
    label: str
    swatch: str

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "key", _key(self.key, "A colour's key"))
        set_(self, "label", _words(self.label, f"The colour {self.key}'s label", MAX_LABEL))
        swatch = self.swatch.lower() if isinstance(self.swatch, str) else ""
        if not _HEX.fullmatch(swatch):
            raise ValueError(f"The colour {self.key}'s swatch is #rrggbb, not {self.swatch!r}.")
        set_(self, "swatch", swatch)


@dataclass(frozen=True)
class Place:
    """One way a dish may stand on the site's home page, such as a wide tile."""

    key: str
    label: str

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "key", _key(self.key, "A home page place's key"))
        set_(self, "label", _words(self.label, f"The place {self.key}'s label", MAX_LABEL))


def _each(given: Iterable[object], kind: type, what: str) -> tuple[object, ...]:
    items = tuple(given)
    keys = []
    for each in items:
        if not isinstance(each, kind):
            raise ValueError(f"{what} holds {kind.__name__} values, not {each!r}.")
        keys.append(getattr(each, "key"))  # noqa: B009
    for key in keys:
        if keys.count(key) > 1:
            raise ValueError(f"The site's code names {what}'s {key} twice.")
    return items


@dataclass(frozen=True)
class Options:
    """The renders, colours and home page places a dish may have, each in the
    order the admin offers them."""

    renders: tuple[Render, ...] = ()
    colors: tuple[Color, ...] = ()
    home: tuple[Place, ...] = ()

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "renders", _each(self.renders, Render, "renders"))
        set_(self, "colors", _each(self.colors, Color, "colors"))
        set_(self, "home", _each(self.home, Place, "home"))

    def render(self, key: str | None) -> Render | None:
        """The render named `key`, or None once the site's code no longer names it."""
        return next((each for each in self.renders if each.key == key), None)

    def color(self, key: str | None) -> Color | None:
        return next((each for each in self.colors if each.key == key), None)

    def place(self, key: str | None) -> Place | None:
        return next((each for each in self.home if each.key == key), None)


def given() -> Options:
    """The site's options, or none of any when it gives none."""
    found = site_options("dishes")
    return found if isinstance(found, Options) else Options()
