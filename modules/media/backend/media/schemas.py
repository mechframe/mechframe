"""The media library's answers and bodies (`dev plans/contracts/media.md` §2)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from kernel import Answer, Id, When
from media.models import MAX_ALT, MAX_TITLE, MAX_YOUTUBE_URL


class Use(Answer):
    """Where a module placed the image: its name for people, and a link to it."""

    label: str
    link: str


class Image(Answer):
    id: Id
    #: The file at its full size, in the public bucket.
    url: str
    #: Each smaller copy, then the file itself, for an `<img srcset>`.
    srcset: str
    width: int
    height: int
    bytes: int
    content_type: str
    filename: str
    alt: str | None
    decorative: bool
    #: Who uploaded it, by name or address; null once their account is gone.
    uploaded_by: str | None
    created_at: When
    #: Sent back with a change to the alt text, so two people's changes never cross.
    version: int
    #: Where it's placed, on the one-image read only.
    uses: list[Use] | None = None


class ImagePage(Answer):
    items: list[Image]
    next_cursor: str | None
    #: How many images in the whole library have no alt text and aren't decoration.
    missing_alt: int


class ImageChange(BaseModel):
    """A change to what an image means: its alt text, or that it's only decoration."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
    alt: str | None = Field(default=None, max_length=MAX_ALT)
    decorative: bool = False


# --- videos (media 0.2.0, `dev plans/contracts/video-and-players.md` §2 D) ---------------


class VideoUploadStart(BaseModel):
    """What the browser read of a video before it sends it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=127)
    size: int = Field(ge=1)


class VideoParts(Answer):
    """How a big file goes: `count` parts of `size` bytes, the last what's left."""

    size: int
    count: int


class VideoTicket(Answer):
    """One PUT straight to the bucket: `url` with `headers`, before `expires_at`.
    A file over 16 MB goes in `parts` instead, each on a link of its own, and
    has no `url` (decision 0115)."""

    id: Id
    url: str | None
    headers: dict[str, str]
    expires_at: When
    parts: VideoParts | None


class VideoPartNumbers(BaseModel):
    """The parts a browser is about to send, or send again."""

    model_config = ConfigDict(strict=True, extra="forbid")

    numbers: list[int] = Field(min_length=1, max_length=8)


class VideoPartLink(Answer):
    """Where one part is PUT, with no headers of its own. The link takes that
    part alone, at its exact length."""

    number: int
    url: str


class VideoPartLinks(Answer):
    links: list[VideoPartLink]


class Poster(Answer):
    """What shows before a video plays: the image picked from Images, else its first frame."""

    url: str
    srcset: str
    width: int
    height: int


class Uploader(Answer):
    id: Id
    #: Their display name, else their address.
    name: str


class Video(Answer):
    id: Id
    #: Sent back with a change, so two people's changes never cross.
    version: int
    title: str
    #: The file, in the public bucket.
    src: str
    content_type: str
    bytes: int
    duration_ms: int
    width: int
    height: int
    filename: str
    poster: Poster | None
    #: The image from Images shown as its poster; null for its first frame.
    poster_image_id: Id | None
    #: The captions file's address (WebVTT); null while it has none.
    captions: str | None
    #: YouTube's watch address for the same video, and its id.
    youtube_url: str | None
    youtube_id: str | None
    #: Null once their account is gone.
    uploaded_by: Uploader | None
    created_at: When
    #: Where other modules place it (hook 11's uses), on the one-video read only.
    used_in: list[Use] | None = None


class VideoPage(Answer):
    items: list[Video]
    next_cursor: str | None
    #: How many videos in the whole library have no captions.
    no_captions: int


class VideoChange(BaseModel):
    """A change to a video: only the fields sent, with the `version` read.
    `poster_image_id` null shows its first frame; `youtube_url` null clears it."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=MAX_TITLE)
    poster_image_id: str | None = Field(default=None, max_length=36)
    youtube_url: str | None = Field(default=None, max_length=MAX_YOUTUBE_URL)


class PublicVideo(Answer):
    """A video as the site plays it."""

    id: Id
    title: str
    src: str
    #: Its content type, for `<source type>`.
    type: str
    poster: Poster | None
    captions: str | None
    duration_ms: int
    width: int
    height: int
    #: With one, the site plays YouTube's, and this file if the link goes.
    youtube_id: str | None


class PublicVideos(Answer):
    items: list[PublicVideo]
