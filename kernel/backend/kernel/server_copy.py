"""Public pages that crawlers can read (SPEC.md section 9, decision 0041).

AI crawlers (GPTBot, ClaudeBot, PerplexityBot) and link previews fetch a page
and run none of its scripts, so a single-page app's shell tells them nothing.
Python can't render React, so the server writes each public page's head
tags, its words as plain HTML and its JSON-LD into the app's shell
(`kernel.shell` serves it). React's first render replaces the words.
Ported from VybeSite's `site_routes.py`, `site_html.py` and
`routers/sitemap.py`: the behavior, not the code.

**A module with public pages** lists their patterns in module.json's
`routes.public` (`/blog`, `/blog/:slug`) and gives
`InstalledModule(pages=...)` a `Pages` from its `server_copy.py` (`PAGES`).
The start refuses a module with one and not the other.

    class BlogPages(server_copy.Pages):
        async def page(self, db, path, params):
            post = await service.published(db, params["slug"])  # the API's own read
            if post is None:
                return None                                       # a real 404
            return server_copy.Page(
                post.title, post.excerpt,
                server_copy.article(server_copy.h1(post.title), server_copy.cleaned(post.html)),
                data=({"@context": "https://schema.org", "@type": "BlogPosting", ...},),
                kind="article", published=post.published_at,
            )

        async def sitemap(self, db):
            return [server_copy.Entry(f"/blog/{p.slug}", modified=p.updated_at, title=p.title)
                    for p in await service.all_published(db)]

**Which module answers an address:** its pattern with the most fixed
segments; the start refuses two patterns that would answer the same address
at the same rank, in one module or two, member pages included. `/` is the
kernel's default home page (the site's name, description and Organization
JSON-LD) until a module on declares it. The kernel's own pages
(`KERNEL_PAGES`: sign-in, the email landings, the account's, the admin's)
always answer as the kernel's, and the start refuses a pattern that takes
one under its first segment (`/account/:tab`); `/:slug` may, and never gets them.

**The site's own pages** (`create_app(site=SitePages(...))`, decision 0048)
are checked as a module's and answer the same way, under the owner `SITE`.
They're always on, whatever the modules' switches, and at the same rank the
site's pattern takes an address from a module's (the start logs which); a
module's more fixed pattern still wins.

**The words** come from the builders (`h1`, `h2`, `h3`, `p`, `ul`, `link`,
`time`, `section`, `article`), which escape every value: anything that isn't
their `Html` is text. `cleaned` passes HTML made elsewhere, such as a post's
Markdown, through nh3 with no `h1` (the page has its own). Whatever the
words hold, the finished words are cleaned again against a tight allowlist:
no `style`, no `script`, no event attributes, no `javascript:` link. An `h2`
or an `h3` may name its place, `h2("Hours", id="hours")`, so a link to
`/visit#hours` lands there; what people write never can.

**The head** carries the title, description, an absolute canonical (the
page's own `query`, never the request's), Open Graph and Twitter tags with an
absolute `og:image` (the page's, else the site's card), and each JSON-LD
object in a `<script type="application/ld+json">` with `<`, `>` and `&` as
JSON escapes, so no value can close the tag. The CSP is unchanged: a data
block never runs.

**The kernel's files**, generated per request from the modules on:
`sitemap.xml` (at most 50,000 addresses), `robots.txt` (every crawler
welcome but in the admin and the API; the AI crawlers in a
group of their own, turned away while the site refuses them) and `llms.txt`
(llmstxt.org; at most 500 links).

**The site's identity** is the settings section `kernel.site`
(`SiteSettings`): its description, kind, logo, social card, profiles, the
summary for `llms.txt` and the AI crawlers' switch. The name is SITE_NAME.
`identity(db)` reads it all for a module's page.

**The site as a module may read it** (decision 0149), for one that looks at every
page (`seo`, `link-check`): `listed(db)` is the sitemap's pages and whose each is,
and `read(db, path)` what the site answers a visitor at an address now. The shell
answers through the same `look`, so the two can't disagree. A module may also make
the picture a page with none of its own is shared with (`PICTURES`, `Pictures`),
and say where an address the site doesn't have went (`MOVED`, `Finder`, decision
0154): asked last, so a page always wins.

**A file a module makes** (hook 19, decision 0161), such as a feed: its `server_copy.py`'s
`MADE_FILES`, a `Files`, answers the addresses module.json's `routes.files` lists, and names
the ones every public page's head tells readers of (`alternates`). Its patterns are
checked with the pages', and an address is one or the other.
"""

from __future__ import annotations

import html
import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast
from urllib.parse import quote, urlsplit, urlunsplit
from xml.sax.saxutils import escape as xml_escape

import nh3
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import copies
from kernel.settings import settings

if TYPE_CHECKING:  # kernel.modules names Pages for InstalledModule
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: The settings section that holds the site's identity.
SECTION = "kernel.site"
#: The kernel's own entries in the sitemap (its default home page).
KERNEL = "kernel"
#: The owner of the site's own pages (`create_app(site=...)`, decision 0048):
#: always on, and an id no module may take (`kernel.modules.RESERVED_IDS`).
SITE = "site"
#: The most addresses sitemap.xml lists (sitemaps.org), and links llms.txt.
MAX_SITEMAP = 50_000
MAX_LLMS_LINKS = 500

#: The AI crawlers robots.txt names in a group of their own.
AI_CRAWLERS = (
    "GPTBot",
    "ChatGPT-User",
    "OAI-SearchBot",
    "ClaudeBot",
    "Claude-User",
    "anthropic-ai",
    "PerplexityBot",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
)

#: The kernel's own addresses, which no module's pattern may take.
KERNEL_FILES = frozenset({"/sitemap.xml", "/robots.txt", "/llms.txt"})
_RESERVED = frozenset({"api", "admin"})


@dataclass(frozen=True)
class KernelPage:
    """One of the kernel's own pages: its address, its title and who sees it."""

    path: str
    title: str
    access: Literal["public", "member", "admin"]


#: The kernel's own pages (K4 contract §2), kept equal to `kernel/kernel.json`'s
#: `pages` by a test: a site never receives the manifest (change 8). Each is the
#: shell, `noindex`, titled "{title} · {name}"; the web app's router keeps the
#: same list (`kernel/web/src/app/pages.ts`).
KERNEL_PAGES: tuple[KernelPage, ...] = (
    KernelPage("/sign-in", "Sign in", "public"),
    KernelPage("/sign-up", "Sign up", "public"),
    KernelPage("/forgot-password", "Forgot password", "public"),
    KernelPage("/auth/verify", "Verify your email", "public"),
    KernelPage("/auth/link", "Sign in with a link", "public"),
    KernelPage("/auth/reset", "Choose a new password", "public"),
    KernelPage("/auth/invite", "Accept your invite", "public"),
    KernelPage("/auth/email", "Confirm your new email", "public"),
    KernelPage("/auth/email/undo", "Undo the email change", "public"),
    KernelPage("/auth/second-factor/undo", "Remove the new sign-in step", "public"),
    KernelPage("/notifications/unsubscribe", "Unsubscribe", "public"),
    KernelPage("/account", "Your account", "member"),
    KernelPage("/account/profile", "Profile", "member"),
    KernelPage("/account/notifications", "Notifications", "member"),
    KernelPage("/account/activity", "Your activity", "member"),
    KernelPage("/admin", "Dashboard", "admin"),
    KernelPage("/admin/people", "People", "admin"),
    KernelPage("/admin/people/invites", "Invites", "admin"),
    KernelPage("/admin/roles", "Roles", "admin"),
    KernelPage("/admin/activity", "Activity", "admin"),
    KernelPage("/admin/moderation", "Moderation queue", "admin"),
    KernelPage("/admin/moderation/log", "Moderation log", "admin"),
    KernelPage("/admin/trash", "Trash", "admin"),
    KernelPage("/admin/settings", "Settings", "admin"),
    KernelPage("/admin/settings/features", "Features", "admin"),
    KernelPage("/admin/settings/system", "System", "admin"),
    KernelPage("/admin/settings/ai", "AI", "admin"),
    KernelPage("/admin/settings/sign-in", "Sign-in", "admin"),
    KernelPage("/admin/settings/writing", "Writing", "admin"),
    KernelPage("/admin/settings/writing/styles/:id", "Writing style", "admin"),
)

#: Each kernel page's title, by its address.
KERNEL_PAGE_TITLES = {page.path: page.title for page in KERNEL_PAGES}

_CONTROL = re.compile("[" + chr(0) + "-" + chr(31) + chr(127) + "]")


def _has_control(text: str) -> bool:
    return _CONTROL.search(text) is not None


# --- the words --------------------------------------------------------------------------


class Html(str):
    """HTML the builders made, every value in it escaped. Anything else that
    joins a page's words is text, and is escaped there."""

    __slots__ = ()


def _join(children: Iterable[Any]) -> str:
    out = []
    for child in children:
        if child is None:
            continue
        if isinstance(child, Html):
            out.append(str(child))
        elif isinstance(child, str):
            out.append(html.escape(child))
        elif isinstance(child, Iterable):
            out.append(_join(child))
        else:
            out.append(html.escape(str(child)))
    return "".join(out)


def _element(tag: str, children: Iterable[Any]) -> Html:
    return Html(f"<{tag}>{_join(children)}</{tag}>")


def h1(*children: Any) -> Html:
    """The page's one heading."""
    return _element("h1", children)


#: The place a heading is in its page, as a link names it: /docs/install#need.
_PLACE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _heading(tag: str, children: Iterable[Any], place: str | None) -> Html:
    if place is None:
        return _element(tag, children)
    if not _PLACE.fullmatch(place):
        raise ValueError(
            f"{place!r} isn't a heading's place: lowercase letters, digits and single hyphens."
        )
    return Html(f'<{tag} id="{place}">{_join(children)}</{tag}>')


def h2(*children: Any, id: str | None = None) -> Html:
    """`id` is the heading's place in the page, for the links that name it."""
    return _heading("h2", children, id)


def h3(*children: Any, id: str | None = None) -> Html:
    return _heading("h3", children, id)


def p(*children: Any) -> Html:
    return _element("p", children)


def section(*children: Any) -> Html:
    return _element("section", children)


def article(*children: Any) -> Html:
    return _element("article", children)


def ul(*items: Any) -> Html:
    """A list, an `li` for each item that isn't None."""
    return Html(
        "<ul>"
        + "".join(f"<li>{_join([item])}</li>" for item in items if item is not None)
        + "</ul>"
    )


#: Where a link may go: a page of this site (never `//host` or `/\host`), a
#: fragment, an http or https address, an email address or a phone number.
_HREF = re.compile(r"(?:/(?![/\\])|#|https?://[^/\\]|mailto:|tel:)", re.IGNORECASE)


def link(text: Any, href: str) -> Html:
    """A link, or only its words when `href` could go anywhere unsafe."""
    if not _HREF.match(href) or _has_control(href) or href != href.strip():
        return Html(_join([text]))
    return Html(f'<a href="{html.escape(href)}">{_join([text])}</a>')


def time(when: date | datetime, text: Any = None) -> Html:
    """A date or a moment, read by machines from `datetime`; its words are
    `text`, or the date itself."""
    stamp = when.isoformat()
    return Html(
        f'<time datetime="{html.escape(stamp)}">{_join([stamp if text is None else text])}</time>'
    )


_SCHEMES = {"http", "https", "mailto", "tel"}
_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "ol": {"start"},  # a list that starts at 3 (kernel.markdown)
    "time": {"datetime"},
}
#: What `cleaned` keeps of HTML made elsewhere: no h1, the page has its own.
_POST_TAGS = {
    "h2", "h3", "h4", "h5", "h6", "p", "br", "hr", "ul", "ol", "li", "a", "em", "strong",
    "b", "i", "code", "pre", "blockquote", "img", "figure", "figcaption", "table", "thead",
    "tbody", "tr", "th", "td", "time", "section", "article",
}  # fmt: skip
_POSTS = nh3.Cleaner(tags=_POST_TAGS, attributes=_ATTRIBUTES, url_schemes=_SCHEMES, link_rel=None)
#: What the finished words may hold: the same, with the page's h1 and the places
#: its headings are, which a post's never are.
_WORDS = nh3.Cleaner(
    tags=_POST_TAGS | {"h1"},
    attributes=_ATTRIBUTES | {"h2": {"id"}, "h3": {"id"}},
    url_schemes=_SCHEMES,
    link_rel=None,
)


def cleaned(markup: str) -> Html:
    """HTML made elsewhere (a post's Markdown, rendered) cleaned to an
    allowlist: headings from h2, paragraphs, lists, links, emphasis, code,
    quotes, images and tables, with no style, script, event attribute or
    unsafe link."""
    return Html(_POSTS.clean(markup))


# --- what a module answers -----------------------------------------------------------------


def _site_path(path: str) -> bool:
    """A path on this site: one leading slash, never `//host` or a backslash,
    no control characters or spaces at either end."""
    return (
        path.startswith("/")
        and not path.startswith("//")
        and "\\" not in path
        and not _has_control(path)
        and path == path.strip()
    )


#: An absolute http(s) address: a host (and port), then anything but spaces
#: and backslashes.
_ABSOLUTE = re.compile(r"(https?)://[A-Za-z0-9.-]+(?::([0-9]{1,5}))?(?:[/?#][^\s\\]*)?")
_LAST_PORT = 65_535


def _absolute(url: str, *, https_only: bool = False) -> bool:
    found = _ABSOLUTE.fullmatch(url)
    return (
        found is not None
        and not _has_control(url)
        and int(found.group(2) or 0) <= _LAST_PORT
        and (not https_only or found.group(1) == "https")
    )


def _picture(url: str, *, https_only: bool = False) -> bool:
    """An absolute address or a path on this site."""
    return _absolute(url, https_only=https_only) or _site_path(url)


_KIND = re.compile(r"[a-z]+(?:\.[a-z_]+)?")
#: A content type, as kernel.refs' TYPE.
_THING = re.compile(r"[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*")
_MAX_THING = 80


@dataclass(frozen=True)
class Page:
    """One public page: its head, its words and its JSON-LD.

    `words` is the builders' `Html`, or a list of them; any plain text in it
    is escaped. `data` holds JSON-LD objects. `image` is an absolute http(s)
    address or a path on this site, `kind` an Open Graph type (`website`,
    `article`), and `query` the part of the canonical after the path
    (`?page=2`): the page's, never the request's. `thing` names what the
    page is about by its content type and id, as item references do (hook
    11): the parts other modules add about it join its words (`Part`,
    decision 0069). `text` is the thing's own words whole, as `words` are written,
    without its title, its byline or what's around them, for whoever carries them
    elsewhere, such as a feed (decision 0161); None when the page is more than words."""

    title: str
    description: str
    words: Any
    data: Sequence[Mapping[str, Any]] = ()
    image: str | None = None
    kind: str = "website"
    published: date | datetime | None = None
    modified: date | datetime | None = None
    noindex: bool = False
    query: str = ""
    thing: tuple[str, uuid.UUID] | None = None
    text: Any = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "words", Html(_join([self.words])))
        if self.text is not None:
            object.__setattr__(self, "text", Html(_join([self.text])))
        if self.thing is not None and not (
            isinstance(self.thing, tuple)
            and len(self.thing) == 2
            and isinstance(self.thing[0], str)
            and len(self.thing[0]) <= _MAX_THING
            and _THING.fullmatch(self.thing[0])
            and isinstance(self.thing[1], uuid.UUID)
        ):
            raise ValueError(f"{self.thing!r} isn't a thing: (<module>.<entity>, its id).")
        data = tuple(self.data)
        if not all(isinstance(item, Mapping) for item in data):
            raise ValueError("A page's data is JSON-LD objects (dicts).")
        object.__setattr__(self, "data", data)
        if not _KIND.fullmatch(self.kind):
            raise ValueError(f"{self.kind!r} isn't an Open Graph type, such as website or article.")
        if self.query and not (
            self.query.startswith("?")
            and "#" not in self.query
            and not _has_control(self.query)
            and " " not in self.query
        ):
            raise ValueError(f"{self.query!r} isn't a query, such as ?page=2.")
        if self.image and not _picture(self.image):
            raise ValueError(f"{self.image!r} isn't an http(s) address or a path on this site.")


@dataclass(frozen=True)
class Moved:
    """A page that lives somewhere else now: a 301 (or a 302 when not
    `permanent`) to `path`, a path on this site, which may end in a query and
    a fragment. Without a query of its own, the request's query goes with it,
    before the fragment.

    `away` (decision 0154): `path` is an https address on another site, and the
    request's query, which may hold a code meant for this one, stays here."""

    path: str
    permanent: bool = True
    away: bool = False

    def __post_init__(self) -> None:
        if self.away:
            if not _absolute(self.path, https_only=True):
                raise ValueError(f"{self.path!r} isn't an https address.")
        elif not _site_path(self.path):
            raise ValueError(f"{self.path!r} isn't a path on this site.")


@dataclass(frozen=True)
class Entry:
    """A page for the sitemap: its path, when it last changed, and, with a
    title, a link in llms.txt. A `noindex` page is in neither."""

    path: str
    modified: date | datetime | None = None
    title: str | None = None
    description: str | None = None
    noindex: bool = False

    def __post_init__(self) -> None:
        if not _site_path(self.path) or "?" in self.path or "#" in self.path:
            raise ValueError(f"{self.path!r} isn't a path on this site.")


class Pages:
    """What a module answers for its public pages (its `server_copy.py`'s
    `PAGES`), from the same rows its API reads."""

    async def page(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> Page | Moved | None:
        """The page at `path`, which one of the module's `routes.public`
        patterns matched, with that pattern's `:name` parts as `params`.
        None is a 404. A database error is a 503 ("try later")."""
        raise NotImplementedError

    async def sitemap(self, db: AsyncSession) -> Iterable[Entry]:
        """Every public page, for sitemap.xml and llms.txt."""
        return ()


class Part:
    """What a module adds to another module's page about one thing (decision
    0069): its `server_copy.py`'s `PARTS`, asked for the words of each page
    whose `Page.thing` names a thing, while the module is on. Comments gives
    a post's approved comments, so crawlers read them with the post; neither
    module imports the other."""

    async def words(self, db: AsyncSession, type: str, id: uuid.UUID) -> Html | None:
        """The words to add after the page's own, from the builders, or None
        for nothing. A database error leaves them out and the page stands."""
        raise NotImplementedError


_parts: dict[str, Part] = {}


def build_parts(installed: Iterable[InstalledModule]) -> dict[str, Part]:
    """Each module's page part, checked: ValueError, naming the module, for
    one that isn't a `Part`."""
    found: dict[str, Part] = {}
    for module in installed:
        if module.page_parts is None:
            continue
        if not isinstance(module.page_parts, Part):
            raise ValueError(f"{module.id}'s PARTS must be a server_copy.Part.")
        found[module.id] = module.page_parts
    return found


def install_parts(parts: Mapping[str, Part]) -> None:
    _parts.clear()
    _parts.update(parts)


async def with_parts(db: AsyncSession, page: Page, on: Iterable[str]) -> Page:
    """`page` with the words the modules `on` add about its thing, in the
    modules' order, each read in a savepoint: one that fails is logged and
    left out, and the page stands without it."""
    if page.thing is None or not _parts:
        return page
    chosen = frozenset(on)
    added: list[Html] = []
    for module_id, part in _parts.items():
        if module_id not in chosen:
            continue
        try:
            async with db.begin_nested():
                found = await part.words(db, *page.thing)
        except Exception:  # any part's failure leaves the page standing (cubic on #175)
            log.exception(
                "%s's part of the page about %s couldn't be read.", module_id, page.thing[0]
            )
            continue
        if found:
            added.append(Html(_join([found])))
    if not added:
        return page
    return replace(page, words=Html(page.words + "".join(added)))


@dataclass(frozen=True)
class Picture:
    """A picture made for a page: its address, absolute or a path on this site,
    and its size in pixels, so the first link shared draws it at once."""

    url: str
    width: int
    height: int

    def __post_init__(self) -> None:
        if not _picture(self.url):
            raise ValueError(f"{self.url!r} isn't an http(s) address or a path on this site.")
        if not all(isinstance(each, int) and each > 0 for each in (self.width, self.height)):
            raise ValueError("A picture's width and height are whole numbers of pixels.")


class Pictures:
    """The pictures a module makes for pages with none of their own (decision
    0149): its `server_copy.py`'s `PICTURES`, asked while the module is on for
    each page whose `Page.image` is None, before the site's card. `seo` draws one
    from a page's title."""

    async def picture(self, db: AsyncSession, path: str) -> Picture | None:
        """The picture made for the page at `path`, or None for none. A failure
        leaves the page with the site's card."""
        raise NotImplementedError


_pictures: dict[str, Pictures] = {}


def build_pictures(installed: Iterable[InstalledModule]) -> dict[str, Pictures]:
    """Each module's made pictures, checked: ValueError, naming the module, for
    what isn't a `Pictures`."""
    found: dict[str, Pictures] = {}
    for module in installed:
        if module.page_pictures is None:
            continue
        if not isinstance(module.page_pictures, Pictures):
            raise ValueError(f"{module.id}'s PICTURES must be a server_copy.Pictures.")
        found[module.id] = module.page_pictures
    return found


def install_pictures(pictures: Mapping[str, Pictures]) -> None:
    _pictures.clear()
    _pictures.update(pictures)


#: A media type as a `File` names it: no parameters, no capitals.
_MEDIA_TYPE = re.compile(r"[a-z0-9][a-z0-9!#$&^_.+-]{0,126}/[a-z0-9][a-z0-9!#$&^_.+-]{0,126}")
#: What a browser runs as a page: those are `Pages`' to answer.
_PAGES_ARE = frozenset({"text/html", "application/xhtml+xml"})


@dataclass(frozen=True)
class File:
    """A file a module makes when it's asked for (hook 19, decision 0161): its body,
    text as UTF-8, and its media type, such as `application/rss+xml`. Never a page:
    those are `Pages`', with the site's shell around them."""

    body: str | bytes
    media_type: str

    def __post_init__(self) -> None:
        if not isinstance(self.body, str | bytes):
            raise ValueError("A file's body is text or bytes.")
        if not _MEDIA_TYPE.fullmatch(self.media_type) or self.media_type in _PAGES_ARE:
            raise ValueError(
                f"{self.media_type!r} isn't a file's media type, such as application/rss+xml."
            )


@dataclass(frozen=True)
class Alternate:
    """The site's content in another form, as every public page's head names it
    (`<link rel="alternate">`): a feed, for a reader given the page's address."""

    title: str
    path: str
    media_type: str

    def __post_init__(self) -> None:
        if not _site_path(self.path):
            raise ValueError(f"{self.path!r} isn't a path on this site.")
        if not _MEDIA_TYPE.fullmatch(self.media_type):
            raise ValueError(f"{self.media_type!r} isn't a media type.")


class Files:
    """The files a module makes (hook 19, decision 0161): its `server_copy.py`'s
    `MADE_FILES`, for the addresses its module.json's `routes.files` lists. `feeds` answers
    `/feed` with what's new as RSS."""

    async def file(
        self, db: AsyncSession, path: str, params: Mapping[str, str]
    ) -> File | Moved | None:
        """The file at `path`, which one of the module's `routes.files` patterns
        matched, with that pattern's `:name` parts as `params`, for anyone. None is a
        404. A database error is a 503 ("try later")."""
        raise NotImplementedError

    async def alternates(self, db: AsyncSession) -> Sequence[Alternate]:
        """The ones every public page's head names. Asked for each page, so it reads
        little; a failure leaves them out and the page stands."""
        return ()


async def alternates(db: AsyncSession, routes: Routes, on: Iterable[str]) -> list[Alternate]:
    """What the modules `on` name in every public page's head, in the modules' order,
    each asked in a savepoint: one that fails is logged and left out."""
    chosen = frozenset(on)
    found: list[Alternate] = []
    for module_id, files in routes.with_files():
        if module_id not in chosen:
            continue
        try:
            async with db.begin_nested():
                given = list(await files.alternates(db))
        except Exception as error:  # any failure leaves the page without them
            log.warning("%s's alternates couldn't be read (%s).", module_id, type(error).__name__)
            continue
        found += [each for each in given if isinstance(each, Alternate)]
    return found


#: Who asked for an address: a `person`'s browser opening a page, or a `search`
#: engine's crawler.
By = Literal["person", "search"]


class Finder:
    """Where an address the site doesn't have went (hook 17, decision 0154): a
    module's `server_copy.py`'s `MOVED`, asked while the module is on, and only
    once nothing else on the site answers. A page always wins, so a finder can't
    hide one. `redirects` gives the old addresses staff wrote down."""

    async def find(self, db: AsyncSession, path: str, by: By | None) -> Moved | None:
        """Where `path`, decoded and with no query, went, or None. `by` is who's
        asking, when that's a visit: only then may a finder write (that it was
        asked for), in this transaction, which the kernel commits. It's None for
        a module that only reads the site, and for a visitor that says neither.
        A database error is a 503 ("try later"), never a 404."""
        raise NotImplementedError


_finders: dict[str, Finder] = {}


def build_finders(installed: Iterable[InstalledModule]) -> dict[str, Finder]:
    """Each module's finder, checked: ValueError, naming the module, for what
    isn't a `Finder`."""
    found: dict[str, Finder] = {}
    for module in installed:
        if module.moved is None:
            continue
        if not isinstance(module.moved, Finder):
            raise ValueError(f"{module.id}'s MOVED must be a server_copy.Finder.")
        found[module.id] = module.moved
    return found


def install_finders(finders: Mapping[str, Finder]) -> None:
    _finders.clear()
    _finders.update(finders)


async def _went(db: AsyncSession, path: str, on: frozenset[str], by: By | None) -> Looked:
    """What the modules on say of an address nothing answers: the first move, in
    the modules' order, or `none`."""
    for module_id, finder in _finders.items():
        if module_id not in on:
            continue
        try:
            async with db.begin_nested():
                found = await finder.find(db, path, by)
        except (SQLAlchemyError, OSError):
            raise
        except Exception as error:  # one module's fault leaves the address as it was: a 404
            log.warning(
                "%s couldn't say where an address went (%s).", module_id, type(error).__name__
            )
            continue
        if isinstance(found, Moved):
            return Looked("moved", module_id, found, on=on, found=True)
        if found is not None:
            log.warning("%s gave a move that isn't a server_copy.Moved.", module_id)
    return Looked("none", KERNEL, on=on)


async def made_picture(
    db: AsyncSession, page: Page, path: str, on: Iterable[str]
) -> Picture | None:
    """The picture a module `on` made for a page with none of its own, the first
    in the modules' order, each asked in a savepoint: one that fails is logged and
    passed over."""
    if page.image or not _pictures:
        return None
    chosen = frozenset(on)
    for module_id, source in _pictures.items():
        if module_id not in chosen:
            continue
        try:
            async with db.begin_nested():
                found = await source.picture(db, path)
        except Exception as error:  # any failure leaves the page its site's card
            log.warning("%s's picture for a page failed (%s).", module_id, type(error).__name__)
            continue
        if isinstance(found, Picture):
            return found
        if found is not None:
            log.warning("%s gave a page's picture that isn't a server_copy.Picture.", module_id)
    return None


@dataclass(frozen=True)
class SitePages:
    """The site's own pages (`create_app(site=...)`, decision 0048): its
    `backend/app/site/pages.py`'s `SITE_PAGES`. They're always on, with no switch on
    Features, and answer as a module's do: `public` patterns with their
    `pages`, `member` ones in the shell with noindex. At the same rank the
    site's pattern wins over a module's, and the start logs it; a module's
    pattern with more fixed segments still wins.

    `name` heads the site's links in llms.txt."""

    public: tuple[str, ...] = ()
    member: tuple[str, ...] = ()
    pages: Pages | None = None
    name: str = "Pages"


# --- which module answers ----------------------------------------------------------------------


_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+|:[a-z_][a-z0-9_]*")


@dataclass(frozen=True)
class _Pattern:
    module: str
    text: str
    parts: tuple[str, ...]
    member: bool
    #: A way out of the site's emails (`routes.while_off`): it opens with its module off.
    while_off: bool = False
    #: One of its `routes.files`: a file it makes answers, not a page.
    file: bool = False

    @property
    def rank(self) -> int:
        return sum(1 for part in self.parts if not part.startswith(":"))

    def match(self, segments: tuple[str, ...]) -> dict[str, str] | None:
        if len(segments) != len(self.parts):
            return None
        params = {}
        for part, segment in zip(self.parts, segments, strict=True):
            if part.startswith(":"):
                params[part[1:]] = segment
            elif part != segment:
                return None
        return params

    def meets(self, other: _Pattern) -> bool:
        """Whether some address matches both."""
        return len(self.parts) == len(other.parts) and all(
            mine == theirs or mine.startswith(":") or theirs.startswith(":")
            for mine, theirs in zip(self.parts, other.parts, strict=True)
        )


def _parse(module_id: str, text: str, member: bool) -> _Pattern:
    parts = () if text == "/" else tuple(text[1:].split("/"))
    names = [part for part in parts if part.startswith(":")]
    if (
        not text.startswith("/")
        or not all(_SEGMENT.fullmatch(part) and part not in (".", "..") for part in parts)
        or len(names) != len(set(names))
        or (parts and parts[0] in _RESERVED)
        or text in KERNEL_FILES
    ):
        raise ValueError(
            f"{module_id}'s route {text} can't be a page: a path of fixed segments and "
            ":names, with no trailing slash, outside /api, /admin and the kernel's files."
        )
    return _Pattern(module_id, text, parts, member)


@dataclass(frozen=True)
class Match:
    """The module that answers an address, the pattern that matched, its
    `:name` parts, and whether it's a member page or a file the module makes."""

    module: str
    pattern: str
    params: dict[str, str]
    member: bool
    file: bool = False


class Routes:
    """The public and member pages of the modules installed, checked at start."""

    def __init__(
        self,
        patterns: list[_Pattern],
        pages: dict[str, Pages],
        names: dict[str, str],
        files: dict[str, Files] | None = None,
    ) -> None:
        #: Most fixed segments first, the site's before a module's at one rank:
        #: the first match is the one that answers.
        self._patterns = sorted(
            patterns, key=lambda pattern: (-pattern.rank, pattern.module != SITE)
        )
        self._pages = pages
        self._names = names
        self._files = files or {}

    def resolve(self, path: str, on: frozenset[str] | None = None) -> Match | None:
        """The pattern that answers `path`, a path with no trailing slash,
        among the modules `on` (every module installed when None) and the
        site's own, which are always on: a module that's off steps aside, so
        its pattern never keeps an address from a module on whose pattern also
        takes it, but for its `routes.while_off`, a person's way out of the
        site's emails (decision 0159). A kernel page is no module's, so the shell, the sitemap and
        llms.txt all leave it to the kernel; nor is an address with a trailing
        slash, which the shell moves to the one without it (cubic on #79)."""
        if path in KERNEL_PAGE_TITLES or (path != "/" and path.endswith("/")):
            return None
        segments = () if path == "/" else tuple(path[1:].split("/"))
        for pattern in self._patterns:
            stands = on is None or pattern.module in on or pattern.module == SITE
            if not stands and not pattern.while_off:
                continue
            params = pattern.match(segments)
            if params is not None:
                return Match(pattern.module, pattern.text, params, pattern.member, pattern.file)
        return None

    def home_owner(self, on: frozenset[str] | None = None) -> str | None:
        """The module on whose public page `/` is, if any."""
        found = self.resolve("/", on)
        return found.module if found is not None and not found.member else None

    @property
    def owns_home(self) -> bool:
        return self.home_owner() is not None

    def pages_of(self, module_id: str) -> Pages:
        return self._pages[module_id]

    def files_of(self, module_id: str) -> Files:
        return self._files[module_id]

    def with_files(self) -> list[tuple[str, Files]]:
        return sorted(self._files.items())

    def name(self, module_id: str) -> str:
        return self._names.get(module_id, module_id)

    def with_pages(self) -> list[str]:
        return sorted(self._pages)


def _site_patterns(site: SitePages) -> tuple[list[_Pattern], Pages | None]:
    if site.pages is not None and not isinstance(site.pages, Pages):
        raise ValueError("The site's pages must be a server_copy.Pages.")
    if site.public and site.pages is None:
        raise ValueError("The site lists public pages but gives no pages (app/site/pages.py).")
    if site.pages is not None and not site.public:
        raise ValueError("The site gives pages but lists no public pages to answer with them.")
    patterns = [_parse(SITE, text, False) for text in site.public]
    patterns += [_parse(SITE, text, True) for text in site.member]
    return patterns, site.pages


def _while_off(module_id: str, routes: Mapping[str, Any], public: list[str]) -> frozenset[str]:
    """The module's `routes.while_off`, checked: pages that open while it's off."""
    given = routes.get("while_off") or []
    if not isinstance(given, list):
        raise ValueError(f"{module_id}'s routes.while_off is a list of its public routes.")
    for text in given:
        if text not in public:
            raise ValueError(
                f"{module_id}'s routes.while_off names {text!r}, which isn't one of its "
                "public routes."
            )
        if ":" in text:
            raise ValueError(
                f"{module_id}'s {text} can't open while the module is off: a way out is a "
                "fixed address, its token in the query."
            )
    return frozenset(given)


def _module_files(module: InstalledModule, routes: Mapping[str, Any]) -> list[_Pattern]:
    """The patterns of the files the module makes, checked against its `MADE_FILES`."""
    listed = list(routes.get("files") or [])
    if module.files is not None and not isinstance(module.files, Files):
        raise ValueError(f"{module.id}'s MADE_FILES must be a server_copy.Files.")
    if bool(listed) != (module.files is not None):
        raise ValueError(
            f"{module.id}'s module.json lists routes.files, and its server_copy.py gives MADE_FILES, "
            "or neither does."
        )
    found = [replace(_parse(module.id, text, False), file=True) for text in listed]
    for pattern in found:
        if not pattern.parts or pattern.parts[0].startswith(":"):
            raise ValueError(
                f"{module.id}'s file {pattern.text} starts with a fixed segment, such as /feed: "
                "a loose one would take the addresses of pages."
            )
    return found


def build(installed: Iterable[InstalledModule], site: SitePages | None = None) -> Routes:
    """The modules' pages and the site's own, checked: `routes.public` and
    `pages` together, `routes.files` and `files` together, every pattern one the
    kernel can take, and no two
    answering the same address at the same rank, but for the site's against a
    module's, where the site's wins and the log says so. Raises ValueError."""
    patterns: list[_Pattern] = []
    pages: dict[str, Pages] = {}
    names: dict[str, str] = {}
    files: dict[str, Files] = {}
    if site is not None:
        found, site_pages = _site_patterns(site)
        patterns += found
        names[SITE] = site.name
        if site_pages is not None:
            pages[SITE] = site_pages
    for module in installed:
        if module.id == SITE:
            raise ValueError(f"{SITE} names the site's own pages: a module can't take it.")
        routes = module.manifest.raw.get("routes") or {}
        public = list(routes.get("public") or [])
        member = list(routes.get("member") or [])
        names[module.id] = module.manifest.name
        if module.pages is not None and not isinstance(module.pages, Pages):
            raise ValueError(f"{module.id}'s pages must be a server_copy.Pages.")
        if public and module.pages is None:
            raise ValueError(
                f"{module.id} lists public routes but has no pages (its server_copy.py's PAGES)."
            )
        if module.pages is not None and not public:
            raise ValueError(f"{module.id} has pages but no public routes (module.json's routes).")
        if module.pages is not None:
            pages[module.id] = module.pages
        open_still = _while_off(module.id, routes, public)
        patterns += [
            replace(_parse(module.id, text, False), while_off=text in open_still) for text in public
        ]
        patterns += [_parse(module.id, text, True) for text in member]
        patterns += _module_files(module, routes)
        if module.files is not None:
            files[module.id] = module.files
    for pattern in patterns:
        _check_kernel_pages(pattern)
    for number, first in enumerate(patterns):
        for second in patterns[number + 1 :]:
            if first.rank != second.rank or not first.meets(second):
                continue
            if (first.module == SITE) != (second.module == SITE):
                ours, theirs = (first, second) if first.module == SITE else (second, first)
                log.warning(
                    "The site's %s takes the place of %s's %s.",
                    ours.text,
                    theirs.module,
                    theirs.text,
                )
                continue
            raise ValueError(
                f"{first.module}'s {first.text} and {second.module}'s {second.text} answer "
                "the same addresses at the same rank: give one more fixed segments."
            )
    return Routes(patterns, pages, names, files)


_KERNEL_PATTERNS = tuple(
    _Pattern(KERNEL, page.path, tuple(page.path[1:].split("/")), page.access == "member")
    for page in KERNEL_PAGES
)


def _check_kernel_pages(pattern: _Pattern) -> None:
    """Refuses a pattern that takes one of the kernel's pages under the
    kernel's own first segment (`/sign-in`, `/account/:tab`, `/auth/:step`).
    One that starts with a `:name` (`/:slug`) may meet them: the shell and
    the router answer a kernel page first, as the more fixed (change 9)."""
    if not pattern.parts or pattern.parts[0].startswith(":"):
        return
    for page in _KERNEL_PATTERNS:
        if pattern.meets(page):
            raise ValueError(
                f"{pattern.module}'s route {pattern.text} takes the kernel's page {page.text}: "
                "fill the kernel's slots instead (account.section for an account page)."
            )


# --- the site's identity -----------------------------------------------------------------------


def _no_nul(value: str) -> str:
    if chr(0) in value:
        raise ValueError("The text holds a NUL character.")
    return value


class SiteSettings(BaseModel):
    """The site's identity: the settings section `kernel.site`."""

    model_config = ConfigDict(extra="forbid")

    #: The default home page's description, and llms.txt's.
    description: str = Field(default="", max_length=300)
    #: What the site is, for the home page's JSON-LD.
    kind: Literal["Organization", "LocalBusiness", "MusicGroup", "Person"] = "Organization"
    #: An https address or a path on this site.
    logo: str = Field(default="", max_length=2000)
    #: The picture a page without one of its own is shared with.
    card_image: str = Field(default="", max_length=2000)
    #: The site's profiles elsewhere (JSON-LD's sameAs).
    same_as: list[str] = Field(default_factory=list, max_length=20)
    #: llms.txt's summary, after the description.
    llms_summary: str = Field(default="", max_length=2000)
    #: Whether the AI crawlers may read the site (robots.txt).
    ai_crawlers: Literal["allow", "refuse"] = "allow"

    @field_validator("description", "llms_summary")
    @classmethod
    def _text(cls, value: str) -> str:
        return _no_nul(value)

    @field_validator("logo", "card_image")
    @classmethod
    def _pictures(cls, value: str) -> str:
        if value and not _picture(value, https_only=True):
            raise ValueError(f"{value!r} isn't an https address or a path on this site.")
        return value

    @field_validator("same_as")
    @classmethod
    def _profiles(cls, value: list[str]) -> list[str]:
        for given in value:
            if len(given) > 2000 or not _absolute(given):
                raise ValueError(f"{given!r} isn't an http(s) address.")
        return value


@dataclass(frozen=True)
class Identity:
    """The site's name and address (SITE_NAME, SITE_URL) and its saved identity."""

    name: str
    url: str
    description: str = ""
    kind: Literal["Organization", "LocalBusiness", "MusicGroup", "Person"] = "Organization"
    logo: str = ""
    card_image: str = ""
    same_as: tuple[str, ...] = ()
    llms_summary: str = ""
    ai_crawlers: Literal["allow", "refuse"] = "allow"


@dataclass
class _Installed:
    name: str = "MechFrame site"
    url: str = "http://localhost:8000"
    hidden: bool = False
    old_hosts: frozenset[str] = frozenset()


_site = _Installed()


def install(
    *, site_name: str, site_url: str, hidden: bool = False, old_hosts: Iterable[str] = ()
) -> None:
    """The site's name and address, whether it asks search engines to stay away,
    and the names it used to have (OLD_SITE_HOSTS), as `create_app` reads them."""
    _site.name = site_name
    _site.url = site_url.strip().rstrip("/")
    _site.hidden = hidden
    _site.old_hosts = frozenset(old_hosts)


def hidden() -> bool:
    """Whether every answer of this site asks not to be indexed: ROBOTS_NOINDEX, as
    a site not open yet has (decision 0149), and a test copy always (decision 0168)."""
    return _site.hidden or copies.known() is not None


def named() -> Identity:
    """The site's name and address alone, for an answer that reads nothing."""
    return Identity(name=_site.name, url=_site.url)


def own_path(url: str) -> str | None:
    """What a whole address is on this site, its query and fragment kept: the
    site's own name, with `www.` or without, and each it used to have
    (OLD_SITE_HOSTS) are this site. None for one elsewhere (decision 0154)."""
    usual = (None, 80, 443)
    try:
        given, own = urlsplit(url), urlsplit(_site.url)
        ports = given.port, own.port
    except ValueError:  # no address at all, or a port that isn't one
        return None
    host = (given.hostname or "").removeprefix("www.")
    here = host == (own.hostname or "").removeprefix("www.") and (
        ports[0] == ports[1] or (ports[0] in usual and ports[1] in usual)
    )
    if given.scheme not in ("http", "https") or not (here or host in _site.old_hosts):
        return None
    return urlunsplit(("", "", given.path or "/", given.query, given.fragment))


async def identity(db: AsyncSession) -> Identity:
    """The site's identity: its name and address, and the section `kernel.site`."""
    saved = cast(SiteSettings, await settings.for_module(db, SECTION))
    return Identity(
        name=_site.name,
        url=_site.url,
        description=saved.description,
        kind=saved.kind,
        logo=saved.logo,
        card_image=saved.card_image,
        same_as=tuple(saved.same_as),
        llms_summary=saved.llms_summary,
        ai_crawlers=saved.ai_crawlers,
    )


# --- the head ------------------------------------------------------------------------------------


def _encoded(path: str) -> str:
    """A path as a URL writes it: percent-encoded, parentheses too, so it
    can stand in a Markdown link."""
    return quote(path, safe="/!$&'*+,;=:@")


def absolute(url: str, site_url: str) -> str:
    """`url` as an absolute address: an http(s) one as it is, a path on this site."""
    if url.startswith(("https://", "http://")):
        return url
    return f"{site_url}/{url.lstrip('/')}"


def _attr(value: str) -> str:
    return html.escape(value, quote=True)


#: JSON's escapes for the characters that could end a script block or start
#: markup in it, so no value can close the tag.
_JSON_SAFE = {ord("<"): chr(92) + "u003c", ord(">"): chr(92) + "u003e", ord("&"): chr(92) + "u0026"}


def json_ld(data: Mapping[str, Any]) -> str:
    """One JSON-LD object as a data block no value can close."""
    text = json.dumps(data, ensure_ascii=False).translate(_JSON_SAFE)
    return f'<script type="application/ld+json">{text}</script>'


def _stamp(when: date | datetime) -> str:
    if isinstance(when, datetime) and when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when.isoformat()


def address(page: Page, path: str, site: Identity) -> str:
    """A page's canonical: its own address, absolute, with its own query."""
    return site.url + _encoded(path) + page.query


def head(
    page: Page,
    path: str,
    site: Identity,
    made: Picture | None = None,
    others: Iterable[Alternate] = (),
) -> str:
    """A page's head tags, every value escaped and every URL absolute. `made` is
    the picture a module made for it, for a page with none of its own: marked
    `data-made`, so the web app leaves it there (`<Seo>`, decision 0149). `others`
    are the site's feeds and the like, the same on every page (decision 0161)."""
    url = address(page, path, site)
    if page.image:
        made = None
    image = page.image or (made.url if made else site.card_image)
    tags = [f"<title>{_attr(page.title)}</title>"]
    if page.description:
        tags.append(f'<meta name="description" content="{_attr(page.description)}" />')
    if page.noindex:
        tags.append('<meta name="robots" content="noindex" />')
    tags += [
        f'<link rel="canonical" href="{_attr(url)}" />',
        *(
            f'<link rel="alternate" type="{_attr(each.media_type)}" title="{_attr(each.title)}" '
            f'href="{_attr(absolute(_encoded(each.path), site.url))}" />'
            for each in others
        ),
        f'<meta property="og:title" content="{_attr(page.title)}" />',
    ]
    if page.description:
        tags.append(f'<meta property="og:description" content="{_attr(page.description)}" />')
    tags += [
        f'<meta property="og:url" content="{_attr(url)}" />',
        f'<meta property="og:type" content="{_attr(page.kind)}" />',
    ]
    if image:
        mark = " data-made" if made else ""
        tags.append(
            f'<meta property="og:image" content="{_attr(absolute(image, site.url))}"{mark} />'
        )
    if made:
        tags += [
            f'<meta property="og:image:width" content="{made.width}" />',
            f'<meta property="og:image:height" content="{made.height}" />',
        ]
    tags += [
        f'<meta property="og:site_name" content="{_attr(site.name)}" />',
        f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}" />',
    ]
    if page.published is not None:
        tags.append(
            f'<meta property="article:published_time" content="{_stamp(page.published)}" />'
        )
    if page.modified is not None:
        tags.append(f'<meta property="article:modified_time" content="{_stamp(page.modified)}" />')
    tags += [json_ld(item) for item in page.data]
    return "\n    ".join(tags)


def plain_head(title: str, site: Identity) -> str:
    """The head of an answer that isn't a page to index (a 404, a member or
    admin page, a 503): its title, noindex and the site's name."""
    return "\n    ".join(
        [
            f"<title>{_attr(title)}</title>",
            '<meta name="robots" content="noindex" />',
            f'<meta property="og:site_name" content="{_attr(site.name)}" />',
        ]
    )


def words(page: Page) -> str:
    """A page's words, cleaned to the allowlist whatever made them."""
    return _WORDS.clean(str(page.words))


def home(site: Identity) -> Page:
    """The kernel's home page, until a module declares `/`: the site's name,
    its description, and the site as an Organization (or the kind it is)."""
    found: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": site.kind,
        "name": site.name,
        "url": site.url + "/",
    }
    if site.description:
        found["description"] = site.description
    if site.logo:
        found["image" if site.kind == "Person" else "logo"] = absolute(site.logo, site.url)
    if site.same_as:
        found["sameAs"] = list(site.same_as)
    return Page(
        site.name,
        site.description,
        [h1(site.name), p(site.description) if site.description else None],
        data=(found,),
    )


# --- the kernel's files -------------------------------------------------------------------------


async def entries(db: AsyncSession, routes: Routes, on: frozenset[str]) -> list[tuple[str, Entry]]:
    """Every page the sitemap and llms.txt list, by module: the kernel's home
    page while neither the site nor a module on owns `/`, then the site's
    entries and each module on's that aren't `noindex` and that its own
    public pattern answers among the modules on."""
    found: list[tuple[str, Entry]] = []
    # Only while nothing answers `/`: a member home page (the shell, noindex) is
    # no place for the kernel's (CodeRabbit on #92).
    if routes.resolve("/", on) is None:
        found.append((KERNEL, Entry("/")))
    owners = routes.with_pages()
    for module_id in sorted(owners, key=lambda owner: owner != SITE):
        if module_id not in on and module_id != SITE:
            continue
        for entry in await routes.pages_of(module_id).sitemap(db):
            answers = routes.resolve(entry.path, on)
            if (
                entry.noindex
                or answers is None
                or answers.module != module_id
                or answers.member
                or answers.file
            ):
                continue
            found.append((module_id, entry))
    return found


def sitemap_xml(found: Sequence[tuple[str, Entry]], site_url: str) -> str:
    """sitemap.xml: the first 50,000 entries, absolute, with lastmod."""
    if len(found) > MAX_SITEMAP:
        log.warning(
            "The sitemap has %s addresses; it lists the first %s.",
            f"{len(found):,}",
            f"{MAX_SITEMAP:,}",
        )
        found = found[:MAX_SITEMAP]
    lines = []
    for _module, entry in found:
        lastmod = f"<lastmod>{_stamp(entry.modified)}</lastmod>" if entry.modified else ""
        lines.append(
            f"  <url><loc>{xml_escape(site_url + _encoded(entry.path))}</loc>{lastmod}</url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(line + "\n" for line in lines)
        + "</urlset>\n"
    )


#: What robots.txt closes: the admin, anchored so a public `/administration`
#: stays open, and the API. Member pages stay open: their shell says noindex,
#: which a crawler can only read if it may fetch the page, and a wildcard rule
#: for them would also close any public page sharing their prefix
#: (CodeRabbit on #73).
_CLOSED = ("Disallow: /admin$", "Disallow: /admin/", "Disallow: /admin?", "Disallow: /api/")


def robots_txt(site: Identity) -> str:
    """robots.txt: the site open to every crawler but the admin and the API.
    The AI crawlers get a group of their own (a crawler obeys only the group
    that names it), with the same rules, or `Disallow: /` while the site
    refuses them."""
    closed = list(_CLOSED)
    lines = ["User-agent: *", "Allow: /", *closed, ""]
    lines.append("# The AI crawlers, by name: the site's own choice (kernel.site, ai_crawlers).")
    lines += [f"User-agent: {agent}" for agent in AI_CRAWLERS]
    lines += ["Disallow: /"] if site.ai_crawlers == "refuse" else ["Allow: /", *closed]
    lines += ["", f"Sitemap: {site.url}/sitemap.xml", ""]
    return "\n".join(lines)


def _line(text: str) -> str:
    return " ".join(text.split())


def _label(text: str) -> str:
    return _line(text).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def llms_txt(found: Sequence[tuple[str, Entry]], routes: Routes, site: Identity) -> str:
    """llms.txt (llmstxt.org): the site's name, description and summary, then
    a section per module of its titled pages, at most 500 links."""
    out = [f"# {_line(site.name)}", ""]
    if site.description:
        out += [f"> {_line(site.description)}", ""]
    if site.llms_summary.strip():
        out += [site.llms_summary.strip(), ""]
    sections: dict[str, list[str]] = {}
    links = 0
    for module_id, entry in found:
        if not entry.title:
            continue
        if links == MAX_LLMS_LINKS:
            break
        line = f"- [{_label(entry.title)}]({site.url}{_encoded(entry.path)})"
        if entry.description:
            line += f": {_line(entry.description)}"
        sections.setdefault(module_id, []).append(line)
        links += 1
    for module_id, lines in sections.items():
        out += [f"## {_line(routes.name(module_id))}", "", *lines, ""]
    return "\n".join(out).rstrip("\n") + "\n"


# --- a link preview (decision 0067) --------------------------------------------------------------


@dataclass(frozen=True)
class Preview:
    """What a link to a public thing shows where it's shared: the address,
    absolute; its own title, as search shows it (the page's <title> may add the
    site's name); the description and image its page's head tags give, the
    image absolute: the page's own, else one a module made for it, else the
    site's social card, else None; `image_from` says which, as `Read`'s does. `text`
    is the thing's own words whole, cleaned, when its page says which they are
    (`Page.text`, decision 0161)."""

    url: str
    title: str
    description: str
    image: str | None
    image_from: Literal["page", "made", "site"] | None = None
    text: Html | None = None


@dataclass
class _Served:
    routes: Routes | None = None
    on: Callable[[AsyncSession], Awaitable[frozenset[str]]] | None = None
    root: Path | None = None


_served = _Served()


def serve(
    routes: Routes,
    on: Callable[[AsyncSession], Awaitable[frozenset[str]]],
    root: Path | None = None,
) -> None:
    """The pages, the module switches and the built app's folder that `preview`,
    `listed` and `read` use, as the shell answers them (`shell.install`, and
    `create_worker(site=)` in a jobs worker of its own)."""
    _served.routes = routes
    _served.on = on
    _served.root = root


def routes() -> Routes | None:
    """The route table the app was started with, `app.state.public_routes`, for
    code no request reaches: a page back from the trash asks who has its address
    now (`kernel.revisions`). None in a process that serves no pages."""
    return _served.routes


async def preview(db: AsyncSession, content_type: str, content_id: uuid.UUID) -> Preview | None:
    """The link preview of a public thing, named by its content type and id
    (`blog.post`): its path from the type's search source, then its page from
    the module that answers that path, as the shell would answer it now.
    None for a type nobody searches, a thing that isn't public, a module
    that's off, or a path that answers a move or a 404. A module shares
    another's content through this, importing nothing of it (`social`)."""
    from kernel import search  # search's own imports reach this module at the start

    if _served.routes is None or _served.on is None:
        return None
    # The thing's own module, `<id>` of `<id>.<entity>`, must be on and must
    # answer its path: another module's page there is no preview of it (CodeRabbit on #152).
    owner = content_type.split(".", 1)[0]
    on = await _served.on(db)
    if owner not in on:
        return None
    doc = await search.public_document(db, content_type, content_id)
    if doc is None:
        return None
    match = _served.routes.resolve(doc.path, on)
    if match is None or match.member or match.file or match.module != owner:
        return None
    found = await _served.routes.pages_of(match.module).page(db, doc.path, match.params)
    if not isinstance(found, Page):
        return None
    made = await made_picture(db, found, doc.path, on)
    image = found.image or (made.url if made else (await identity(db)).card_image)
    return Preview(
        url=_site.url + _encoded(doc.path) + found.query,
        # The thing's own title, as search shows it: the page's <title> may add the site's name.
        title=doc.title,
        description=found.description,
        image=absolute(image, _site.url) if image else None,
        image_from=("page" if found.image else "made" if made else "site") if image else None,
        text=cleaned(found.text) if found.text else None,
    )


# --- the whole site, for a module that looks at every page (decision 0149) ------------------------


class NotServed(RuntimeError):
    """This process wasn't told the site's pages: a jobs worker of its own whose
    `app/worker.py` doesn't give `create_worker` its `site`."""


def leaves(path: str) -> bool:
    """Whether a path could name another host or break a header: `//`, a
    backslash or a control character."""
    trimmed = path.rstrip("/") or "/"
    return "//" in trimmed or "\\" in path or _has_control(path)


def app_file(root: Path, full_path: str) -> Path | None:
    """The file `full_path` names inside the built app, or None: never
    anything outside it, a folder, the shell itself, or a source map, which
    holds the site's own code (decision 0166): looked for in the file that was
    found, since an address may name one in more ways than its own."""
    if not full_path:
        return None
    try:
        base = root.resolve()
        found = (base / full_path).resolve()
        if (
            found.is_relative_to(base)
            and found.is_file()
            and found.suffix.casefold() != ".map"
            and str(found).casefold() != str(base / "index.html").casefold()
        ):
            return found
    except (OSError, ValueError):  # a NUL, or a name the system can't take
        pass
    return None


@dataclass(frozen=True)
class Looked:
    """Who answers an address, and with what, before it's written out: `page` (its
    `answer`), `moved` (its `answer`), `made` (a file a module makes, its `answer`),
    `home` (the kernel's home page), `file` (one of the built app's),
    `slash` (the address without its trailing slash answers), `plain` (the app's
    shell, titled `title`, kept out of search: the kernel's own pages, a member's,
    the admin's) or `none`."""

    kind: Literal["page", "moved", "made", "home", "file", "slash", "plain", "none"]
    owner: str | None = None
    answer: Page | Moved | File | None = None
    file: Path | None = None
    title: str = ""
    on: frozenset[str] = frozenset()
    #: The move is one a module's `Finder` gave: nothing on the site answers here.
    found: bool = False


async def look(
    db: AsyncSession,
    path: str,
    *,
    routes: Routes,
    root: Path | None,
    on: Callable[[], Awaitable[frozenset[str]]],
    by: By | None = None,
) -> Looked:
    """What answers `path`, decoded and with no query: the one list the shell and
    `read` both follow (`kernel.shell`'s docstring has it in order). A module's own
    failure, a database error included, goes through to the caller. `by` is who's
    visiting, for the modules asked where an address went; a reader gives none."""
    if leaves(path):
        return Looked("none")
    if root is not None and (found := app_file(root, path[1:])) is not None:
        return Looked("file", file=found)
    if path != "/" and path.endswith("/"):
        return Looked("slash")
    if (title := KERNEL_PAGE_TITLES.get(path)) is not None:
        return Looked("plain", KERNEL, title=title)
    if path == "/admin" or path.startswith("/admin/"):
        return Looked("plain", KERNEL, title="Admin")
    switched_on = await on()
    match = routes.resolve(path, switched_on)  # one that's off steps aside
    if match is None:
        if path == "/":
            return Looked("home", KERNEL, on=switched_on)
        return await _went(db, path, switched_on, by)
    if match.member:
        return Looked("plain", match.module, on=switched_on)
    answer: Page | Moved | File | None
    if match.file:
        answer = await routes.files_of(match.module).file(db, path, match.params)
    else:
        answer = await routes.pages_of(match.module).page(db, path, match.params)
    if answer is None:
        went = await _went(db, path, switched_on, by)
        return went if went.found else replace(went, owner=match.module)
    kind: Literal["moved", "made", "page"] = (
        "moved" if isinstance(answer, Moved) else "made" if match.file else "page"
    )
    return Looked(kind, match.module, answer, on=switched_on)


@dataclass(frozen=True)
class Listed:
    """A page sitemap.xml lists: its path, whose it is (a module's id, `site` or
    `kernel`), what that's called, and when it last changed."""

    path: str
    owner: str
    owner_name: str
    modified: date | datetime | None = None


@dataclass(frozen=True)
class Read:
    """What the site answers a visitor who hasn't signed in, at an address on it.

    `kind`: `page`, one of its public pages, with the rest of these fields; `file`,
    a file of the built app or one a module makes; `closed`, a page of the kernel's, a member's or the
    admin's, which opens but holds nothing to read; `moved`, to `to`; `none`, a
    404; `failed`, an address whose page couldn't be made (503 when its rows can't
    be read, else 500)."""

    kind: Literal["page", "file", "closed", "moved", "none", "failed"]
    status: int
    #: Whose address it is: a module's id, `site` or `kernel`.
    owner: str | None = None
    #: Where a move goes: a path on this site, with any query and fragment, or an
    #: https address when it's `away`.
    to: str | None = None
    #: The move goes to another site.
    away: bool = False
    #: The move is one a module's `Finder` gave: the site has nothing here itself.
    found: bool = False
    #: The page as its module gives it, what other modules add among its words.
    page: Page | None = None
    #: Its words as they're served: HTML, cleaned.
    words: str = ""
    #: Its canonical, absolute.
    url: str = ""
    #: The picture it's shared with, absolute, and where that's from: the page's
    #: own, one a module `made` for it, or the `site`'s card.
    image: str | None = None
    image_from: Literal["page", "made", "site"] | None = None


def _serving() -> tuple[Routes, Callable[[AsyncSession], Awaitable[frozenset[str]]]]:
    if _served.routes is None or _served.on is None:
        raise NotServed(
            "This process wasn't given the site's pages. A jobs worker of its own needs "
            "create_worker(site=SITE_PAGES) in app/worker.py."
        )
    return _served.routes, _served.on


async def listed(db: AsyncSession) -> list[Listed]:
    """Every page sitemap.xml lists now, in its order, at most 50,000, each address
    once. `NotServed` in a process that wasn't given the site's pages."""
    routes, on = _serving()
    found: dict[str, Listed] = {}
    for owner, entry in await entries(db, routes, await on(db)):
        if len(found) == MAX_SITEMAP:
            break
        found.setdefault(entry.path, Listed(entry.path, owner, routes.name(owner), entry.modified))
    return list(found.values())


async def read(db: AsyncSession, path: str, *, whole: bool = True) -> Read:
    """What the site answers now at `path`, decoded and with no query or fragment,
    read in a savepoint: a page that fails is `failed`, logged by its error's type,
    and `db` is still good. `NotServed` as `listed`. Not `whole`, a page is said to
    be there and its words and picture aren't made, for a caller that asks nothing
    more of it."""
    routes, on = _serving()

    async def switches() -> frozenset[str]:
        return await on(db)

    if not path.startswith("/"):
        return Read("none", 404)
    try:
        async with db.begin_nested():
            found = await look(db, path, routes=routes, root=_served.root, on=switches)
            if found.kind == "home" or isinstance(found.answer, Page):
                return (
                    await _read_page(db, path, found) if whole else Read("page", 200, found.owner)
                )
    except Exception as error:  # any page's failure is what's being asked about
        log.warning("The page at %s couldn't be read (%s).", path, type(error).__name__)
        return Read("failed", 503 if isinstance(error, SQLAlchemyError | OSError) else 500)
    if isinstance(found.answer, Moved):
        status = 301 if found.answer.permanent else 302
        return Read(
            "moved",
            status,
            found.owner,
            to=found.answer.path,
            away=found.answer.away,
            found=found.found,
        )
    if found.kind == "slash":
        return Read("moved", 301, to=path.rstrip("/"))
    if found.kind == "file":
        return Read("file", 200)
    if found.kind == "made":
        return Read("file", 200, found.owner)
    if found.kind == "plain":
        return Read("closed", 200, found.owner)
    return Read("none", 404, found.owner)


async def _read_page(db: AsyncSession, path: str, found: Looked) -> Read:
    site = await identity(db)
    page = found.answer if isinstance(found.answer, Page) else home(site)
    page = await with_parts(db, page, found.on)
    made = await made_picture(db, page, path, found.on)
    image = page.image or (made.url if made else site.card_image)
    source: Literal["page", "made", "site"] = "page" if page.image else "made" if made else "site"
    return Read(
        "page",
        200,
        found.owner,
        page=page,
        words=words(page),
        url=address(page, path, site),
        image=absolute(image, site.url) if image else None,
        image_from=source if image else None,
    )


async def editors(db: AsyncSession, paths: Iterable[str]) -> dict[str, str]:
    """Where in the admin each of these pages is written, for those that say: the
    thing site search finds at the path, and its editor's address
    (`revisions.Source.link`). A page written in the site's code has none."""
    from kernel import revisions, search

    sources = await revisions.on(db)
    links = {}
    for path, (kind, ident) in (await search.at(db, paths)).items():
        source = sources.get(kind)
        if source is not None and source.link is not None:
            links[path] = source.link.replace("{id}", str(ident))
    return links
