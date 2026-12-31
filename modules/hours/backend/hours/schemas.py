"""hours' settings, bodies and answers (contract §2 and §4)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from hours.when import DAYS, Hours, Kind, meets_next, read
from kernel import Answer, Id, When

Clock = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
#: What schema.org calls each kind of place: `LocalBusiness` and the ones under it.
PlaceKind = Literal[
    "LocalBusiness",
    "ArtGallery",
    "AutoRepair",
    "Bakery",
    "BarOrPub",
    "BeautySalon",
    "BookStore",
    "CafeOrCoffeeShop",
    "ClothingStore",
    "DaySpa",
    "Florist",
    "FoodEstablishment",
    "HairSalon",
    "HealthClub",
    "MusicStore",
    "NightClub",
    "Restaurant",
    "Store",
    "TattooParlor",
]


def _line(most: int) -> StringConstraints:
    """One line of words: no control characters, so no line breaks, and no NUL."""
    return StringConstraints(strip_whitespace=True, max_length=most, pattern=r"^[^\x00-\x1f\x7f]*$")


class Stretch(BaseModel):
    """From one time to another, past midnight when it closes no later than it opens;
    00:00 to 00:00 is the whole day."""

    model_config = ConfigDict(extra="forbid")

    opens: Clock
    closes: Clock


DayHours = Annotated[list[Stretch], Field(max_length=5)]
#: Monday first; empty while nobody has said.
Week = Annotated[list[DayHours], Field(max_length=7)]


def hours_of(day: Sequence[Stretch]) -> Hours:
    return read([(each.opens, each.closes) for each in day])


def wrong_with(week: Sequence[Sequence[Stretch]]) -> dict[int, str]:
    """What's wrong with each day of a week, by its number, in words."""
    found: dict[int, str] = {}
    days: dict[int, Hours] = {}
    for number, day in enumerate(week):
        try:
            days[number] = hours_of(day)
        except ValueError as error:
            found[number] = str(error)
    for number, day_hours in days.items():
        after = (number + 1) % 7
        if meets_next(day_hours, days.get(after, ())):
            found[number] = f"These run on into {DAYS[after]}'s hours."
    return found


def zone_of(name: str) -> ZoneInfo | None:
    """The time zone by its name, `America/New_York`, or None for no such one."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: PlaceKind = "LocalBusiness"
    #: Blank is the site's own name.
    name: Annotated[str, _line(120)] = ""
    street: Annotated[str, _line(200)] = ""
    city: Annotated[str, _line(100)] = ""
    region: Annotated[str, _line(100)] = ""
    postal_code: Annotated[str, _line(20)] = ""
    #: Two letters, as search engines take it.
    country: Annotated[str, StringConstraints(pattern=r"^([A-Z]{2})?$")] = "US"
    phone: Annotated[str, _line(40)] = ""


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The place's own time zone, by its IANA name.
    zone: str = ""
    week: Week = []
    place: Place = Place()
    #: Whether US holidays are asked about.
    holidays: bool = True

    @field_validator("zone")
    @classmethod
    def _zone(cls, value: str) -> str:
        if value and zone_of(value) is None:
            raise ValueError("There's no such time zone.")
        return value

    @field_validator("week")
    @classmethod
    def _week(cls, value: Week) -> Week:
        if len(value) not in (0, 7):
            raise ValueError("A week has seven days.")
        for number, wrong in wrong_with(value).items():
            raise ValueError(f"{DAYS[number]}: {wrong}")
        return value


_ON_HOURS = "Change it on Hours."
#: Saved by hours' own route alone: the page there shows a week as a week.
OWN_ROUTE = {"zone": _ON_HOURS, "week": _ON_HOURS, "place": _ON_HOURS, "holidays": _ON_HOURS}


# --- what's sent ------------------------------------------------------------------------------


class HoursSave(BaseModel):
    """What changed: a part left out stays as it is."""

    model_config = ConfigDict(extra="forbid", strict=True)

    #: The version the page was read at.
    version: Annotated[int, Field(ge=0)]
    zone: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    week: Annotated[list[DayHours], Field(min_length=7, max_length=7)] | None = None
    place: Place | None = None
    holidays: bool | None = None


class TodaySave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The day the page showed, so a press at midnight can't close the wrong one.
    on: date
    closed: bool
    note: Annotated[str, _line(200)] = ""


class DaySave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first: date
    last: date
    kind: Kind
    #: For `kind` "hours"; the others have none.
    hours: DayHours = []
    name: Annotated[str, _line(80)] = ""
    note: Annotated[str, _line(200)] = ""


class DayChange(DaySave):
    version: Annotated[int, Field(ge=1)]


# --- what's answered --------------------------------------------------------------------------


class StretchView(Answer):
    opens: str
    closes: str


class NowView(Answer):
    open: bool
    #: "Open now, until 5 PM".
    words: str
    #: What staff said of today, or blank.
    note: str
    #: When that changes; null for never, as far as anyone's said.
    changes_at: When | None


class WeekDay(Answer):
    day: str
    words: str
    hours: list[StretchView]
    today: bool


class ComingDay(Answer):
    first: str
    last: str
    #: "Thursday, November 26".
    when: str
    name: str
    words: str
    note: str


class PlaceView(Answer):
    name: str
    #: The address, a line each.
    lines: list[str]
    phone: str
    phone_link: str | None
    directions: str | None


class HoursView(Answer):
    #: Whether anybody has said when it's open. Nothing else is here until then.
    set: bool
    zone: str
    #: The week in a line: "Monday to Friday 9 AM to 5 PM; closed Saturday to Sunday".
    summary: str
    #: What a search engine shows under the page's name.
    description: str
    now: NowView | None
    week: list[WeekDay]
    days: list[ComingDay]
    place: PlaceView | None


class TodayView(Answer):
    on: str
    #: "Thursday, December 31".
    words: str
    closed: bool
    note: str


class DayView(Answer):
    id: Id
    first: str
    last: str
    kind: Kind
    hours: list[StretchView]
    name: str
    note: str
    when: str
    words: str
    version: int


class HolidayView(Answer):
    name: str
    on: str
    when: str


class PlaceFields(Answer):
    kind: PlaceKind
    name: str
    street: str
    city: str
    region: str
    postal_code: str
    country: str
    phone: str


class HoursAdmin(Answer):
    version: int
    zone: str
    week: list[list[StretchView]]
    place: PlaceFields
    holidays: bool
    #: What everybody sees.
    shown: HoursView
    #: The place's own today, once its time zone is known.
    today: TodayView | None
    days: list[DayView]
    #: US holidays in the next 90 days that nobody has answered.
    ask: list[HolidayView]
