"""dishes' answers and bodies (`dev plans/contracts/dishes.md` §2). No field
here is for an amount, a ratio or a method, and each body refuses a field it
doesn't name, so one sent is 422 (decision 0124)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from dishes.models import (
    MAX_ALLERGENS,
    MAX_CHANGE,
    MAX_JOB,
    MAX_KEY,
    MAX_NAME,
    MAX_PARTS,
    MAX_SLUG,
    MAX_SUMMARY,
    MAX_TAGLINE,
    MAX_VERSIONS,
    SLUG_PATTERN,
)
from kernel import Answer, Id, When

#: The most dishes a site holds: the list answers all of them, and an order names each.
MAX_DISHES = 200

#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def words(value: str) -> str:
    """A few sentences: line breaks kept as \\n, any other control character
    refused, and the ends stripped (portfolio's)."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for each in _BREAKS:
        value = value.replace(each, "\n")
    if any((ord(each) < 32 and each not in "\n\t") or ord(each) == 127 for each in value):
        raise ValueError("Words, with no control characters.")
    return value.strip()


class Settings(BaseModel):
    """dishes has no settings: what a site's code depends on is `Options`."""

    model_config = ConfigDict(strict=True, extra="forbid")


# --- what the site shows ---------------------------------------------------------------------


class DishFrame(Answer):
    """A picture's second frame, the same size, for a page to show for a moment."""

    url: str
    #: Empty for a render, which has one file.
    srcset: str
    width: int
    height: int


class DishPicture(DishFrame):
    """A picture as a page draws it, a render and a photo alike."""

    kind: Literal["render", "photo"]
    #: The render's key, or the media library's image id.
    id: str
    #: Empty for a picture that's only decoration; null while nobody has written any.
    alt: str | None
    decorative: bool
    blink: DishFrame | None


class DishCard(Answer):
    """A published dish as a list shows it."""

    id: Id
    slug: str
    name: str
    tagline: str
    summary: str
    #: The key of one of the site's colours; null for none.
    color: str | None
    #: The key of its place on the home page; null for none.
    home: str | None
    #: Null only when the library or the site's code lost the picture.
    picture: DishPicture | None
    #: Its page on the site: /dishes/<slug>.
    path: str


class DishCards(Answer):
    """The published dishes, in the site's order."""

    items: list[DishCard]


class DishPart(Answer):
    name: str
    #: What it's there to do.
    job: str
    picture: DishPicture | None


class DishVersion(Answer):
    #: Its own, kept from save to save, for another module to point at (`dishes.version`).
    id: Id
    name: str
    #: What it changes.
    change: str


class LiveDish(DishCard):
    """A published dish as its page draws it."""

    parts: list[DishPart]
    versions: list[DishVersion]
    #: What someone with an allergy must know, in the site's own words.
    allergens: str


class DishPreview(LiveDish):
    """A dish as its page would draw it, for whoever edits or signs it off."""

    #: Whether the public can't open it yet.
    draft: bool


# --- the admin -------------------------------------------------------------------------------


class DishPictureHeld(Answer):
    """The picture a dish or a part keeps, as a save sends it back: one
    whose render or image is gone is still named here."""

    render: str | None
    image_id: Id | None
    blink_image_id: Id | None


class AdminDishPart(DishPart):
    choice: DishPictureHeld | None


class DishPerson(Answer):
    id: Id
    #: Their display name, else their address: staff see who it is.
    name: str


class DishSignedOff(Answer):
    """Who approved what's showing now, and when."""

    #: Null once their account is gone.
    by: DishPerson | None
    at: When


Missing = Literal["summary", "picture", "allergens"]


class AdminDish(Answer):
    """A dish as the admin's list and editor show it."""

    id: Id
    slug: str
    #: Whether its address can still change: not once it has been published.
    slug_fixed: bool
    name: str
    tagline: str
    summary: str
    parts: list[AdminDishPart]
    versions: list[DishVersion]
    allergens: str
    picture: DishPicture | None
    choice: DishPictureHeld | None
    color: str | None
    home: str | None
    status: Literal["draft", "published"]
    #: Null for a draft.
    signed_off: DishSignedOff | None
    #: What a sign-off still needs.
    missing: list[Missing]
    #: Sent back with a save and a sign-off, so two people's changes never cross.
    version: int
    updated_at: When
    #: Its page on the site while it's published, else null.
    path: str | None


class AdminDishList(Answer):
    """Every dish, drafts too, in the site's order."""

    items: list[AdminDish]


class DishRenderChoice(Answer):
    key: str
    label: str
    picture: DishPicture


class DishColorChoice(Answer):
    key: str
    label: str
    #: #rrggbb, for the admin's choice alone.
    swatch: str


class DishPlaceChoice(Answer):
    key: str
    label: str


class DishChoices(Answer):
    """What the site's code offers a dish: its renders, colours and home page places."""

    renders: list[DishRenderChoice]
    colors: list[DishColorChoice]
    home: list[DishPlaceChoice]


# --- bodies ----------------------------------------------------------------------------------


class DishPictureIn(BaseModel):
    """A render by its key, or a photo by its id with a second frame or none."""

    model_config = ConfigDict(strict=True, extra="forbid")

    # An empty one isn't "none": it would clear the picture (cubic on #324).
    render: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    image_id: str | None = Field(default=None, min_length=1, max_length=36)
    blink_image_id: str | None = Field(default=None, min_length=1, max_length=36)

    @model_validator(mode="after")
    def _one(self) -> DishPictureIn:
        if (self.render is None) == (self.image_id is None):
            raise ValueError("A picture is a render or a photo: name one of them.")
        if self.blink_image_id is not None and self.image_id is None:
            raise ValueError("A second frame stands beside a photo; a render brings its own.")
        return self


class DishPartIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(max_length=MAX_NAME)
    job: str = Field(default="", max_length=MAX_JOB)
    picture: DishPictureIn | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = one_line(value)
        if not value:
            raise ValueError("A part needs a name.")
        return value

    @field_validator("job")
    @classmethod
    def _job(cls, value: str) -> str:
        return one_line(value)


class DishVersionIn(BaseModel):
    """A version: with its `id`, the one it has, changed in place; without, a new one."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str | None = Field(default=None, min_length=1, max_length=36)
    name: str = Field(max_length=MAX_NAME)
    change: str = Field(default="", max_length=MAX_CHANGE)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = one_line(value)
        if not value:
            raise ValueError("A version needs a name.")
        return value

    @field_validator("change")
    @classmethod
    def _change(cls, value: str) -> str:
        return one_line(value)


def _dish_name(value: str) -> str:
    value = one_line(value)
    if not value:
        raise ValueError("A dish needs a name.")
    return value


class NewDish(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(max_length=MAX_NAME)
    #: Left out, it's made from the name, with a number when another dish has it.
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _dish_name(value)


class DishChange(BaseModel):
    """What a save changes: only the fields it sends, with the `version` it
    read. `picture`, `color` and `home` sent as null clear them; the others,
    sent as null, are left as they are. `parts` and `versions` are sent whole."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
    name: str | None = Field(default=None, max_length=MAX_NAME)
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    tagline: str | None = Field(default=None, max_length=MAX_TAGLINE)
    summary: str | None = Field(default=None, max_length=MAX_SUMMARY)
    parts: list[DishPartIn] | None = Field(default=None, max_length=MAX_PARTS)
    versions: list[DishVersionIn] | None = Field(default=None, max_length=MAX_VERSIONS)
    allergens: str | None = Field(default=None, max_length=MAX_ALLERGENS)
    picture: DishPictureIn | None = None
    color: str | None = Field(default=None, max_length=MAX_KEY)
    home: str | None = Field(default=None, max_length=MAX_KEY)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else _dish_name(value)

    @field_validator("tagline")
    @classmethod
    def _tagline(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)

    @field_validator("summary", "allergens")
    @classmethod
    def _words(cls, value: str | None) -> str | None:
        return None if value is None else words(value)


class DishOrder(BaseModel):
    """Every dish's id, once, in the order to show them."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ids: list[str] = Field(max_length=MAX_DISHES)


class DishSignOff(BaseModel):
    """The `version` its signer read: a dish changed since isn't signed off."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
