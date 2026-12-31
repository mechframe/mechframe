"""snag-list's bodies and answers (contract §2). It has no settings."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kernel import Answer, Id, When
from snag_list.models import MAX_PATH, MAX_SELECTOR, MAX_THEME, MAX_WORDS

State = Literal["fix", "check", "done"]

#: What kind of thing was picked; `page` is the whole of it.
Thing = Literal[
    "page",
    "heading",
    "text",
    "link",
    "button",
    "picture",
    "video",
    "player",
    "field",
    "list",
    "table",
    "menu",
    "header",
    "footer",
    "part",
]

_Words = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_WORDS)
]
#: A page of this site as a browser writes it: no other host, and nothing after a `#`.
_Path = Annotated[
    str,
    StringConstraints(pattern=r"^/([^/\\\s?#\x00-\x1f][^\\\s?#\x00-\x1f]*)?$", max_length=MAX_PATH),
]
_Query = Annotated[str, StringConstraints(pattern=r"^(\?[^\s#\x00-\x1f]*)?$", max_length=MAX_PATH)]
_Selector = Annotated[str, StringConstraints(pattern=r"^[^\x00-\x1f]+$", max_length=MAX_SELECTOR)]
_Theme = Annotated[str, StringConstraints(pattern=r"^[\w-]*$", max_length=MAX_THEME)]
_Fraction = Annotated[float, Field(ge=0, le=1)]
_Pixels = Annotated[int, Field(ge=1, le=20_000)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SnagNew(_Body):
    words: _Words
    path: _Path
    query: _Query = ""
    #: The page's title and the thing's own words, cut to what's kept.
    title: Annotated[str, Field(max_length=1000)] = ""
    #: None for the whole page.
    selector: _Selector | None = None
    thing: Thing
    says: Annotated[str, Field(max_length=1000)] = ""
    #: Where in the thing the click landed, across and down.
    at_x: _Fraction | None = None
    at_y: _Fraction | None = None
    #: The window it was seen in, and the theme that showed.
    width: _Pixels
    height: _Pixels
    theme: _Theme = ""


class SnagChange(_Body):
    words: _Words
    state: State
    version: int


class SnagView(Answer):
    id: Id
    state: State
    words: str
    path: str
    query: str
    title: str
    selector: str | None
    thing: Thing
    says: str
    at_x: float | None
    at_y: float | None
    width: int
    height: int
    theme: str
    #: The browser in words: "Safari on iPhone".
    device: str
    #: Who said it; none once their account is gone, or has no name.
    by: str | None
    made_at: When
    moved_at: When
    version: int


class SnagCounts(Answer):
    fix: int
    check: int
    done: int


class Snags(Answer):
    items: list[SnagView]
    next_cursor: str | None
    counts: SnagCounts


class Here(Answer):
    #: A page's own that aren't done, the oldest first.
    items: list[SnagView]


class AsText(Answer):
    #: What's to fix, to hand to whoever fixes it.
    text: str
    #: How many are in it, and how many are to fix in all.
    count: int
    total: int
