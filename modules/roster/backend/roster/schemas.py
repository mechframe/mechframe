"""roster's answers, bodies and settings (`dev plans/contracts/roster.md` §2).
`Settings` is the source of truth for module.json's settings."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from kernel import Answer, Id, When
from roster.models import (
    MAX_BADGE,
    MAX_BIO,
    MAX_LINE,
    MAX_LINK,
    MAX_LINKS,
    MAX_NAME,
    MAX_SLUG,
    MAX_TYPE,
    MAX_WORK,
    SLUG_PATTERN,
)

MAX_TITLE = 60
MAX_LEAD = 300
#: The disciplines one profile may hold.
MAX_DISCIPLINES = 12
#: The most profiles a site holds (the service refuses one more): an order names every one, once.
MAX_PROFILES = 500
#: A kind of thing, as `kernel.refs` names it: `<module>.<name>`.
_KIND = re.compile(r"[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*")

#: What breaks a line besides a control character: NEL and the line and
#: paragraph separators, which str.splitlines() reads as line ends.
_BREAKS = frozenset(chr(code) for code in (0x85, 0x2028, 0x2029))


def one_line(value: str) -> str:
    """`value` on one line, stripped: a control character or a line break is refused."""
    if any(ord(each) < 32 or ord(each) == 127 or each in _BREAKS for each in value):
        raise ValueError("One line, with no line breaks.")
    return value.strip()


def words(value: str) -> str:
    """A member's own words: line breaks kept as \\n, any other control
    character refused, and the ends stripped (portfolio's)."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for each in _BREAKS:
        value = value.replace(each, "\n")
    if any((ord(each) < 32 and each not in "\n\t") or ord(each) == 127 for each in value):
        raise ValueError("Words, with no control characters.")
    return value.strip()


def site_link(value: str) -> str:
    """A booking link: empty, a path on the site such as /contact, or an https address."""
    value = one_line(value)
    if not value:
        return value
    if value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return value
    try:
        parts = urlsplit(value)
        host = parts.hostname
    except ValueError:
        host = None
    # An https address with a host of its own: not `https://?x` (cubic on #177).
    if value.lower().startswith("https://") and host and "." in host and " " not in value:
        return value
    raise ValueError("A path on the site, such as /contact, or an address starting https://.")


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    #: The Collective page's title.
    title: str = Field(default="Members", min_length=1, max_length=MAX_TITLE)
    #: The line under it.
    lead: str = Field(default="", max_length=MAX_LEAD)
    #: Where "Book {name}" goes; empty hides it.
    booking_link: str = Field(default="", max_length=MAX_LINK)
    #: What each kind's tab is called, by type: "discography.release": "Music".
    tab_names: dict[str, str] = Field(default_factory=dict, max_length=40)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        value = one_line(value)
        if not value:
            raise ValueError("The page needs a title.")
        return value

    @field_validator("lead")
    @classmethod
    def _lead(cls, value: str) -> str:
        return one_line(value)

    @field_validator("booking_link")
    @classmethod
    def _booking(cls, value: str) -> str:
        return site_link(value)

    @field_validator("tab_names")
    @classmethod
    def _tabs(cls, names: dict[str, str]) -> dict[str, str]:
        out: dict[str, str] = {}
        for kind, label in names.items():
            if len(kind) > MAX_TYPE or not _KIND.fullmatch(kind):
                raise ValueError(f"{kind!r} isn't a kind of thing, such as blog.post.")
            label = one_line(label)
            if len(label) > MAX_TITLE:
                raise ValueError(f"A tab's name is {MAX_TITLE} characters at most.")
            if label:
                out[kind] = label
        return out


# --- what the site shows ---------------------------------------------------------------------


class MemberPhoto(Answer):
    """A member's photo as a page draws it: the media library's image."""

    id: Id
    url: str
    srcset: str
    width: int
    height: int
    #: Empty for a picture that's only decoration; null while nobody has written any.
    alt: str | None
    decorative: bool


class MemberDiscipline(Answer):
    slug: str
    label: str


class MemberCard(Answer):
    """A shown member as the Collective page and the ring show them: never their account."""

    id: Id
    slug: str
    name: str
    #: What they do: "MC, producer and poet"; empty while it isn't written.
    line: str
    #: A pill such as "Solo work"; empty for none.
    badge: str
    #: In the vocabulary's order.
    disciplines: list[MemberDiscipline]
    #: Null while there's none, or when the library lost it.
    photo: MemberPhoto | None
    #: Whether the homepage ring shows them.
    on_ring: bool
    #: Their page: /collective/<slug>.
    path: str


class MemberCards(Answer):
    """The shown members, in staff's order."""

    items: list[MemberCard]


class MemberLink(Answer):
    url: str
    #: The service its host is, such as "SoundCloud"; "Website" for any other.
    service: str


class WorkItem(Answer):
    """A live thing of another module's, as `kernel.refs` names it."""

    type: str
    id: Id
    title: str
    line: str
    #: A small picture's address, or null.
    image: str | None
    #: Its page on the site.
    path: str | None


class WorkTab(Answer):
    """One tab of a member's page: its name, and its live things in the member's order."""

    label: str
    items: list[WorkItem]


class Member(MemberCard):
    """A shown member as their page draws them."""

    bio: str
    links: list[MemberLink]
    #: Each tab with something live in it, in the order the member set.
    tabs: list[WorkTab]


class MemberMoved(Answer):
    """A slug a shown member left: where their page is now, such as /collective/new-name."""

    moved_to: str


class CollectivePage(Answer):
    """What the Collective page and a member's page say besides the members: the settings'."""

    title: str
    lead: str
    #: Where "Book {name}" goes; empty hides it.
    booking_link: str


class MemberDisciplineList(Answer):
    """The disciplines with a shown member, in staff's order."""

    items: list[MemberDiscipline]


# --- the admin -------------------------------------------------------------------------------


class Account(Answer):
    id: Id
    #: Their display name, else their address: staff see who it is.
    name: str
    #: Whether they may edit this profile as their own (they hold `roster.profile.edit`).
    may_edit: bool


class AdminWork(Answer):
    """A thing a profile points at, as the editor lists it."""

    type: str
    id: Id
    title: str
    line: str
    image: str | None
    #: Whether the site shows it now; a member's page lists only those that are.
    live: bool
    #: Its module no longer has it, or is off.
    gone: bool


class AdminProfile(Answer):
    """A profile as the admin's list and editor show it."""

    id: Id
    slug: str
    name: str
    line: str
    disciplines: list[MemberDiscipline]
    bio: str
    badge: str
    photo_id: Id | None
    picture: MemberPhoto | None
    links: list[MemberLink]
    work: list[AdminWork]
    #: The account linked to it; null for none, or once it's gone.
    account: Account | None
    shown: bool
    on_ring: bool
    position: int
    #: Sent back with a save, so two people's changes never cross.
    version: int
    updated_at: When
    #: Its page on the site while it's shown, else null.
    path: str | None


class AdminProfileList(Answer):
    """Every profile for `roster.profile.manage`, in order; else your own."""

    items: list[AdminProfile]
    #: The profiles with no photo, and those missing a line or a bio; null without `manage`.
    no_photo: int | None
    no_words: int | None


class AccountChoice(Answer):
    id: Id
    name: str
    #: The profile it's linked to, or null.
    profile_id: Id | None


class AccountList(Answer):
    """Who a profile may be linked to: every active account that may edit a profile."""

    items: list[AccountChoice]


class AdminMemberDiscipline(Answer):
    id: Id
    slug: str
    label: str
    position: int
    #: Its members, hidden ones included.
    members: int


class AdminMemberDisciplineList(Answer):
    items: list[AdminMemberDiscipline]


class WorkKind(Answer):
    type: str
    label: str


class WorkKindList(Answer):
    """The kinds of thing a profile may point at: every module's that's on, but roster's."""

    items: list[WorkKind]


class WorkChoices(Answer):
    """A page of the picker: `kernel.refs.pick`'s live things."""

    items: list[AdminWork]
    next_cursor: str | None


# --- bodies ----------------------------------------------------------------------------------


class WorkRef(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    type: str = Field(min_length=3, max_length=MAX_TYPE)
    id: str = Field(max_length=36)


class _Fields(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @field_validator("name", check_fields=False)
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = one_line(value)
        if not value:
            raise ValueError("A member needs a name.")
        return value

    @field_validator("line", "badge", check_fields=False)
    @classmethod
    def _one_line(cls, value: str | None) -> str | None:
        return None if value is None else one_line(value)

    @field_validator("bio", check_fields=False)
    @classmethod
    def _bio(cls, value: str | None) -> str | None:
        return None if value is None else words(value)

    @field_validator("links", check_fields=False)
    @classmethod
    def _links(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [one_line(each) for each in value]


class NewProfile(_Fields):
    name: str = Field(max_length=MAX_NAME)
    #: Left out, it's made from the name, with a number when another profile has it.
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    line: str = Field(default="", max_length=MAX_LINE)
    #: The account to link it to.
    user_id: str | None = Field(default=None, max_length=36)


class ProfileChange(_Fields):
    """What a save changes: only the fields it sends, with the `version` it
    read. `photo_id` and `user_id` sent as null clear them; the others, sent
    as null, are left as they are."""

    version: int = Field(ge=1)
    name: str | None = Field(default=None, max_length=MAX_NAME)
    slug: str | None = Field(default=None, max_length=MAX_SLUG, pattern=SLUG_PATTERN)
    line: str | None = Field(default=None, max_length=MAX_LINE)
    #: `roster_discipline` terms' slugs: exactly these.
    disciplines: list[str] | None = Field(default=None, max_length=MAX_DISCIPLINES)
    bio: str | None = Field(default=None, max_length=MAX_BIO)
    badge: str | None = Field(default=None, max_length=MAX_BADGE)
    photo_id: str | None = Field(default=None, max_length=36)
    #: https addresses, in order.
    links: list[str] | None = Field(default=None, max_length=MAX_LINKS)
    work: list[WorkRef] | None = Field(default=None, max_length=MAX_WORK)
    user_id: str | None = Field(default=None, max_length=36)
    shown: bool | None = None
    on_ring: bool | None = None

    @field_validator("disciplines")
    @classmethod
    def _disciplines(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for each in value:
            if len(each) > 80:
                raise ValueError("A discipline's slug is 80 characters at most.")
        return value


class Order(BaseModel):
    """Every profile's id, once each, in the order they show."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ids: list[str] = Field(max_length=MAX_PROFILES)
