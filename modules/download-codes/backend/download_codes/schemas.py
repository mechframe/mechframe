"""download-codes' bodies and answers (contract §2)."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from download_codes.models import (
    MAX_FILES,
    MAX_NAME,
    MAX_NOTE,
    MAX_PEOPLE,
    MAX_USES,
)
from kernel import Answer, Id, When

State = Literal["on", "stopped", "ended", "used"]


def _line(most: int, least: int = 0) -> StringConstraints:
    """One line of words: no control characters, so no line breaks, and no NUL."""
    return StringConstraints(
        strip_whitespace=True, min_length=least, max_length=most, pattern=r"^[^\x00-\x1f\x7f]*$"
    )


Typed = Annotated[str, StringConstraints(max_length=60)]
Key = Annotated[str, StringConstraints(max_length=60)]


class _Sent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# --- anyone's ---------------------------------------------------------------------------------


class OpenIn(_Sent):
    code: Typed
    #: What this browser was given the last time it opened a shared code.
    key: Key | None = None


class CodeLinkIn(OpenIn):
    file_id: Annotated[uuid.UUID, Field(strict=False)]


class OpenedFile(Answer):
    file_id: Id
    title: str
    kind: Literal["video", "audio", "image", "document", "archive", "file"]
    bytes: int
    uses: int
    uses_left: int
    #: Staff took it back.
    revoked: bool


class Opened(Answer):
    #: The code as it's printed.
    code: str
    name: str
    note: str
    files: list[OpenedFile]
    #: For a shared code opened for the first time here: what brings this browser back.
    key: str | None
    #: The files are in the account's own Downloads too.
    in_account: bool


class CodeLink(Answer):
    url: str
    expires_at: When
    uses_left: int


# --- staff's ----------------------------------------------------------------------------------


class BatchFields(_Sent):
    name: Annotated[str, _line(MAX_NAME, 1)]
    note: Annotated[str, _line(MAX_NOTE)] = ""
    files: Annotated[
        list[Annotated[uuid.UUID, Field(strict=False)]], Field(min_length=1, max_length=MAX_FILES)
    ]
    uses: Annotated[int, Field(ge=1, le=MAX_USES)]
    ends_at: Annotated[AwareDatetime, Field(strict=False)] | None = None


class BatchNew(BatchFields):
    #: One code for `count` people, or `count` codes for one each.
    shared: bool
    count: Annotated[int, Field(ge=1, le=MAX_PEOPLE)]


class BatchChange(BatchFields):
    version: Annotated[int, Field(ge=1)]
    #: How many people a shared code is for; a code each stays as many as were made.
    count: Annotated[int, Field(ge=1, le=MAX_PEOPLE)] | None = None


class FindIn(_Sent):
    code: Typed


class BatchFile(Answer):
    id: Id
    title: str
    line: str


class BatchView(Answer):
    id: Id
    version: int
    name: str
    note: str
    files: list[BatchFile]
    shared: bool
    uses: int
    ends_at: When | None
    state: State
    #: How many people the codes are for, and how many have opened one.
    count: int
    opened: int
    #: A shared one's code and its link, to put anywhere; none for a code each.
    code: str | None
    link: str | None
    #: Whether there are few enough for the sheet of cards.
    prints: bool
    created_at: When


class Batches(Answer):
    items: list[BatchView]
    next_cursor: str | None


class MadeFile(Answer):
    """A file made for the browser to save. In an answer, not a download of its own, so a
    refusal is words on the page and never a file of them."""

    filename: str
    content_type: str
    base64: str


class FoundCode(Answer):
    code: str
    batch_id: Id
    name: str
    shared: bool
    state: State
    count: int
    opened: int
    #: For a code of one's own that was opened: when, and what's left of each file.
    opened_at: When | None
    files: list[OpenedFile]


class FilePick(Answer):
    id: Id
    title: str
    line: str
    image: str | None
    live: bool


class FilePicks(Answer):
    items: list[FilePick]
    next_cursor: str | None
