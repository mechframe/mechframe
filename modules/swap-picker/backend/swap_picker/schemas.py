"""swap-picker's answers and bodies (`dev plans/contracts/swap-picker.md` §2).
No field is for an amount or a ratio, and each body refuses a field it doesn't
name, so one sent is 422."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from kernel import Answer, Id, When, refs
from swap_picker.models import (
    MAX_ALLERGENS,
    MAX_CHOICES,
    MAX_HEADING,
    MAX_KEY,
    MAX_LEAD,
    MAX_NAME,
    MAX_NOTE,
    MAX_NOTES,
    MAX_TITLE,
)

#: A type as `kernel.refs` names it.
TYPE = f"^{refs.TYPE.pattern}$"

#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends (dishes').
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def words(value: str) -> str:
    """A few sentences: line breaks kept as \\n, any other control character
    refused, and the ends stripped (dishes')."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for each in _BREAKS:
        value = value.replace(each, "\n")
    if any((ord(each) < 32 and each not in "\n\t") or ord(each) == 127 for each in value):
        raise ValueError("Words, with no control characters.")
    return value.strip()


class Settings(BaseModel):
    """swap-picker has no settings: what a site's code depends on is `Options`."""

    model_config = ConfigDict(strict=True, extra="forbid")


# --- what the site shows ---------------------------------------------------------------------


class SwapFrame(Answer):
    """A picture's second frame, the same size, for a page to show for a moment."""

    url: str
    #: Empty for a render, which has one file.
    srcset: str
    width: int
    height: int


class SwapPicture(SwapFrame):
    """A picture as a page draws it, a render and a photo alike: `dishes`' shape,
    so one component of the site's draws both."""

    kind: Literal["render", "photo"]
    #: The render's key, or the media library's image id.
    id: str
    #: Empty for a picture that's only decoration; null while nobody has written any.
    alt: str | None
    decorative: bool
    blink: SwapFrame | None


class SwapNote(Answer):
    #: Empty for a line with no heading.
    heading: str
    text: str


class LiveChoiceAbout(Answer):
    """What a choice is, while the site shows it."""

    type: str
    id: Id
    title: str
    #: Its page on the site, or null when it has none.
    path: str | None


class LiveChoice(Answer):
    id: Id
    name: str
    #: Null only when the library or the site's code lost the picture.
    picture: SwapPicture | None
    #: The key of one of the site's colours; null for none.
    color: str | None
    notes: list[SwapNote]
    #: What someone with an allergy must know about all of this choice, in the site's own words.
    allergens: SwapNote
    about: LiveChoiceAbout | None


class LivePicker(Answer):
    """A picker on the site. The first choice is the one picked as the page opens."""

    place: str
    title: str
    lead: str
    choices: list[LiveChoice]


class NoPicker(Answer):
    """A place the site's code names, with no picker on the site yet: an answer
    of its own, since a 404 is an error in the browser's console at every visit."""

    empty: Literal[True]


# --- the admin -------------------------------------------------------------------------------


class SwapPictureHeld(Answer):
    """The picture a choice keeps, as a save sends it back: one whose render or
    image is gone is still named here."""

    render: str | None
    image_id: Id | None
    blink_image_id: Id | None


class ChoiceAbout(Answer):
    """What a choice is, for whoever edits or approves the picker."""

    type: str
    id: Id
    #: Null once it's gone, or while the feature it's from is off.
    title: str | None
    line: str
    #: `live` on the site, `hidden` while it isn't, `gone` once it was deleted.
    state: Literal["live", "hidden", "gone"]
    path: str | None
    #: What to keep in sight beside the choice: a dish's own allergen line.
    caution: str | None
    #: When its people last put it right, sent back as `seen`.
    changed: When | None
    #: Whether that's not how it was when someone last approved this choice, on the site now.
    changed_since: bool


class AdminChoice(Answer):
    id: Id
    name: str
    picture: SwapPicture | None
    held: SwapPictureHeld | None
    color: str | None
    notes: list[SwapNote]
    allergens: SwapNote
    about: ChoiceAbout | None


class PickerLack(Answer):
    """One thing the picker needs before it can go live."""

    #: The choice that lacks it, or null for the picker itself.
    choice: Id | None
    what: Literal["title", "choices", "picture", "allergens"]


class AdminPicker(Answer):
    """A picker as its editor shows it."""

    id: Id
    place: str
    title: str
    lead: str
    choices: list[AdminChoice]
    status: Literal["draft", "published"]
    missing: list[PickerLack]
    #: Whether something a choice is has changed since the picker was last approved.
    needs_look: bool
    #: Sent back with a save and a publish, so two people's changes never cross.
    version: int
    updated_at: When


class PickerPlace(Answer):
    """One place a picker goes, and the picker in it."""

    place: str
    #: The key in words: "Base".
    name: str
    #: Which section of which page, as the site's code says it; null once it names no such place.
    where: str | None
    picker: AdminPicker | None


class SwapRenderChoice(Answer):
    key: str
    label: str
    picture: SwapPicture


class SwapColorChoice(Answer):
    key: str
    label: str
    #: #rrggbb, for the admin's choice alone.
    swatch: str


class AdminPickers(Answer):
    """Every place the site's code names, in its order, then any picker whose
    place it no longer names; and the renders and colours a choice may have."""

    places: list[PickerPlace]
    renders: list[SwapRenderChoice]
    colors: list[SwapColorChoice]


class SwapThingType(Answer):
    type: str
    label: str


class SwapThing(Answer):
    """Something a choice may be."""

    type: str
    id: Id
    title: str
    line: str
    live: bool
    caution: str | None
    changed: When | None


class SwapThings(Answer):
    types: list[SwapThingType]
    items: list[SwapThing]
    next_cursor: str | None


# --- bodies ----------------------------------------------------------------------------------


class SwapPictureIn(BaseModel):
    """A render by its key, or a photo by its id with a second frame or none."""

    model_config = ConfigDict(strict=True, extra="forbid")

    render: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    image_id: str | None = Field(default=None, min_length=1, max_length=36)
    blink_image_id: str | None = Field(default=None, min_length=1, max_length=36)

    @model_validator(mode="after")
    def _one(self) -> SwapPictureIn:
        if (self.render is None) == (self.image_id is None):
            raise ValueError("A picture is a render or a photo: name one of them.")
        if self.blink_image_id is not None and self.image_id is None:
            raise ValueError("A second frame stands beside a photo; a render brings its own.")
        return self


class SwapNoteIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    heading: str = Field(default="", max_length=MAX_HEADING)
    text: str = Field(max_length=MAX_NOTE)

    @field_validator("heading", "text")
    @classmethod
    def _line(cls, value: str) -> str:
        return one_line(value)

    @field_validator("text")
    @classmethod
    def _said(cls, value: str) -> str:
        if not value:
            raise ValueError("A note needs its words.")
        return value


class AllergensIn(BaseModel):
    """A choice's allergen line. An empty one isn't "none": the picker can't go live with it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    heading: str = Field(default="", max_length=MAX_HEADING)
    text: str = Field(default="", max_length=MAX_ALLERGENS)

    @field_validator("heading")
    @classmethod
    def _heading(cls, value: str) -> str:
        return one_line(value)

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        return words(value)


class ChoiceAboutIn(BaseModel):
    """What the choice is, and its `changed` as it stood on this person's screen."""

    model_config = ConfigDict(strict=True, extra="forbid")

    type: str = Field(min_length=1, max_length=refs.MAX_TYPE, pattern=TYPE)
    id: str = Field(min_length=1, max_length=36)
    seen: str | None = Field(default=None, min_length=1, max_length=40)


class ChoiceIn(BaseModel):
    """A choice: with its `id`, the one the picker has, changed in place; without, a new one."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str | None = Field(default=None, min_length=1, max_length=36)
    name: str = Field(max_length=MAX_NAME)
    picture: SwapPictureIn | None = None
    color: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    notes: list[SwapNoteIn] = Field(default_factory=list, max_length=MAX_NOTES)
    allergens: AllergensIn = Field(default_factory=AllergensIn)
    about: ChoiceAboutIn | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = one_line(value)
        if not value:
            raise ValueError("A choice needs a name.")
        return value


class PickerSave(BaseModel):
    """The whole picker, as its editor holds it. `version` is the one it read, 0 for a first save."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=0)
    title: str = Field(max_length=MAX_TITLE)
    lead: str = Field(default="", max_length=MAX_LEAD)
    choices: list[ChoiceIn] = Field(max_length=MAX_CHOICES)

    @field_validator("title", "lead")
    @classmethod
    def _line(cls, value: str) -> str:
        return one_line(value)


class PickerSeen(BaseModel):
    """What its approver read: the `version`, and each choice's thing by the
    choice's id, its `changed` as it stood on their screen."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
    seen: dict[str, str | None] = Field(default_factory=dict, max_length=MAX_CHOICES)
