"""redirects' bodies and answers (contract §2). It has no settings."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from kernel import Answer, Id, When
from redirects.models import MAX_TO

#: What's typed is checked in words of its own, so these only bound it.
_Typed = Annotated[str, Field(max_length=MAX_TO * 2)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class RedirectSave(_Body):
    #: A path, or a whole address of the old site's.
    old: _Typed
    #: A path on this site, or another site's whole https address.
    to: _Typed
    #: Everything under it goes too.
    under: bool = False
    #: With `under`: what came after the old address is kept.
    rest: bool = False


class RedirectChange(RedirectSave):
    version: int


class Pasted(_Body):
    #: One a line, the old and the new.
    text: Annotated[str, Field(max_length=500_000)]
    #: False reads it and saves nothing.
    save: bool


class Leave(_Body):
    path: _Typed


class RedirectView(Answer):
    id: Id
    old: str
    to: str
    under: bool
    rest: bool
    #: Visits it was used for, and the last.
    used: int
    used_at: When | None
    version: int
    #: `not_used`: the site answers the old address itself. `nowhere`: there's no
    #: page where it goes.
    trouble: Literal["not_used", "nowhere"] | None


class Redirects(Answer):
    items: list[RedirectView]
    next_cursor: str | None


class PastedLine(Answer):
    number: int
    old: str
    to: str
    #: Why it can't be used.
    problem: str | None


class PastedList(Answer):
    lines: list[PastedLine]
    good: int
    saved: int


class MissedView(Answer):
    path: str
    people: int
    searches: int
    first_at: When
    last_at: When


class MissedList(Answer):
    items: list[MissedView]
