"""episodes' answers and bodies (`dev plans/contracts/episodes.md` §2)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator

from episodes.models import MAX_SLUG, MAX_SUMMARY, MAX_TITLE, MAX_VIDEO_URL, SLUG_PATTERN
from kernel import Answer, Id, When, refs

Status = Literal["draft", "scheduled", "published"]
#: Whether the site shows what an episode is about: `live`; `hidden`, a draft
#: or its module off; `gone`, deleted.
State = Literal["live", "hidden", "gone"]
#: A day, as `date.isoformat()` writes it: 2026-12-29.
Day = Annotated[str, WithJsonSchema({"type": "string", "format": "date"})]

#: A thing's type, as item references name it.
TYPE = f"^{refs.TYPE.pattern}$"
#: The earliest day an episode can carry: a mistyped year ends here.
MIN_DAY = date(1900, 1, 1)
#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def words(value: str) -> str:
    """A summary: its line breaks kept as \\n, any other control character
    refused, and the ends stripped."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for each in _BREAKS:
        value = value.replace(each, "\n")
    if any((ord(each) < 32 and each not in "\n\t") or ord(each) == 127 for each in value):
        raise ValueError("Words, with no control characters.")
    return value.strip()


# --- what the site shows ---------------------------------------------------------------------


class EpisodePicture(Answer):
    """An episode's picture as a page draws it: the media library's image."""

    id: Id
    url: str
    srcset: str
    width: int
    height: int
    #: Empty for a picture that's only decoration; null while nobody has written any.
    alt: str | None
    decorative: bool


class EpisodeVideo(Answer):
    """An episode's YouTube video: its watch address and its id."""

    url: str
    video_id: str


class EpisodeAbout(Answer):
    """What an episode is about, while its own module shows it."""

    type: str
    id: Id
    title: str
    #: Its page on the site; null for a thing with none.
    path: str | None


class LiveEpisode(Answer):
    """A published episode, as a list and its page draw it."""

    id: Id
    slug: str
    title: str
    #: The day it came out.
    date: Day
    summary: str
    video: EpisodeVideo
    #: Null for an episode with none, or once the media library lost it.
    picture: EpisodePicture | None
    about: EpisodeAbout | None
    #: Its page on the site: /episodes/<slug>.
    path: str


class EpisodeList(Answer):
    """A page of published episodes, newest date first."""

    items: list[LiveEpisode]
    next_cursor: str | None


# --- the admin -------------------------------------------------------------------------------


class EpisodeAboutType(Answer):
    """A type of thing an episode may be about: `dishes.dish`, "Dishes"."""

    type: str
    label: str


class EpisodeAboutThing(Answer):
    """A thing to choose, drafts too."""

    type: str
    id: Id
    title: str
    line: str
    image: str | None
    live: bool


class EpisodeAboutChoices(Answer):
    """The types an episode may be about, and a page of the things of one of
    them; no things while no type is asked for."""

    types: list[EpisodeAboutType]
    items: list[EpisodeAboutThing]
    next_cursor: str | None


class AdminEpisodeAbout(Answer):
    """What an episode is about, and whether the site shows it."""

    type: str
    id: Id
    #: Null once it's gone, or while its module is off.
    title: str | None
    line: str
    state: State
    path: str | None


class AdminEpisode(Answer):
    """An episode as the admin's list and editor show it."""

    id: Id
    slug: str
    title: str
    date: Day
    summary: str
    video: EpisodeVideo
    image_id: Id | None
    picture: EpisodePicture | None
    about: AdminEpisodeAbout | None
    status: Status
    #: When a scheduled episode goes live.
    publish_at: When | None
    #: When it first went live; kept when it's unpublished.
    published_at: When | None
    #: Sent back with a save, so two people's changes never cross.
    version: int
    updated_at: When
    #: Its page on the site while it's live, else null.
    path: str | None


class AdminEpisodeList(Answer):
    """A page of every episode, newest date first."""

    items: list[AdminEpisode]
    next_cursor: str | None


# --- bodies ----------------------------------------------------------------------------------


class EpisodeAboutBody(BaseModel):
    """The thing an episode is about, as `kernel.refs` names it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    type: str = Field(max_length=refs.MAX_TYPE, pattern=TYPE)
    id: str = Field(max_length=36)


class _EpisodeFields(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @field_validator("title", check_fields=False)
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = one_line(value)
        if not value:
            raise ValueError("An episode needs a title.")
        return value

    @field_validator("summary", check_fields=False)
    @classmethod
    def _summary(cls, value: str | None) -> str | None:
        return None if value is None else words(value)

    @field_validator("video_url", check_fields=False)
    @classmethod
    def _video(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)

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


class NewEpisode(_EpisodeFields):
    title: str = Field(max_length=MAX_TITLE)
    #: A YouTube video's or Short's address, in any form YouTube gives it.
    video_url: str = Field(max_length=MAX_VIDEO_URL)
    #: Left out, it's made from the title, with a number when another episode has it.
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    #: The day it came out, such as 2026-12-29; left out, today.
    date: str | None = Field(default=None, max_length=10)
    summary: str = Field(default="", max_length=MAX_SUMMARY)
    about: EpisodeAboutBody | None = None
    #: The media library's image id.
    image_id: str | None = Field(default=None, max_length=36)


class EpisodeChange(_EpisodeFields):
    """What a save changes: only the fields it sends, with the `version` it
    read. `about` and `image_id` sent as null clear them; the others, sent as
    null, are left as they are."""

    version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=MAX_TITLE)
    video_url: str | None = Field(default=None, max_length=MAX_VIDEO_URL)
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    date: str | None = Field(default=None, max_length=10)
    summary: str | None = Field(default=None, max_length=MAX_SUMMARY)
    about: EpisodeAboutBody | None = None
    image_id: str | None = Field(default=None, max_length=36)


class PublishEpisode(BaseModel):
    """Publish now, or at `at`, a time with its zone still to come."""

    model_config = ConfigDict(strict=True, extra="forbid")

    at: str | None = Field(default=None, max_length=40)
