"""The players a site's code names (hook 12, decision 0082; `dev plans/contracts/video-and-players.md`
§2 G): featured's `SITE_OPTIONS`. A site gives them in its `app/site/options.py`:

    from featured.public import Player, Players

    OPTIONS = {
        "featured": Players((
            Player("spotlight", "Spotlight", ("discography.track",),
                   "the homepage, in the Spotlight bar", on_dashboard=True),
            Player("videos", "Videos", ("youtube", "media.video"),
                   "the homepage's Videos player and the Videos page",
                   kinds=(("music-video", "Music video"), ("poetry", "Poetry"))),
        )),
    }

Each value checks itself as it's made, so a site with a bad one fails at its
import. This file imports nothing of featured's but its limits, so the
package's `__init__.py` can name `Players` without loading the rest.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from featured.models import (
    KEY_PATTERN,
    MAX_KEY,
    MAX_KIND,
    MAX_KINDS,
    MAX_LABEL,
    MAX_SHOWS_ON,
    MAX_TYPE,
)

_KEY = re.compile(KEY_PATTERN)


def _words(text: object, what: str, most: int) -> str:
    if not isinstance(text, str) or not 1 <= len(" ".join(text.split())) <= most:
        raise ValueError(f"{what} is 1 to {most} characters, not {text!r}.")
    return " ".join(text.split())


def _key(text: object, what: str, most: int) -> str:
    if not isinstance(text, str) or len(text) > most or not _KEY.fullmatch(text):
        raise ValueError(
            f"{what} is lowercase letters and digits with single hyphens between, "
            f"{most} at most, not {text!r}."
        )
    return text


@dataclass(frozen=True)
class Player:
    """One player the site's code names: the `key` its pages read, its tab's
    `label` when its row is first made (then the owner's), the types it takes
    (`kernel.refs`' types, or "youtube"), where it shows (`shows_on`: "Shows on
    [it]." on Players), a video's `kinds` as `(key, label)` pairs, and whether
    the Dashboard shows it when its row is first made (then the owner's)."""

    key: str
    label: str
    accepts: tuple[str, ...]
    shows_on: str
    kinds: tuple[tuple[str, str], ...] = ()
    on_dashboard: bool = False

    def __post_init__(self) -> None:
        set_ = object.__setattr__
        set_(self, "key", _key(self.key, "A player's key", MAX_KEY))
        set_(self, "label", _words(self.label, f"The {self.key} player's name", MAX_LABEL))
        set_(
            self,
            "shows_on",
            _words(self.shows_on, f"Where the {self.key} player shows", MAX_SHOWS_ON),
        )
        accepts = tuple(self.accepts) if not isinstance(self.accepts, str) else (self.accepts,)
        if not accepts:
            raise ValueError(f"The {self.key} player takes at least one type.")
        for each in accepts:
            if not isinstance(each, str) or not 1 <= len(each) <= MAX_TYPE:
                raise ValueError(
                    f"The {self.key} player takes a type of 1 to {MAX_TYPE} characters, not {each!r}."
                )
        if len(set(accepts)) != len(accepts):
            raise ValueError(f"The {self.key} player names a type twice in what it takes.")
        set_(self, "accepts", accepts)
        kinds = tuple(self.kinds)
        if len(kinds) > MAX_KINDS:
            raise ValueError(f"The {self.key} player has {MAX_KINDS} kinds at most.")
        made: list[tuple[str, str]] = []
        for pair in kinds:
            if not (isinstance(pair, tuple | list) and len(pair) == 2):
                raise ValueError(
                    f"The {self.key} player's kind is a (key, label) pair, not {pair!r}."
                )
            made.append(
                (
                    _key(pair[0], f"The {self.key} player's kind", MAX_KIND),
                    _words(pair[1], f"The {self.key} player's kind {pair[0]}", MAX_LABEL),
                )
            )
        if len({each for each, _label in made}) != len(made):
            raise ValueError(f"The {self.key} player names a kind twice.")
        set_(self, "kinds", tuple(made))
        if not isinstance(self.on_dashboard, bool):
            raise ValueError(f"The {self.key} player's on_dashboard is True or False.")


@dataclass(frozen=True)
class Players:
    """The players the site's code names, in its tabs' order for rows made
    together. Empty names none: Players keeps New player then."""

    items: tuple[Player, ...] = field(default=())

    def __post_init__(self) -> None:
        given: Iterable[object] = self.items
        items = tuple(given)
        for each in items:
            if not isinstance(each, Player):
                raise ValueError(f"Players holds Player values, not {each!r}.")
        keys = [each.key for each in items if isinstance(each, Player)]
        for each in keys:
            if keys.count(each) > 1:
                raise ValueError(f"The site's code names the player {each} twice.")
        object.__setattr__(self, "items", items)

    def get(self, key: str) -> Player | None:
        """The player named `key`, or None."""
        return next((each for each in self.items if each.key == key), None)

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(each.key for each in self.items)
