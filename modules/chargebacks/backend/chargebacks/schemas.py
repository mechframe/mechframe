"""chargebacks' bodies and answers (contract §4). It has no settings."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from chargebacks.models import MAX_WORDS
from kernel import Answer, Id, When

#: As payments has it: `inquiry` asks and takes nothing, `open` has the money
#: while the bank decides.
State = Literal["inquiry", "open", "lost", "won", "over"]


class WordsSave(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    words: Annotated[str, Field(max_length=MAX_WORDS, pattern=r"^[^\x00]*$")]
    version: Annotated[int, Field(ge=0)]


class Stage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    #: The words' version the page shows, so what's put in Stripe is what was read.
    version: Annotated[int, Field(ge=0)]


class DisputeRow(Answer):
    id: Id
    #: What the bank took or asks about, as a person reads it: "$49.99".
    money: str
    #: Taken with a test card: nobody's money.
    test: bool
    #: What the buyer told their bank, in a few words.
    says: str
    #: What was bought, or null when no module can say.
    sold: str | None
    state: State
    #: The bank waits for an answer, by `due_by`.
    answerable: bool
    due_by: When | None
    opened_at: When
    closed_at: When | None
    #: What was bought is closed to the buyer.
    held: bool
    #: When the proof was last put in Stripe.
    staged_at: When | None


class Disputes(Answer):
    items: list[DisputeRow]
    next_cursor: str | None


class Part(Answer):
    #: Stripe's name for the field.
    key: str
    label: str
    text: str


class DisputeOpened(DisputeRow):
    #: What the bank is really asking, and what usually answers it.
    means: str
    answers: list[str]
    #: The proof, each part as it goes to Stripe. The owner's words go ahead of the last one.
    parts: list[Part]
    #: What the site hasn't done for this sale. Never put in Stripe.
    gaps: list[str]
    #: Who couldn't be asked: a module's id, or `stripe`.
    failed: list[str]
    #: The sale's own pages in the admin.
    links: list[str]
    words: str
    version: int
    #: Something was put in Stripe, and the words were saved again since.
    changed: bool
    #: When a person opened it again to the buyer.
    let_go_at: When | None
    stripe_url: str


class Telling(Answer):
    """Whether Stripe tells this site about chargebacks."""

    #: The notices it doesn't send; none is good, null when it couldn't be told.
    missing: list[str] | None
    asked_at: When | None
