"""licensing's settings, bodies and answers (`dev plans/contracts/licensing.md` §2,
decision 0118). No tier, agreement or answer has a cap on use: the owner's
licenses have none, so there's no field for one."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from kernel import Answer, Id, When
from kernel.bot import BotProof
from licensing import terms
from licensing.models import (
    MAX_AMOUNT,
    MAX_BPM,
    MAX_EMAIL,
    MAX_KEY,
    MAX_MESSAGE,
    MAX_NAME,
    MAX_SLUG,
    MAX_TEXT,
    MAX_TITLE,
    MIN_BPM,
    SLUG_PATTERN,
)

Format = Literal["wav", "stems", "mp3"]
AnyFile = Literal["preview", "wav", "stems", "mp3"]
Held = Literal["wav", "stems", "mp3", "agreement"]
Use = Literal["film", "tv", "ad", "game", "other"]
RequestStatus = Literal["new", "answered", "closed"]
WorkState = Literal["draft", "scheduled", "for_sale", "sold_exclusive", "withdrawn"]

CHECKOUT_KEY = r"^[A-Za-z0-9_-]{20,64}$"
KEY_NAME = r"^[a-z][a-z0-9_-]{0,39}$"
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=MAX_SLUG)]
Term = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=80)]
KeyName = Annotated[str, StringConstraints(pattern=KEY_NAME)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_NAME)]
Amount = Annotated[int, Field(ge=1, le=MAX_AMOUNT)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The credit every agreement prints. Empty: "Produced by" and the beat's makers.
    credit_line: str = Field(default="", max_length=MAX_NAME)

    @field_validator("credit_line")
    @classmethod
    def _printable(cls, value: str) -> str:
        value = value.strip()
        if not terms.one_line(value):
            raise ValueError("Keep it on one line.")
        if missing := terms.undrawable(value):
            raise ValueError(f"The agreement can't print {missing}. Write it another way.")
        return value


class _Body(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @field_validator("*")
    @classmethod
    def _no_nul(cls, value: Any) -> Any:
        """Postgres can't hold a NUL; refused here, it's a 422, not a 500."""
        for each in value if isinstance(value, list) else [value]:
            if isinstance(each, str) and chr(0) in each:
                raise ValueError("Text can't hold a NUL character.")
        return value


# --- what's sent ---------------------------------------------------------------------------


class AgreementIn(_Body):
    tier: KeyName
    legal_name: Name
    artist_name: Name


class BeatCheckoutIn(AgreementIn):
    email: str = Field(min_length=3, max_length=MAX_EMAIL)
    #: The hash of the agreement that was read.
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    accepted: Literal[True]


class BeatCheckoutEnd(_Body):
    key: str = Field(pattern=CHECKOUT_KEY)


class RequestIn(_Body):
    work: Slug
    name: Name
    email: str = Field(min_length=3, max_length=MAX_EMAIL)
    company: Line = ""
    use: Use
    project: Line = ""
    budget: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_MESSAGE)] = ""
    bot: BotProof | None = None


class SplitIn(_Body):
    name: Name
    share: int = Field(ge=1, le=100)


class _WorkFields(_Body):
    slug: Slug | None = None
    bpm: int | None = Field(default=None, ge=MIN_BPM, le=MAX_BPM)
    key: Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_KEY)] | None = None
    cover: str | None = Field(default=None, min_length=36, max_length=36)
    genre: Term | None = None
    moods: list[Term] | None = Field(default=None, max_length=10)
    #: The beat's makers and their shares of its half, adding up to 100.
    splits: list[SplitIn] | None = Field(default=None, max_length=20)
    #: This beat's own price by license, in cents.
    prices: dict[KeyName, Amount] | None = Field(default=None, max_length=20)


class NewWork(_WorkFields):
    title: str = Field(min_length=1, max_length=MAX_TITLE)


class WorkChange(_WorkFields):
    """The fields that change, from the version read."""

    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE)


class PublishIn(_Body):
    #: Now, or a time with its zone.
    at: str | None = Field(default=None, max_length=40)


class BeatUploadStart(_Body):
    format: AnyFile
    filename: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=1)


class BeatUploadNumbers(_Body):
    numbers: list[int] = Field(min_length=1, max_length=8)


class FileIn(_Body):
    format: AnyFile
    upload_id: str = Field(min_length=36, max_length=36)


class TierIn(_Body):
    """A license's next version. `version` is the one read; 0 makes a new license."""

    version: int = Field(ge=0)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    price: Amount
    per_work: bool = False
    files: list[Format] = Field(min_length=1, max_length=3)
    exclusive: bool = False
    buyer_share: int = Field(default=50, ge=0, le=100)
    template: KeyName
    position: int = Field(default=0, ge=0, le=100)


class TemplateIn(_Body):
    version: int = Field(ge=0)
    body: str = Field(min_length=1, max_length=MAX_TEXT)


class RequestChange(_Body):
    status: RequestStatus


# --- the public's answers ------------------------------------------------------------------


class Picture(Answer):
    url: str
    srcset: str
    width: int
    height: int
    alt: str | None


class BeatTerm(Answer):
    slug: str
    label: str


class BeatOffer(Answer):
    """A license as this beat sells it; `available` false when it can't be bought
    now. `testable` is true when all that's in the way is that the store isn't
    open: payments still takes staff's own test order then."""

    key: str
    name: str
    #: In cents; None while a beat hasn't set a price it has to set.
    price: int | None
    files: list[Format]
    exclusive: bool
    available: bool
    testable: bool


class Beat(Answer):
    slug: str
    title: str
    bpm: int | None
    key: str | None
    genre: BeatTerm | None
    moods: list[BeatTerm]
    producers: list[str]
    cover: Picture | None
    #: The tagged preview's address.
    preview: str | None
    currency: str
    #: Someone is paying for its exclusive license: nothing is sold meanwhile.
    held: bool
    tiers: list[BeatOffer]


class BeatPage(Answer):
    items: list[Beat]
    next_cursor: str | None


class BeatFilters(Answer):
    """What the beats for sale can be found by: each is one a beat has."""

    genres: list[BeatTerm]
    moods: list[BeatTerm]
    keys: list[str]
    bpm_min: int | None
    bpm_max: int | None


class Agreement(Answer):
    """The words a buyer accepts, and the price they were written with."""

    text: str
    hash: str
    price: int
    currency: str


class BeatCheckoutStarted(Answer):
    url: str


class RequestReceived(Answer):
    received: bool


class LicenseCheck(Answer):
    """All that anyone may know of a license."""

    license_id: str
    beat: str
    tier: str
    artist_name: str | None
    issued_at: When
    #: `test` for one paid with a test card, `revoked` for one that gives no rights
    #: any more: refunded, ended, or its payment given back by the buyer's bank.
    status: Literal["active", "revoked", "test"]
    #: The buyer's bank is looking into the payment: it gives no rights meanwhile.
    held: bool


class MyLicense(Answer):
    id: Id
    license_id: str
    beat: str
    tier: str
    exclusive: bool
    issued_at: When
    status: Literal["active", "revoked"]
    #: The buyer's bank has the payment: it gives no files. While `lost` is false
    #: it waits for the bank to decide.
    held: bool
    #: It's held, and the bank gave the buyer the money back: nothing is waited for.
    lost: bool
    #: What it opens: nothing once it's ended, or while it's held.
    files: list[Held]


class MyLicenses(Answer):
    items: list[MyLicense]
    next_cursor: str | None


class FileLink(Answer):
    url: str
    expires_at: When


# --- the admin's answers -------------------------------------------------------------------


class SplitShown(Answer):
    name: str
    share: int


class FileShown(Answer):
    format: AnyFile
    filename: str
    bytes: int
    added_at: When


class AdminBeat(Answer):
    id: Id
    version: int
    slug: str
    title: str
    bpm: int | None
    key: str | None
    genre: BeatTerm | None
    moods: list[BeatTerm]
    cover_id: Id | None
    cover: Picture | None
    preview: str | None
    splits: list[SplitShown]
    prices: dict[str, int]
    files: list[FileShown]
    tiers: list[BeatOffer]
    currency: str
    state: WorkState
    publish_at: When | None
    held_until: When | None
    #: What it needs before it can be published: `preview`, `splits`.
    missing: list[str]
    sold: int
    updated_at: When


class AdminBeats(Answer):
    items: list[AdminBeat]
    next_cursor: str | None


class BeatUploadParts(Answer):
    size: int
    count: int


class BeatUploadTicket(Answer):
    """One PUT straight to the bucket, or the `parts` a big file goes in (decision 0115)."""

    id: Id
    url: str | None
    headers: dict[str, str]
    expires_at: When
    parts: BeatUploadParts | None


class BeatUploadLink(Answer):
    number: int
    url: str


class BeatUploadLinks(Answer):
    links: list[BeatUploadLink]


class StoreTier(Answer):
    """A license every beat is sold under now."""

    key: str
    name: str
    price: int
    per_work: bool
    exclusive: bool
    files: list[Format]


class Store(Answer):
    """What's in the way of a sale, for whoever adds beats."""

    #: The beats' public address.
    path: str
    connected: bool
    open: bool
    currency: str
    #: The name agreements print for the seller; empty when payments has none.
    seller: str
    #: What in that name an agreement can't print; empty when it all prints.
    unprintable: str
    #: The agreements a license on sale needs that aren't in use yet.
    unfinished: list[str]
    tiers: list[StoreTier]


class AdminTier(Answer):
    key: str
    version: int
    name: str
    price: int
    per_work: bool
    files: list[Format]
    exclusive: bool
    buyer_share: int
    template: str
    position: int
    active: bool


class AdminTiers(Answer):
    items: list[AdminTier]


class AdminTemplate(Answer):
    key: str
    version: int
    body: str
    active: bool
    #: A lawyer still has words to write in it, so it can't be made active.
    unfinished: bool
    created_at: When


class TemplateField(Answer):
    name: str
    what: str


class AdminTemplates(Answer):
    items: list[AdminTemplate]
    fields: list[TemplateField]


class AdminLicense(Answer):
    id: Id
    license_id: str
    work_id: Id
    beat: str
    tier: str
    exclusive: bool
    price: int
    currency: str
    legal_name: str | None
    artist_name: str | None
    email: str | None
    status: Literal["active", "revoked"]
    #: Since when the buyer's bank has had the payment back; null when it hasn't.
    held_at: When | None
    #: It's held, and the bank decided: the money is the buyer's.
    lost: bool
    #: What it opens; nothing once it's ended. Staff open them while it's held.
    files: list[Held]
    test: bool
    hash: str
    issued_at: When
    revoked_at: When | None


class AdminLicenses(Answer):
    items: list[AdminLicense]
    next_cursor: str | None


class LicenseResent(Answer):
    sent: bool


class RefundStarted(Answer):
    started: bool


class AdminRequest(Answer):
    id: Id
    work_id: Id | None
    beat: str
    name: str
    email: str
    company: str
    use: Use
    project: str
    budget: str
    message: str
    status: RequestStatus
    held: str | None
    created_at: When


class AdminRequests(Answer):
    items: list[AdminRequest]
    next_cursor: str | None
    #: How many are new, in any view, those held as spam aside.
    waiting: int
