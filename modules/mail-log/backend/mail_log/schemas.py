"""mail-log's settings and answers (contract §2). An answer says who an email was
for, what kind it was and what became of it, and has no field for what it said."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kernel import Answer, Id, When

State = Literal[
    "waiting", "sent", "delivered", "bounced", "complained", "failed", "skipped", "unset"
]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Days an email stays in the log.
    keep_days: int = Field(default=30, ge=7, le=90)


class MailView(Answer):
    id: Id
    kind: str
    #: What staff call it: "Order receipt".
    label: str
    #: None in the one mail about an account that has been erased.
    address: str | None
    state: State
    #: Why it failed or wasn't sent, in a sentence.
    why: str | None
    tries: int
    asked_at: When
    #: When the mail server took it, or it failed for good.
    ended_at: When | None
    #: When the provider said it was delivered, came back or was marked as spam.
    outcome_at: When | None
    #: Its next try, for one waiting between two.
    next_at: When | None
    #: For one that failed: it can be sent again, the code or link in it has run
    #: out, or its words aren't kept any more.
    again: Literal["yes", "run_out", "gone"] | None


class Mails(Answer):
    items: list[MailView]
    next_cursor: str | None


class MailKind(Answer):
    kind: str
    label: str
    #: Left out of the list, and of every count but `newsletters`, until asked for.
    newsletter: bool


class MailTally(Answer):
    """How many emails went each way, newsletters counted apart from the rest."""

    #: The mail server took them, and none came back.
    sent: int
    #: Failed, or came back.
    not_delivered: int
    #: The site chose not to.
    skipped: int
    #: Went nowhere: the site had no mail set up.
    stopped: int
    newsletters: int


class MailMonth(MailTally):
    #: "2026-12".
    month: str


class MailSummary(Answer):
    #: Whether the site has mail set up now.
    set_up: bool
    #: Today and the six days before it, UTC.
    week: MailTally
    #: In the queue, or between two tries, now.
    waiting: int
    #: Newest first, 13 months at most.
    months: list[MailMonth]
    #: The kinds in the log now, by label.
    kinds: list[MailKind]
    keep_days: int
