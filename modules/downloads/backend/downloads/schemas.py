"""downloads' settings, bodies and answers (`dev plans/contracts/marketplace.md`
§2 C, decision 0088).

`Settings` are the board's Rules: how many downloads a purchase gets, how
long a link works, whether guests get their links by email, and whether
members also find them in their account. Downloads' own page saves them
(`PUT /admin/rules`), and so may the kernel's Settings form.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from downloads.models import MAX_TITLE
from kernel import Answer, Id, When

#: SPEC's longest signed link: 6 hours.
MAX_LINK_MINUTES = 360
MAX_PER_PURCHASE = 100
#: The most uses "Allow more" adds at once.
MAX_MORE = 100
#: The longest key: `secrets.token_urlsafe(24)` is 32 characters.
KEY_PATTERN = r"^[A-Za-z0-9_-]{20,64}$"


class Settings(BaseModel):
    """The board's Rules."""

    model_config = ConfigDict(extra="forbid")

    per_purchase: int = Field(default=5, ge=1, le=MAX_PER_PURCHASE)
    link_minutes: int = Field(default=5, ge=1, le=MAX_LINK_MINUTES)
    email_guests: bool = True
    in_account: bool = True


class _Body(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


# --- what's sent ---------------------------------------------------------------------------


class UploadStart(_Body):
    """What the browser read of a file before it sends it."""

    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=1)


class NewFile(_Body):
    upload_id: str = Field(min_length=36, max_length=36)
    title: str = Field(min_length=1, max_length=MAX_TITLE)


class FileChange(_Body):
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=MAX_TITLE)


class MoreIn(_Body):
    uses: int = Field(ge=1, le=MAX_MORE)


class RulesIn(_Body):
    """A save of the Rules, read at `version`: only the fields that changed."""

    version: int = Field(ge=0)
    changes: dict[str, int | bool] = Field(max_length=4)


# --- answers -------------------------------------------------------------------------------


class UploadParts(Answer):
    """How a big file goes: `count` parts of `size` bytes, the last what's left."""

    size: int
    count: int


class UploadTicket(Answer):
    """One PUT straight to the bucket: `url` with `headers`, before `expires_at`.
    A file over 16 MiB goes in `parts` instead, each on a link of its own, and
    has no `url` (decision 0115)."""

    id: Id
    url: str | None
    headers: dict[str, str]
    expires_at: When
    parts: UploadParts | None


class UploadPartNumbers(BaseModel):
    """The parts a browser is about to send, or send again."""

    model_config = ConfigDict(strict=True, extra="forbid")

    numbers: list[int] = Field(min_length=1, max_length=8)


class UploadPartLink(Answer):
    """Where one part is PUT, with no headers of its own. The link takes that
    part alone, at its exact length."""

    number: int
    url: str


class UploadPartLinks(Answer):
    links: list[UploadPartLink]


class FileUse(Answer):
    """Where another module places a file: "Sold as Night Drive (video)"."""

    label: str
    link: str


class AdminFile(Answer):
    id: Id
    #: Sent back with a change, so two people's changes never cross.
    version: int
    title: str
    filename: str
    content_type: str
    bytes: int
    created_at: When
    #: Where other modules place it: shop's products that sell it.
    uses: list[FileUse]
    #: How many grants it has, revoked ones too.
    grants: int


class AdminFiles(Answer):
    items: list[AdminFile]
    next_cursor: str | None


class FileRef(Answer):
    id: Id
    title: str


class AdminGrant(Answer):
    id: Id
    file: FileRef
    #: The buyer's name, else their account's, else their address.
    customer: str
    email: str | None
    #: A member's (an account's) or a guest's, by email.
    member: bool
    order_number: int | None
    uses: int
    uses_left: int
    revoked: bool
    #: The buyer's bank has the payment back: it doesn't download meanwhile.
    held: bool
    #: It's held, and the bank decided: the money is the buyer's.
    lost: bool
    bought_at: When
    used_at: When | None


class AdminGrants(Answer):
    items: list[AdminGrant]
    next_cursor: str | None


class Resent(Answer):
    #: How many grants' links were sent; 0 when there was no address to send them to.
    sent: int


class Rules(Answer):
    version: int
    per_purchase: int
    link_minutes: int
    email_guests: bool
    in_account: bool


class DownloadLink(Answer):
    """A link to download the file, which works until `expires_at`."""

    url: str
    expires_at: When
    #: Uses left on the grant it spent, or None when it spent none (staff, an owner).
    uses_left: int | None


Kind = Literal["video", "audio", "image", "document", "archive", "file"]


class MyDownload(Answer):
    """One file someone bought, as their account's Downloads draws it."""

    file_id: Id
    title: str
    kind: Kind
    bytes: int
    bought_at: When
    order_number: int | None
    uses: int
    uses_left: int
    #: The buyer's bank has the payment: it doesn't download. While `lost` is false
    #: it waits for the bank to decide.
    held: bool
    #: It's held, and the bank gave the buyer the money back: nothing is waited for.
    lost: bool


class MyDownloads(Answer):
    #: False when the site keeps downloads out of accounts (the emailed links only).
    in_account: bool
    items: list[MyDownload]


class KeyView(Answer):
    """The file an emailed key opens, as its page draws it."""

    title: str
    kind: Kind
    bytes: int
    bought_at: When
    order_number: int | None
    uses: int
    uses_left: int
    #: The purchase was refunded or revoked: the key no longer downloads.
    revoked: bool
    #: The buyer's bank has the payment: it doesn't download. While `lost` is false
    #: it waits for the bank to decide.
    held: bool
    #: It's held, and the bank gave the buyer the money back: nothing is waited for.
    lost: bool
