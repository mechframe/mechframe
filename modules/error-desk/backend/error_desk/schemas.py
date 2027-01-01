"""error-desk's bodies and answers (contract §4). It has no settings."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from kernel import Answer, Id, When

FaultState = Literal["open", "fixed", "ignored"]


class FaultMove(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    state: FaultState


class FaultView(Answer):
    id: Id
    state: FaultState
    #: The worst a visitor saw: the whole page failed, a part was missing, or neither.
    saw: Literal["page", "part", "nothing"]
    name: str
    message: str
    #: What failed to draw, as the code calls it.
    part: str
    #: Where it is: a source's name when the site's build has source maps (`mapped`).
    file: str
    line: int | None
    column: int | None
    mapped: bool
    #: The page and the browser it happened on most, and how many others there are. A page is
    #: "" when it isn't known, and "*" where the site has no page.
    page: str
    more_pages: int
    browser: str
    more_browsers: int
    times: int
    first_at: When
    last_at: When
    #: It was marked fixed, and was seen again in a newer build then.
    back_at: When | None


class FaultCounts(Answer):
    open: int
    fixed: int
    ignored: int


class Faults(Answer):
    items: list[FaultView]
    next_cursor: str | None
    counts: FaultCounts


class FaultFrame(Answer):
    file: str
    line: int
    column: int
    #: The site's, MechFrame's or a module's, not a library's.
    own: bool


class FaultTimes(Answer):
    which: str
    times: int


class FaultOpened(FaultView):
    #: The line's own words; "" when the build has no source map.
    code: str
    #: What led there, the place it was raised at first.
    frames: list[FaultFrame]
    pages: list[FaultTimes]
    browsers: list[FaultTimes]
    build: str
    #: All of it in words, for whoever fixes it.
    text: str


class FaultsText(Answer):
    text: str
    #: How many are in it, and how many are open in all.
    count: int
    total: int
