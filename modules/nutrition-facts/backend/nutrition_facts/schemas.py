"""nutrition-facts' answers and bodies (`dev plans/contracts/nutrition-facts.md`
§2). A body refuses any field it doesn't name, so nothing here can be sent an
ingredient, an amount of one, a yield or a method."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from kernel import Answer, Id, When, refs
from nutrition_facts.models import (
    MAX_AMOUNT,
    MAX_SERVING,
    MAX_SOURCE_NAME,
    MAX_SOURCE_URL,
    MAX_SOURCES,
)
from nutrition_facts.nutrients import NUTRIENTS, Section

Status = Literal["draft", "published"]
#: Whether the site shows the thing a panel is for: `live`; `hidden`, a draft
#: or its module off; `gone`, deleted.
State = Literal["live", "hidden", "gone"]
#: Where the numbers came from: a lab's analysis, a product's label, a food database.
SourceKind = Literal["lab", "label", "database"]
#: What a panel still needs before it can go live.
Missing = Literal["about", "serving", "source", "calories"]
#: A day, as `date.isoformat()` writes it: 2026-12-29.
Day = Annotated[str, WithJsonSchema({"type": "string", "format": "date"})]

#: A thing's type, as item references name it.
TYPE = f"^{refs.TYPE.pattern}$"
#: The earliest day a source can carry: a mistyped year ends here.
MIN_DAY = date(1990, 1, 1)
#: The decimals an amount may be typed with.
DECIMALS = 3
#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


# --- what the site shows ---------------------------------------------------------------------


class PanelThing(Answer):
    """What a panel is for, as `kernel.refs` names it."""

    type: str
    id: Id


class PanelSource(Answer):
    """Where a panel's numbers came from."""

    kind: SourceKind
    #: The kind in words: "A food database".
    words: str
    name: str
    url: str | None
    #: The day the numbers were taken.
    date: Day | None


class PanelRow(Answer):
    """A nutrient as the panel prints it, rounded by the US label's rules."""

    key: str
    name: str
    #: Ready to print: "12 g", "less than 1 g"; Calories have no unit.
    amount: str
    #: The % Daily Value, a whole number; null for a row with none.
    percent: int | None
    estimated: bool
    #: How far the row is set in: 0, 1 or 2.
    level: int
    #: `main`; `vitamins`, under the thick rule; `below`, outside the label itself.
    section: Section


class LivePanel(Answer):
    """A live panel, as a page draws it."""

    about: PanelThing
    serving: str
    sources: list[PanelSource]
    rows: list[PanelRow]
    #: Whether any row is an estimate, so a page says what the mark means.
    any_estimated: bool


class LivePanels(Answer):
    """The live panels among the things asked for, in the order asked."""

    items: list[LivePanel]


# --- the admin -------------------------------------------------------------------------------


class Nutrient(Answer):
    """A nutrient a panel may hold."""

    key: str
    name: str
    #: What its amount is typed in: "mcg RAE". Empty for Calories.
    unit: str
    level: int
    section: Section
    #: The nutrient it's a part of, which it can't be more than.
    within: str | None
    #: One of the 15 the US label always has.
    usual: bool


class NutrientList(Answer):
    """Every nutrient a panel may hold, in the label's order."""

    items: list[Nutrient]


class PanelAbout(Answer):
    """What a panel is for, and whether the site shows it."""

    type: str
    id: Id
    #: Null once it's gone, or while its module is off.
    title: str | None
    line: str
    state: State
    path: str | None
    #: When its people last put it right; null when its module doesn't say.
    #: Sent back as `seen`.
    changed: When | None


class PanelValue(Answer):
    """An amount exactly as typed: staff's alone."""

    amount: float
    estimated: bool


class PanelSummary(Answer):
    """A panel as the admin's list shows it."""

    id: Id
    about: PanelAbout
    status: Status
    missing: list[Missing]
    #: It's live, and what it's for has changed since someone last said the numbers are right.
    needs_look: bool
    version: int
    updated_at: When


class PanelSummaries(Answer):
    """Every panel, by what it's for."""

    items: list[PanelSummary]


class PanelSourceDraft(Answer):
    """A source as the editor has it, which may not say its kind or its name yet."""

    kind: SourceKind | None
    #: The kind in words; null while there's none.
    words: str | None
    name: str
    url: str | None
    date: Day | None


class AdminPanel(PanelSummary):
    """A panel as its editor shows it."""

    serving: str
    sources: list[PanelSourceDraft]
    #: By nutrient; one that isn't here was never entered.
    values: dict[str, PanelValue]
    #: A source is a food database, so every value is an estimate.
    all_estimated: bool
    #: The rows as visitors would see them.
    rows: list[PanelRow]


class PanelType(Answer):
    """A type of thing a panel may be for: `dishes.version`, "Dish versions"."""

    type: str
    label: str


class PanelChoice(Answer):
    """A thing to add a panel for, drafts too."""

    type: str
    id: Id
    title: str
    line: str
    live: bool
    #: The panel it has already, or null.
    panel: Id | None


class PanelChoices(Answer):
    """The types a panel may be for, and a page of the things of one of them;
    no things while no type is asked for."""

    types: list[PanelType]
    items: list[PanelChoice]
    next_cursor: str | None


# --- bodies ----------------------------------------------------------------------------------


class _Body(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class PanelAboutBody(_Body):
    """The thing a panel is for, as `kernel.refs` names it."""

    type: str = Field(max_length=refs.MAX_TYPE, pattern=TYPE)
    id: str = Field(max_length=36)


class NewPanel(_Body):
    about: PanelAboutBody


class PanelSourceBody(_Body):
    #: A draft may still lack it: it's never guessed, since visitors read it as a fact.
    kind: SourceKind | None = None
    #: "USDA FoodData Central". A draft may still lack it.
    name: str = Field(default="", max_length=MAX_SOURCE_NAME)
    #: An https address.
    url: str | None = Field(default=None, max_length=MAX_SOURCE_URL)
    #: The day the numbers were taken, such as 2026-12-29.
    date: str | None = Field(default=None, max_length=10)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return one_line(value)

    @field_validator("url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = one_line(value)
        try:
            parts = urlsplit(value)
            host, port = parts.hostname, parts.port
        except ValueError:
            host = port = None
            parts = None
        if (
            parts is None
            or parts.scheme != "https"
            or not host
            or parts.username is not None
            or port not in (None, 443)
            or " " in value
        ):
            raise ValueError("An address that starts with https://.")
        return value

    @field_validator("date")
    @classmethod
    def _date(cls, value: str | None) -> str | None:
        if not value:
            return None
        try:
            day = date.fromisoformat(value)
        except ValueError:
            day = None
        if day is None or day.isoformat() != value or day < MIN_DAY:
            raise ValueError("A day, such as 2026-12-29.")
        return value


class PanelValueBody(_Body):
    amount: float = Field(ge=0, le=MAX_AMOUNT, allow_inf_nan=False)
    #: Left out, the value is an estimate.
    estimated: bool = True

    @field_validator("amount")
    @classmethod
    def _amount(cls, value: float) -> float:
        if round(value, DECIMALS) != value:
            raise ValueError(f"Up to {DECIMALS} decimals.")
        return value


class PanelChange(_Body):
    """What a save changes: only the fields it sends, with the `version` it
    read. `sources` and `values` are sent whole. A live panel's save also sends
    `seen`, the thing's `changed` as the editor showed it."""

    version: int = Field(ge=1)
    serving: str | None = Field(default=None, max_length=MAX_SERVING)
    sources: list[PanelSourceBody] | None = Field(default=None, max_length=MAX_SOURCES)
    #: By nutrient, as `GET /admin/nutrients` names them. One left out isn't on the panel.
    values: dict[str, PanelValueBody] | None = Field(default=None, max_length=len(NUTRIENTS))
    seen: str | None = Field(default=None, max_length=40)

    @field_validator("serving")
    @classmethod
    def _serving(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)


class PanelSeen(_Body):
    """What the person read before saying the numbers are right: the panel's
    `version`, and the thing's `changed` (null when its module doesn't say)."""

    version: int = Field(ge=1)
    seen: str | None = Field(default=None, max_length=40)
