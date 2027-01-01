"""site-watch's bodies and answers (contract §4). It has no settings."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kernel import Answer, Id, When
from site_watch.models import MAX_NAME

Kind = Literal["page", "files", "form", "certificate", "domain"]
#: `unsure`: nobody can tell from here. `soon`: it works, and runs out soon. `nothing`:
#: there's nothing to look at just now, such as the checkout of a shop that's closed.
State = Literal["new", "good", "unsure", "soon", "broken", "nothing"]


class SiteToWatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    #: As a person types it: `example.com` will do.
    address: str = Field(min_length=1, max_length=2000)


class WatchedSiteSave(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=MAX_NAME,
            pattern=r"^[^\x00-\x1f\x7f-\x9f\u2028\u2029]*$",
        ),
    ]
    #: The pages opened beside the home page, as paths or whole addresses.
    paths: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=100)
    on: bool
    #: The one that was opened, so nobody's change is lost.
    version: int = Field(ge=1)


class SiteWatched(Answer):
    """A site just added."""

    id: Id


class WatchedSite(Answer):
    id: Id
    name: str
    address: str
    on: bool
    #: How its worst thing stands, or `off`.
    state: Literal["new", "good", "unsure", "soon", "broken", "off"]
    #: What's wrong, in a sentence.
    says: str | None
    #: How many things are wrong, of how many that are looked at.
    wrong: int
    things: int
    looked_at: When | None
    #: A look is waiting or going on now.
    looking: bool
    #: It should have been looked at by now: the jobs worker may be down.
    late: bool
    #: Nothing at all answered from here the last time, so nothing is said of it.
    unreached: bool
    #: It's this very site, which can't say that it's down itself.
    own: bool


class WatchedSites(Answer):
    items: list[WatchedSite]
    #: The most there can be.
    most: int


class WatchedThing(Answer):
    """One thing looked at on a site."""

    id: Id
    kind: Kind
    #: A page's path, or a form's own key.
    key: str
    #: What a person calls it.
    name: str
    #: A page's own title.
    title: str
    state: State
    says: str | None
    #: What puts it right.
    fix: str | None
    since: When | None
    checked_at: When | None
    took_ms: int | None
    #: When a certificate or a domain runs out.
    until: When | None
    #: The last look said otherwise than before: it's looked at again in a minute.
    again: bool


class WatchedTrouble(Answer):
    """Something that broke."""

    id: Id
    says: str
    began_at: When
    #: None while it's still broken.
    ended_at: When | None
    #: So far, or all told: "2 hours and 10 minutes".
    lasted: str


class WatchedSiteOpened(WatchedSite):
    version: int
    paths: list[str]
    most_paths: int
    checks: list[WatchedThing]
    #: The last 90 days', the ones still broken first, then the newest.
    troubles: list[WatchedTrouble]
    #: How much of the time since `up_since` its home page opened, in percent. None in
    #: the first hour.
    up: float | None
    up_since: When
    #: Whether its forms can be tried. None until it's been asked.
    has_forms: bool | None
