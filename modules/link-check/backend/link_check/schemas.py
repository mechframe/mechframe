"""link-check's bodies and answers (contract §2). It has no settings."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from kernel import Answer, Id, When
from link_check.asking import Why

State = Literal["new", "good", "unsure", "broken"]
Kind = Literal["link", "picture", "share"]


class Fine(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    fine: bool


class LinkView(Answer):
    id: Id
    #: A path on this site, or another site's whole address.
    address: str
    inside: bool
    #: `new` hasn't been asked yet. `unsure`: nobody can tell from here.
    state: State
    why: Why | None
    #: What it answered last, if it answered at all.
    status: int | None
    since: When | None
    asked_at: When | None
    #: Somebody said it's fine as it is.
    fine: bool
    #: How many pages it's on; the first one's title, and what it is and says there.
    pages: int
    on: str
    kind: Kind
    says: str


class LinkUse(Answer):
    path: str
    title: str
    owner_name: str
    #: A link, a picture on the page, or the picture the page is shared with.
    kind: Kind
    #: The words a link is under, or a picture's own.
    says: str
    #: Where in the admin the page is written, for one that isn't in the site's code.
    editor: str | None


class LinkOpened(LinkView):
    uses: list[LinkUse]


class LinkChecked(Answer):
    #: None when it's on no page any more.
    link: LinkOpened | None


class Links(Answer):
    items: list[LinkView]
    next_cursor: str | None


class LookedAt(Answer):
    #: When the whole site was last looked at. None before the first time.
    at: When | None
    #: One is waiting or going on now.
    running: bool
    #: Why the newest one didn't finish: the jobs worker isn't told the site's
    #: pages, or something broke.
    failed: Literal["not_served", "error"] | None
    #: Pages, and other sites' addresses, past the ones a look takes.
    pages_over: int
    links_over: int


class Summary(Answer):
    pages: int
    links: int
    broken: int
    unsure: int
    fine: int
    looked: LookedAt
    #: Other sites' addresses still to be asked now.
    waiting: int
