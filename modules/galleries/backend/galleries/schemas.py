"""galleries' answers and bodies (`dev plans/contracts/galleries.md` §2)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from galleries.models import (
    MAX_ABOUT,
    MAX_CAPTION,
    MAX_CREDIT,
    MAX_PHOTOS,
    MAX_PLACE,
    MAX_SLUG,
    MAX_TITLE,
    SLUG_PATTERN,
)
from kernel import Answer, Id, When

Status = Literal["draft", "scheduled", "published"]
#: A day, as `date.isoformat()` writes it: 2026-12-29.
Day = Annotated[str, WithJsonSchema({"type": "string", "format": "date"})]

#: The earliest day an album can carry: a mistyped year ends here. Old photos are welcome.
MIN_DAY = date(1800, 1, 1)
#: The most images one request adds.
MAX_ADDED = 100
#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def words(value: str) -> str:
    """The words about an album: their line breaks kept as \\n, any other
    control character refused, and the ends stripped."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for each in _BREAKS:
        value = value.replace(each, "\n")
    if any((ord(each) < 32 and each not in "\n\t") or ord(each) == 127 for each in value):
        raise ValueError("Words, with no control characters.")
    return value.strip()


# --- what the site shows ---------------------------------------------------------------------


class GalleryPicture(Answer):
    """A photo as a page draws it: the media library's image."""

    id: Id
    url: str
    srcset: str
    width: int
    height: int
    #: Empty for a picture that's only decoration; null while nobody has written any.
    alt: str | None
    decorative: bool


class GalleryPhoto(Answer):
    """A photo of a published album."""

    id: Id
    #: Its place in the album, from 1.
    number: int
    #: Empty for a photo with none.
    caption: str
    picture: GalleryPicture


class GalleryPhotoPage(Answer):
    """A page of an album's photos, in order."""

    items: list[GalleryPhoto]
    next_cursor: str | None


class LiveAlbum(Answer):
    """A published album, as a list draws it."""

    id: Id
    slug: str
    title: str
    #: The day it happened.
    date: Day
    #: Where; empty for an album that doesn't say.
    place: str
    #: How many photos are in it.
    count: int
    #: The photo that stands for it.
    cover: GalleryPicture | None
    #: Its page on the site: /photos/<slug>.
    path: str


class LiveAlbumList(Answer):
    """A page of published albums, newest date first."""

    items: list[LiveAlbum]
    next_cursor: str | None


class LiveAlbumPage(LiveAlbum):
    """A published album, as its own page draws it: with its words and its first photos."""

    about: str
    #: Who took the photos; empty for an album that doesn't say.
    credit: str
    photos: GalleryPhotoPage


# --- the admin -------------------------------------------------------------------------------


class AdminPhoto(Answer):
    """A photo in an album's editor."""

    id: Id
    image_id: Id
    #: Its place in the album, from 1.
    number: int
    caption: str
    #: Null once the media library lost it.
    picture: GalleryPicture | None


class AdminAlbum(Answer):
    """An album as the admin's list and editor show it."""

    id: Id
    slug: str
    title: str
    date: Day
    place: str
    credit: str
    about: str
    count: int
    cover: GalleryPicture | None
    #: The photo chosen to stand for it; null while its first does.
    cover_id: Id | None
    status: Status
    #: When a scheduled album goes live.
    publish_at: When | None
    #: When it first went live; kept when it's unpublished.
    published_at: When | None
    #: The saves of its words, sent back with the next, so two people's never
    #: cross. Its photos change without it.
    version: int
    updated_at: When
    #: Its page on the site while it's live, else null.
    path: str | None


class AdminAlbumList(Answer):
    """A page of every album, newest date first."""

    items: list[AdminAlbum]
    next_cursor: str | None


class AdminAlbumPage(AdminAlbum):
    """An album in its editor: with every photo, in order."""

    photos: list[AdminPhoto]


class AdminAlbumPhotos(Answer):
    """An album's photos after a change to them, whole."""

    photos: list[AdminPhoto]
    cover_id: Id | None
    updated_at: When
    #: How many of the images added were in the album already, and stay where they were.
    already: int


# --- bodies ----------------------------------------------------------------------------------


class _AlbumFields(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @field_validator("title", check_fields=False)
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = one_line(value)
        if not value:
            raise ValueError("An album needs a title.")
        return value

    @field_validator("place", "credit", check_fields=False)
    @classmethod
    def _line(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)

    @field_validator("about", check_fields=False)
    @classmethod
    def _about(cls, value: str | None) -> str | None:
        return None if value is None else words(value)

    @field_validator("date", check_fields=False)
    @classmethod
    def _date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            day = date.fromisoformat(value)
        except ValueError:
            day = None
        if day is None or day.isoformat() != value or day < MIN_DAY:
            raise ValueError("A day, such as 2026-12-29.")
        return value


class NewAlbum(_AlbumFields):
    title: str = Field(max_length=MAX_TITLE)
    #: Left out, it's made from the title, with a number when another album has it.
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    #: The day it happened, such as 2026-12-29; left out, today.
    date: str | None = Field(default=None, max_length=10)
    place: str = Field(default="", max_length=MAX_PLACE)
    credit: str = Field(default="", max_length=MAX_CREDIT)
    about: str = Field(default="", max_length=MAX_ABOUT)


class AlbumChange(_AlbumFields):
    """What a save changes: only the fields it sends, with the `version` it
    read. A field sent as null is left as it is."""

    version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=MAX_TITLE)
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    date: str | None = Field(default=None, max_length=10)
    place: str | None = Field(default=None, max_length=MAX_PLACE)
    credit: str | None = Field(default=None, max_length=MAX_CREDIT)
    about: str | None = Field(default=None, max_length=MAX_ABOUT)


class PublishAlbum(BaseModel):
    """Publish now, or at `at`, a time with its zone still to come."""

    model_config = ConfigDict(strict=True, extra="forbid")

    at: str | None = Field(default=None, max_length=40)


#: An id as a body carries it.
_Ident = Annotated[str, Field(max_length=36)]


class AddPhotos(BaseModel):
    """The media library's images to put at the album's end, in this order."""

    model_config = ConfigDict(strict=True, extra="forbid")

    image_ids: list[_Ident] = Field(min_length=1, max_length=MAX_ADDED)


class PhotoChange(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    caption: str = Field(max_length=MAX_CAPTION)

    @field_validator("caption")
    @classmethod
    def _caption(cls, value: str) -> str:
        return one_line(value)


class MovePhotos(BaseModel):
    """The photos to move, together and in the album's order: before another
    of its photos or, with null, to the end."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ids: list[_Ident] = Field(min_length=1, max_length=MAX_PHOTOS)
    before: str | None = Field(default=None, max_length=36)


class RemovePhotos(BaseModel):
    """The photos to take off the album; the media library keeps them."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ids: list[_Ident] = Field(min_length=1, max_length=MAX_PHOTOS)


class AlbumCover(BaseModel):
    """The photo that stands for the album; null for its first."""

    model_config = ConfigDict(strict=True, extra="forbid")

    photo_id: str | None = Field(max_length=36)
