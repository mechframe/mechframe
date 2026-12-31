"""review-requests' settings, bodies and answers
(`dev plans/contracts/review-requests.md` §3).

`Settings` is the section `review-requests`, edited in Settings under Review
requests. `on` isn't: it's in `OWN_ROUTE`, so only the module's own route saves
it, for whoever holds `review-requests.sending.switch`.
"""

from __future__ import annotations

import string
import unicodedata
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    WithJsonSchema,
    field_validator,
)

from kernel import Answer, Id, When, email
from review_requests.models import MAX_ABOUT, MAX_EMAIL, MAX_NAME

State = Literal["waiting", "held", "asked", "reviewed", "stopped"]
#: The page's two lists of requests.
Tab = Literal["to-ask", "asked"]
Why = Literal["asked", "staff", "bounced", "complained"]
#: What stands between the switch and an email.
Missing = Literal["link", "postal_address", "mail"]
#: A day, as `date.isoformat()` writes it: 2026-12-29.
Day = Annotated[str, WithJsonSchema({"type": "string", "format": "date"})]

MAX_LINK = 500
MAX_PLACE = 40
MAX_SUBJECT = 120
MAX_MESSAGE = 2000
MAX_ADDRESS = 300
MAX_TOKEN = 200

DEFAULT_SUBJECT = "How did it go?"
DEFAULT_MESSAGE = (
    "Hi ${name},\n\n"
    "Thank you for choosing ${site_name}. Would you leave us a review? A sentence or two about "
    "how it went is plenty, good or bad. It helps the next person decide, and it helps us do "
    "better."
)
#: What an owner's own words may have filled in.
FILLED = frozenset({"name", "site_name"})

_REFUSED = frozenset({"Cc", "Zl", "Zp"})


def one_line(value: str) -> str:
    """The text trimmed, refused with a line break or a control character in it,
    by the kernel mailer's own rule, so what's saved is what it sends."""
    if any(unicodedata.category(each) in _REFUSED for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def _lines(value: str) -> str:
    """Lines kept, each trimmed at its end; any other control character refused."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    if any(unicodedata.category(each) in _REFUSED and each not in "\n\t" for each in value):
        raise ValueError("Words, with no control characters.")
    return "\n".join(line.rstrip() for line in value.split("\n")).strip()


def _filled(value: str) -> str:
    template = string.Template(value)
    if not template.is_valid():
        raise ValueError("Write $$ for a dollar sign.")
    if set(template.get_identifiers()) - FILLED:
        raise ValueError("Only ${name} and ${site_name} are filled in.")
    return value


def _link(value: str) -> str:
    value = one_line(value)
    if not value:
        return value
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").rstrip(".")
        named = parts.scheme == "https" and "." in host and parts.username is None
    except ValueError:
        named, host = False, ""
    if not named or any(each.isspace() or each in '<>"\\' for each in value):
        raise ValueError("Paste the whole link, starting with https://")
    if "yelp" in host.lower().split("."):
        raise ValueError(
            "Yelp asks businesses not to ask for reviews, and marks down the ones that do. "
            "Use another place."
        )
    return value


class Settings(BaseModel):
    model_config = ConfigDict(strict=True)

    #: Whether anything is sent. Off on every site until its owner switches it on.
    on: bool = False
    #: Where a review is written: the link Google gives a business to share.
    google_link: str = Field(default="", max_length=MAX_LINK)
    #: One other place, and what its button calls it.
    other_name: str = Field(default="", max_length=MAX_PLACE)
    other_link: str = Field(default="", max_length=MAX_LINK)
    subject: str = Field(default=DEFAULT_SUBJECT, max_length=MAX_SUBJECT)
    message: str = Field(default=DEFAULT_MESSAGE, max_length=MAX_MESSAGE)
    #: Under every email (a P.O. box will do). Nothing sends without it.
    postal_address: str = Field(default="", max_length=MAX_ADDRESS)
    #: Days between the work and the email.
    wait_days: int = Field(default=3, ge=0, le=60)
    #: The hour each day's emails start going, in UTC.
    send_hour: int = Field(default=15, ge=0, le=23)
    remind: bool = False
    #: Days between the email and its one reminder.
    remind_days: int = Field(default=7, ge=3, le=30)
    #: The most emails in any 24 hours.
    per_day: int = Field(default=50, ge=1, le=500)

    @field_validator("google_link", "other_link")
    @classmethod
    def _links(cls, value: str) -> str:
        return _link(value)

    @field_validator("other_name")
    @classmethod
    def _place(cls, value: str) -> str:
        return one_line(value)

    @field_validator("subject")
    @classmethod
    def _subject(cls, value: str) -> str:
        value = _filled(one_line(value))
        if not value:
            raise ValueError("Write a subject.")
        return value

    @field_validator("message")
    @classmethod
    def _message(cls, value: str) -> str:
        value = _filled(_lines(value))
        if not value:
            raise ValueError("Write a few words.")
        return value

    @field_validator("postal_address")
    @classmethod
    def _address(cls, value: str) -> str:
        return "\n".join(line.strip() for line in _lines(value).split("\n") if line.strip())


#: Saved by the module's own route only (decision 0086): the Settings form can't start it.
OWN_ROUTE = {"on": "Switch it on or off on the Review requests page."}


# --- the admin's bodies ----------------------------------------------------------------------


def _address(value: str) -> str:
    value = value.strip()
    if not email.is_address(value):
        raise ValueError("Enter one email address, like name@example.com.")
    if len(value.lower()) > MAX_EMAIL:
        raise ValueError("That address is too long.")
    return value


def _day(value: Any) -> Any:
    """A day as JSON writes one, 2026-12-29: strict takes a `date` alone."""
    if not isinstance(value, str):
        return value
    try:
        found = date.fromisoformat(value)
    except ValueError:
        found = None
    if found is None or found.isoformat() != value:
        raise ValueError("A day, like 2026-12-29.")
    return found


#: A day in a body.
DoneOn = Annotated[date, BeforeValidator(_day)]


def _name(value: str) -> str:
    value = one_line(value)
    if not value:
        raise ValueError("Enter their name.")
    return value


class NewReviewRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(max_length=MAX_NAME)
    email: str = Field(max_length=MAX_EMAIL + 64)
    about: str = Field(default="", max_length=MAX_ABOUT)
    done_on: DoneOn

    _named = field_validator("name")(_name)
    _addressed = field_validator("email")(_address)
    _about = field_validator("about")(one_line)


class ReviewRequestChange(BaseModel):
    """The fields sent are the ones saved; `version` is the one they were read at."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
    name: str | None = Field(default=None, max_length=MAX_NAME)
    email: str | None = Field(default=None, max_length=MAX_EMAIL + 64)
    about: str | None = Field(default=None, max_length=MAX_ABOUT)
    done_on: DoneOn | None = None

    @field_validator("name")
    @classmethod
    def _named(cls, value: str | None) -> str | None:
        return None if value is None else _name(value)

    @field_validator("email")
    @classmethod
    def _addressed(cls, value: str | None) -> str | None:
        return None if value is None else _address(value)

    @field_validator("about")
    @classmethod
    def _about(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)


class ReviewSwitch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    on: bool


class ReviewSeen(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    reviewed: bool


class NewStopped(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    email: str = Field(max_length=MAX_EMAIL + 64)

    _addressed = field_validator("email")(_address)


# --- the answers -----------------------------------------------------------------------------


class ReviewRequestItem(Answer):
    """A customer to ask, or asked."""

    id: Id
    version: int
    name: str
    email: str
    about: str
    done_on: Day
    state: State
    #: The day it goes by itself, for one that's waiting.
    due_on: Day
    asked_at: When | None
    remind_on: Day | None
    reminded_at: When | None
    #: Why the last email didn't arrive, in words; null when it did, or nobody knows yet.
    problem: str | None
    #: Who added it: null for staff, or the module's name.
    from_module: str | None


class ReviewRequestList(Answer):
    items: list[ReviewRequestItem]
    next_cursor: str | None


class StoppedAddress(Answer):
    id: Id
    email: str
    why: Why
    since: When


class StoppedList(Answer):
    items: list[StoppedAddress]
    next_cursor: str | None


class ReviewCounts(Answer):
    waiting: int
    #: Their day passed while nothing could go: staff decide.
    held: int
    #: Waiting still, though their day has passed: switching on holds these.
    passed: int
    asked: int
    reviewed: int
    stopped: int


class ReviewPlace(Answer):
    name: str
    url: str


class ReviewEmail(Answer):
    """The email as a made-up customer would get it."""

    subject: str
    paragraphs: list[str]
    about: str
    places: list[ReviewPlace]
    footer: list[str]


class ReviewOverview(Answer):
    on: bool
    missing: list[Missing]
    counts: ReviewCounts
    wait_days: int
    remind: bool
    remind_days: int
    email: ReviewEmail


class ReviewsHeld(Answer):
    """How many held requests wait for the next rounds now."""

    asking: int


class ReviewTestSent(Answer):
    to: str


class StopLink(Answer):
    #: The address, partly hidden: anyone holding the link can read this.
    email_hint: str
    stopped: bool
