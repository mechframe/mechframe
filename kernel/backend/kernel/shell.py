"""The built web app, served from the site's own origin, and what every
address outside the API answers (SPEC.md section 9, decision 0041).

Ported from VybeSite's `spa.py`: the behavior, not the code.

**WEB_DIST** is the built web app's folder. Its `index.html` is the shell:
read once at start, and refused at start without the `page-head` and
`page-body` markers (`<!-- page-head -->...<!-- /page-head -->` in its head,
`<!-- page-body --><!-- /page-body -->` inside the app's root). Unset, the
kernel's own minimal shell is used: no scripts, the same markers. A shell
whose `<html>` offers light and dark gains one small script ahead of its head
tags (`kernel.color_scheme`).

**What an address answers**, in this order (`answer`):

1. An address that could leave the site (`//host`, a backslash, a control
   character): 404.
2. A real file in WEB_DIST: the file. `/assets/*` is sent
   `public, max-age=31536000, immutable` (a build names new files). **Only a
   file inside the folder is ever served:** the path is resolved first, so
   `..`, an encoded `..` or `/`, an absolute path or a symlink can't reach
   outside it, and `index.html` is only ever an answer, never a file.
3. A trailing slash (not `/`): 301 without it, the query kept.
4. One of the kernel's own pages (`server_copy.KERNEL_PAGES`): the shell,
   noindex, "{title} · {name}", whatever module pattern also takes it.
   Anything else under `/admin`: the shell, noindex, "Admin · {name}". The
   app decides who sees what there.
5. A module's page (`kernel.server_copy`): its head, words and JSON-LD; a
   `Moved` is a 301 or 302; None, or the module off, is a 404. A file a
   module makes (`server_copy.Files`, decision 0161), such as a feed: its body
   as its own type, with an ETag, and a 304 to a reader that has it. A member
   page is the shell, noindex, titled by the site's name, with no words.
   `/` with no module on owning it is the kernel's home page.
6. Where a module says the address went (`server_copy.Finder`, decision 0154),
   asked only now that nothing here has it: a 301 a browser keeps an hour, so
   one written wrong can be put right.
7. Anything else: 404, the shell, noindex, "Page not found · {name}", so the
   app renders its own 404 page.

A page whose rows can't be read answers **503 with Retry-After** ("try
later"), never a 404 for a page that may exist. The shell is sent
`Cache-Control: no-cache`, so a browser checks for a new build each visit.

**`/api/...` that no route answers** never reaches here: the catch-all
doesn't match it, so it stays a 404 `kernel.not_found` as problem JSON, and a
route asked with the wrong method stays a 405.

**HEAD** is answered as GET, without the body (`HeadAsGet`), outside the
API, whose routes say for themselves whether they answer it: FastAPI routes
take only the methods they name.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.convertors import Convertor, register_url_convertor
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kernel import color_scheme, server_copy
from kernel.access import public
from kernel.db import get_db
from kernel.modules import ModuleRegistry

log = logging.getLogger(__name__)

#: The comments the head tags and the page's words go between.
HEAD_START = "<!-- page-head -->"
HEAD_END = "<!-- /page-head -->"
BODY_START = "<!-- page-body -->"
BODY_END = "<!-- /page-body -->"

#: How long a browser keeps a move a module's finder gave: a wrong one is put right soon.
KEEP_MOVED = "max-age=3600"
#: The search engines' crawlers that a site's old addresses are kept alive for.
_SEARCH = re.compile(r"Googlebot|bingbot|DuckDuckBot|Applebot|YandexBot|Baiduspider", re.I)

#: For the build's hashed files. A new build names new files, so a file under
#: /assets never changes and a browser may keep it a year without asking.
IMMUTABLE = "public, max-age=31536000, immutable"
#: How long a 503 asks a crawler to wait, in seconds.
RETRY_AFTER = "60"

#: The shell while WEB_DIST is unset: no scripts, the same markers.
MINIMAL = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    {HEAD_START}
    {HEAD_END}
  </head>
  <body>
    <div id="root">{BODY_START}{BODY_END}</div>
  </body>
</html>
"""

#: Types sent for the build's files, whatever the system's own table says
#: (Windows' can call JavaScript text/plain, which nosniff then refuses).
_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".woff2": "font/woff2",
}


class Shell:
    """The app's shell, with its markers checked."""

    def __init__(self, text: str, root: Path | None = None) -> None:
        for start, end in ((HEAD_START, HEAD_END), (BODY_START, BODY_END)):
            first = text.find(start)
            if first < 0 or text.find(end, first + len(start)) < 0:
                raise ValueError(f"WEB_DIST's index.html has no {start} ... {end} markers.")
        #: The script a site that offers light and dark starts with; None for any other site.
        self.script = color_scheme.SCRIPT if color_scheme.offered(text) else None
        if self.script is not None:
            text = text.replace(HEAD_START, f"<script>{self.script}</script>\n    {HEAD_START}", 1)
        self.text = text
        #: The built app's folder, resolved; None for the minimal shell.
        self.root = root

    @classmethod
    def load(cls, web_dist: str) -> Shell:
        """WEB_DIST's index.html, or the minimal shell when it's unset.
        Raises ValueError for a folder that isn't one, a shell without its
        markers, or one that offers light and dark by halves."""
        if not web_dist.strip():
            return cls(MINIMAL)
        root = Path(web_dist.strip()).resolve()
        if not root.is_dir():
            raise ValueError(f"WEB_DIST ({web_dist}) isn't a folder.")
        index = root / "index.html"
        if not index.is_file():
            raise ValueError(f"WEB_DIST ({web_dist}) has no index.html.")
        return cls(index.read_text("utf-8"), root)

    def render(self, head: str, words: str) -> str:
        """The shell with `head` between its head markers and `words`, in a
        `<div data-server-copy>`, between its body markers."""
        text = _between(self.text, HEAD_START, HEAD_END, f"\n    {head}\n    ")
        return _between(
            text, BODY_START, BODY_END, f"<div data-server-copy>{words}</div>" if words else ""
        )


def _between(text: str, start: str, end: str, inside: str) -> str:
    first = text.index(start) + len(start)
    return text[:first] + inside + text[text.index(end, first) :]


class HeadAsGet:
    """Routes a HEAD request outside the API as a GET and drops the body from
    the answer, so a page, a file or a kernel file answers HEAD with exactly
    the headers GET gets."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "HEAD" or _is_api(scope["path"]):
            await self.app(scope, receive, send)
            return

        async def headers_only(message: Message) -> None:
            if message["type"] == "http.response.body":
                message = {**message, "body": b""}
            await send(message)

        inner = {**scope, "method": "GET"}
        await self.app(inner, receive, headers_only)
        if "route" in inner:  # so the access log names the route a HEAD took
            scope["route"] = inner["route"]


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


class _Page(Convertor[str]):
    """Any path but /api and below, which stay the API's 404 and 405."""

    regex = "(?!api(?:/|$)).*"

    def convert(self, value: str) -> str:
        return value

    def to_string(self, value: str) -> str:
        return value


register_url_convertor("mechframe_page", _Page())


# --- the answers --------------------------------------------------------------------------------


def _html(text: str, status: int, headers: dict[str, str] | None = None) -> HTMLResponse:
    return HTMLResponse(
        text, status_code=status, headers={"Cache-Control": "no-cache", **(headers or {})}
    )


def _plain(
    built: Shell, title: str, status: int, headers: dict[str, str] | None = None
) -> HTMLResponse:
    site = server_copy.named()
    return _html(built.render(server_copy.plain_head(title, site), ""), status, headers)


def _unavailable(built: Shell) -> HTMLResponse:
    return _plain(built, server_copy.named().name, 503, {"Retry-After": RETRY_AFTER})


def _busy() -> Response:
    """A kernel file whose rows can't be read: "try later"."""
    return PlainTextResponse(
        "", status_code=503, headers={"Retry-After": RETRY_AFTER, "Cache-Control": "no-cache"}
    )


def _page(
    built: Shell,
    page: server_copy.Page,
    path: str,
    site: server_copy.Identity,
    made: server_copy.Picture | None,
    others: list[server_copy.Alternate],
) -> HTMLResponse:
    head = server_copy.head(page, path, site, made, others)
    return _html(built.render(head, server_copy.words(page)), 200)


def _file(found: Path, full_path: str) -> FileResponse:
    headers = {"Cache-Control": IMMUTABLE} if full_path.startswith("assets/") else None
    return FileResponse(found, media_type=_TYPES.get(found.suffix.lower()), headers=headers)


def _made(file: server_copy.File, request: Request) -> Response:
    """A file a module made (decision 0161). A reader that asks again and again, as a
    feed's do, says which it has: the same one is a 304 with nothing in it."""
    body = file.body.encode() if isinstance(file.body, str) else file.body
    kind = f"{file.media_type}; charset=utf-8" if isinstance(file.body, str) else file.media_type
    # Weak: a proxy may send it compressed, and it's the same file all the same.
    tag = f'W/"{hashlib.sha256(kind.encode() + body).hexdigest()[:32]}"'
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    held = {each.strip() for each in request.headers.get("if-none-match", "").split(",")}
    if held & {tag, tag.removeprefix("W/"), "*"}:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=kind, headers=headers)


def _by(request: Request) -> server_copy.By | None:
    """Who's visiting: a browser opening a page says so (Fetch Metadata), and a search
    engine's crawler gives its name. Anything else, such as a scanner looking for a way
    in, is nobody's visit. Either can be made up, so it's only ever counted."""
    if "prefetch" in request.headers.get("sec-purpose", ""):  # nobody has opened it yet
        return None
    if _SEARCH.search(request.headers.get("user-agent", "")):
        return "search"
    return "person" if request.headers.get("sec-fetch-dest") == "document" else None


async def _on(request: Request, db: AsyncSession) -> frozenset[str]:
    """The modules on; unread, the last set this process read."""
    registry: ModuleRegistry = request.app.state.modules
    try:
        return await registry.on(db)
    except (SQLAlchemyError, OSError) as error:
        log.warning(
            "Couldn't read which modules are switched off (%s); answering with the last set read.",
            type(error).__name__,
        )
        # A failed statement leaves PostgreSQL's transaction aborted, and the page's own
        # read comes next on this session. Nothing else has been read on it yet, so
        # rolling back loses nothing (CodeRabbit on #73).
        try:
            await db.rollback()
        except (SQLAlchemyError, OSError):
            log.warning("Couldn't roll back after the failed read; the page read may fail too.")
        return registry.on_cached()


async def _identity(db: AsyncSession) -> server_copy.Identity:
    """The site's identity; unread, its name and address alone, so a page
    whose own rows were read still answers."""
    try:
        return await server_copy.identity(db)
    except (SQLAlchemyError, OSError) as error:
        log.warning("Couldn't read the site's identity (%s).", type(error).__name__)
        return server_copy.named()


async def answer(request: Request, full_path: str, db: AsyncSession = Depends(get_db)) -> Response:
    """What an address outside the API answers (the module docstring's list), as
    `server_copy.look` finds it."""
    built: Shell = request.app.state.shell
    routes: server_copy.Routes = request.app.state.public_routes
    path = "/" + full_path
    query = request.url.query
    name = server_copy.named().name

    async def on() -> frozenset[str]:
        return await _on(request, db)

    by = _by(request)
    try:
        found = await server_copy.look(db, path, routes=routes, root=built.root, on=on, by=by)
        if by is not None and (found.found or found.kind == "none"):
            await db.commit()  # what a module's finder wrote of the visit
    except (SQLAlchemyError, OSError):
        log.exception("Couldn't read the page at %s.", path)
        return _unavailable(built)
    if found.file is not None:
        return _file(found.file, full_path)
    if found.kind == "slash":
        target = quote(path.rstrip("/"))
        return RedirectResponse(f"{target}?{query}" if query else target, status_code=301)
    if found.kind == "plain":
        return _plain(built, f"{found.title} · {name}" if found.title else name, 200)
    if found.kind == "home":
        return await _home(built, db, routes, found.on)
    if isinstance(found.answer, server_copy.Moved):
        location = found.answer.path
        # The request's query goes before any fragment, and only where the
        # path itself has none: a ? inside the fragment isn't a query (Codex on #73).
        before, hash_mark, fragment = location.partition("#")
        if query and "?" not in before and not found.answer.away:
            location = f"{before}?{query}{hash_mark}{fragment}"
        return RedirectResponse(
            location,
            status_code=301 if found.answer.permanent else 302,
            headers={"Cache-Control": KEEP_MOVED} if found.found else None,
        )
    if found.answer is None:
        return _plain(built, f"Page not found · {name}", 404)
    if isinstance(found.answer, server_copy.File):
        return _made(found.answer, request)
    # What other modules on add about the page's thing, such as its comments (decision 0069),
    # and the picture one made for a page with none of its own (decision 0149).
    page = await server_copy.with_parts(db, found.answer, found.on)
    made = await server_copy.made_picture(db, page, path, found.on)
    others = await server_copy.alternates(db, routes, found.on)
    return _page(built, page, path, await _identity(db), made, others)


async def _home(
    built: Shell, db: AsyncSession, routes: server_copy.Routes, on: frozenset[str]
) -> Response:
    """The kernel's home page, which is the site's identity: unread, 503."""
    try:
        site = await server_copy.identity(db)
    except (SQLAlchemyError, OSError):
        log.exception("Couldn't read the site's identity for the home page.")
        return _unavailable(built)
    page = server_copy.home(site)
    made = await server_copy.made_picture(db, page, "/", on)
    return _page(built, page, "/", site, made, await server_copy.alternates(db, routes, on))


# --- the kernel's files -------------------------------------------------------------------------


async def sitemap(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    routes: server_copy.Routes = request.app.state.public_routes
    on = await _on(request, db)
    try:
        found = await server_copy.entries(db, routes, on)
    except (SQLAlchemyError, OSError):
        log.exception("Couldn't read the pages for sitemap.xml.")
        return _busy()
    return Response(
        server_copy.sitemap_xml(found, server_copy.named().url), media_type="application/xml"
    )


async def robots(db: AsyncSession = Depends(get_db)) -> Response:
    try:
        site = await server_copy.identity(db)
    except (SQLAlchemyError, OSError):
        # Unread, the site may be refusing the AI crawlers: a 5xx robots.txt
        # keeps every crawler out until it reads again.
        log.exception("Couldn't read the site's identity for robots.txt.")
        return _busy()
    return PlainTextResponse(server_copy.robots_txt(site))


async def llms(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    routes: server_copy.Routes = request.app.state.public_routes
    on = await _on(request, db)
    try:
        site = await server_copy.identity(db)
        found = await server_copy.entries(db, routes, on)
    except (SQLAlchemyError, OSError):
        log.exception("Couldn't read the pages for llms.txt.")
        return _busy()
    return PlainTextResponse(server_copy.llms_txt(found, routes, site))


def install(app: FastAPI, routes: server_copy.Routes, built: Shell) -> None:
    """The kernel's files and the catch-all, which `create_app` registers
    after every other route, so each of those still takes precedence."""
    app.state.public_routes = routes
    app.state.shell = built
    # A link preview, and a module that looks at every page, read them as this answers
    # them (decisions 0067 and 0149).
    registry: ModuleRegistry = app.state.modules
    server_copy.serve(routes, registry.on, built.root)
    router = APIRouter()
    marks = [Depends(public)]
    router.add_api_route(
        "/sitemap.xml", sitemap, methods=["GET"], dependencies=marks, include_in_schema=False
    )
    router.add_api_route(
        "/robots.txt", robots, methods=["GET"], dependencies=marks, include_in_schema=False
    )
    router.add_api_route(
        "/llms.txt", llms, methods=["GET"], dependencies=marks, include_in_schema=False
    )
    router.add_api_route(
        "/{full_path:mechframe_page}",
        answer,
        methods=["GET"],
        dependencies=marks,
        include_in_schema=False,
    )
    app.include_router(router)
