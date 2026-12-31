"""What a page points at (contract §3): the links and the pictures among its words
as a visitor gets them, and which addresses are checked at all."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Final, Literal
from urllib.parse import urljoin

import httpx

from kernel import server_copy, storage
from link_check.models import MAX_ADDRESS

#: The words kept of a link's own.
MAX_SAYS: Final = 200
#: What the site answers that no page is behind.
_FILES: Final = frozenset({"/sitemap.xml", "/robots.txt", "/llms.txt"})

Kind = Literal["link", "picture", "share"]


@dataclass(frozen=True)
class Place:
    """An address to check: a path on this site, or another site's whole address."""

    address: str
    inside: bool


@dataclass(frozen=True)
class Found:
    place: Place
    kind: Kind
    says: str


@dataclass
class _Reader(HTMLParser):
    """Reads the kernel's cleaned words (`server_copy.words`), whose tags close and
    whose links hold no link."""

    found: list[tuple[str, Kind, str]] = field(default_factory=list)
    _href: str | None = None
    _says: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__(convert_charrefs=True)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "a":
            self._href, self._says = given.get("href"), []
        elif tag == "img":
            alt = given.get("alt") or ""
            self._says.append(alt)
            if src := given.get("src"):
                self.found.append((src, "picture", alt))

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._says.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.found.append((self._href, "link", "".join(self._says)))
            self._href = None


def _bucket() -> str | None:
    """Where the site's public files are, for a host that has them under its own name."""
    try:
        return storage.public_url("x")[:-1]
    except storage.StorageNotConfigured:
        return None


def place(raw: str, *, page: str, site: str) -> Place | None:
    """The address `raw` stands for on the page at `page`, or None for one that isn't
    checked: a mail address or a number, a place in the same page, the site's API."""
    raw = raw.strip()
    if not raw or raw.startswith("#"):
        return None
    try:
        url = httpx.URL(urljoin(page, raw)).copy_with(fragment=None)
    except (httpx.InvalidURL, ValueError):
        return None
    # `raw_host` throughout: `host` raises for a name `idna` won't spell out, an emoji's,
    # which a browser opens.
    if url.scheme not in ("http", "https") or not url.raw_host:
        return None
    own, bucket = httpx.URL(site), _bucket()
    kept = bucket is not None and str(url).startswith(bucket)
    if (url.raw_host, url.port) == (own.raw_host, own.port) and not kept:
        path = url.path or "/"
        if path == "/api" or path.startswith("/api/") or path in _FILES or "\x00" in path:
            return None
        found = Place(path, True)
    else:
        # `https://other.example` and the same with its slash are one address.
        found = Place(str(url if url.path != "/" else url.copy_with(path="/")), False)
    return found if len(found.address.encode()) <= MAX_ADDRESS else None


def read(given: server_copy.Read, *, site: str) -> list[Found]:
    """What a page points at, each address once for each way it's used, in the page's
    own order. Nothing for one that isn't a page."""
    if given.page is None:
        return []
    reader = _Reader()
    reader.feed(given.words)
    reader.close()
    raws = list(reader.found)
    if given.image is not None and given.image_from == "page":
        raws.append((given.image, "share", ""))
    found: dict[tuple[Place, Kind], str] = {}
    for raw, kind, said in raws:
        where = place(raw, page=given.url, site=site)
        if where is None:
            continue
        says = " ".join(said.replace("\x00", "").split())[:MAX_SAYS]
        found[where, kind] = found.get((where, kind)) or says
    return [Found(where, kind, says) for (where, kind), says in found.items()]
