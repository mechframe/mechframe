"""`mechframe twin <theme>`: a second theme for a site, so its visitors choose
light or dark (SPEC.md section 13, decision 0148). `mechframe twin none` goes
back to the one theme.

A site has one theme: `web/src/theme/tokens.css`, named on `<html data-theme>`.
Its twin is another of MechFrame's, the dark one to its light or the light one
to its dark. Turning it on writes four things, and turning it off takes the
same four out again:

- the twin's `tokens.css` as `web/src/theme/twin.css`;
- its `import` in `web/src/main.tsx`, after the theme's;
- `data-theme-light` and `data-theme-dark` on `web/index.html`'s `<html>`,
  which is what the kernel goes by (`kernel.color_scheme`);
- `twin` in `mechframe.lock.json`, so `upgrade` keeps the file current.

The site still starts in its own theme where no script runs. Its twin's tokens
come from the commit the site's kernel came from, so the next `upgrade` starts
from a file it knows. Everything is checked before anything is written, and a
write that fails puts back what was there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from mechframe import gitref, lock, modules, steps
from mechframe.source import ROOT

NONE = "none"
TOKENS = "web/src/theme/tokens.css"
CSS = "web/src/theme/twin.css"
INDEX = "web/index.html"
MAIN = "web/src/main.tsx"
#: The kernel's own part of it: a site from before it can't offer the choice.
KERNEL_PART = "backend/kernel/color_scheme.py"

_BOTH = re.compile(
    r"""\s+data-theme-(?:light|dark)\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+)""", re.IGNORECASE
)
#: What may follow an import on its line: a comment, then the line's end.
_REST = r""";?[ \t]*(?://[^\r\n]*|/\*[^\r\n]*?\*/[ \t]*)?"""
_IMPORT = re.compile(rf"""^import\s+["']\./theme/tokens\.css["']{_REST}(\r?\n)""", re.MULTILINE)
_TWIN_IMPORT = re.compile(
    rf"""^import\s+["']\./theme/twin\.css["']{_REST}(?:\r?\n|\Z)""", re.MULTILINE
)
#: One that isn't a line of its own, so no line here can go.
_TWIN_LEFT = re.compile(r"""^\s*import\b[^\r\n]*["']\./theme/twin\.css["']""", re.MULTILINE)
_DARK = re.compile(r"--mf-ext-color-scheme:\s*dark\b")


class Refused(Exception):
    """`twin` won't change this site; the message says why."""


@dataclass(frozen=True)
class Turned:
    site: Path
    theme: str
    #: The second theme now, or None once it's taken out.
    twin: str | None
    #: The one there was before.
    was: str | None
    #: The files written or taken out, by their paths in the site.
    files: tuple[str, ...]
    #: False on a dry run
    wrote: bool = True


def dark(css: str) -> bool:
    """Whether a theme's `tokens.css` is a dark one: it says so (`ext.color-scheme`)."""
    return _DARK.search(css) is not None


def paired(theme: str, css: str, twin: str, twin_css: str) -> tuple[str, str]:
    """The two themes' names, the light one first. Raises Refused for a pair that isn't one."""
    if theme == twin:
        raise Refused(f"{twin} is the site's theme already: its twin is another one.")
    if dark(css) == dark(twin_css):
        kind, other = ("dark", "light") if dark(css) else ("light", "dark")
        raise Refused(
            f"{theme} and {twin} are both {kind}: a site offers a light theme and a dark one. "
            f"Name a {other} one."
        )
    return (twin, theme) if dark(css) else (theme, twin)


class _Root(HTMLParser):
    """Where a page's own `<html>` is, and what it says: never one in a comment."""

    def __init__(self) -> None:
        super().__init__()
        self.at: tuple[int, int] | None = None
        self.tag = ""
        self.theme: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "html" and self.at is None:
            self.at, self.tag = self.getpos(), self.get_starttag_text() or ""
            self.theme = dict(reversed(attrs)).get("data-theme")


def in_index(text: str, theme: str, pair: tuple[str, str] | None) -> str:
    """`index.html` with the pair on its `<html>`, or with none. Raises Refused when its
    `<html>` doesn't name the site's theme, since what it shows then is the site's own work."""
    root = _Root()
    root.feed(text)
    if root.at is None or root.theme != theme:
        raise Refused(
            f"{INDEX}'s <html> doesn't say data-theme=\"{theme}\", the theme in {lock.NAME}: "
            "put it back, then run this again."
        )
    line, column = root.at
    start = sum(len(each) + 1 for each in text.split("\n")[: line - 1]) + column
    plain = _BOTH.sub("", root.tag)
    if pair is not None:
        plain = f'{plain[:-1]} data-theme-light="{pair[0]}" data-theme-dark="{pair[1]}">'
    return text[:start] + plain + text[start + len(root.tag) :]


def in_main(text: str, on: bool) -> str:
    """`main.tsx` with the twin's import after the theme's, or without it."""
    if on and _TWIN_IMPORT.search(text):
        return text
    plain = _TWIN_IMPORT.sub("", text)
    if _TWIN_LEFT.search(plain):
        raise Refused(
            f'{MAIN} imports "./theme/twin.css" beside something else on its line: give it a '
            "line of its own, then run this again."
        )
    if not on:
        return plain
    found = _IMPORT.search(plain)
    if found is None:
        raise Refused(
            f"{MAIN} doesn't import \"./theme/tokens.css\" on a line of its own, so there's no "
            "place to put the twin's import: put it back, then run this again."
        )
    return f'{plain[: found.end()]}import "./theme/twin.css";{found.group(1)}{plain[found.end() :]}'


def _read(site: Path, path: str) -> str:
    try:
        # As it is, line endings too: what's written back is the site's own file.
        return (site / path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise Refused(f"There's no {path} in {site}.") from None
    except UnicodeDecodeError:
        raise Refused(f"{path} isn't text in UTF-8.") from None


def files(site: Path, theme: str, twin: str | None, css: bytes | None) -> dict[str, bytes | None]:
    """What turning the twin on, or off, makes of the site's files: None for one that goes."""
    if twin is None or css is None:
        return {
            CSS: None,
            MAIN: in_main(_read(site, MAIN), False).encode("utf-8"),
            INDEX: in_index(_read(site, INDEX), theme, None).encode("utf-8"),
        }
    pair = paired(theme, _read(site, TOKENS), twin, css.decode("utf-8"))
    return {
        CSS: css,
        MAIN: in_main(_read(site, MAIN), True).encode("utf-8"),
        INDEX: in_index(_read(site, INDEX), theme, pair).encode("utf-8"),
    }


def put(site: Path, theme: str, twin: str, css: bytes) -> None:
    """The twin in a site `mechframe new` is making."""
    for path, data in files(site, theme, twin, css).items():
        _put(site / path, data)


def _themes_css(root: Path, twin: str, commit: str | None) -> bytes:
    """The twin's `tokens.css` as the site's own MechFrame has it."""
    path = f"themes/{twin}/tokens.css"
    if commit is None:  # a site made from files Git doesn't have
        here = root / path
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", twin) or not here.is_file():
            raise Refused(f"There's no theme {twin} in {root}.")
        return here.read_bytes()
    if gitref.commit_of(root, commit) is None:
        raise Refused(f"The commit this site came from, {commit[:7]}, isn't in {root}: fetch it.")
    listed = gitref.files(root, commit, ["themes"])
    if path not in listed:
        there = sorted(
            each.split("/")[1]
            for each in listed
            if each.count("/") == 2 and each.endswith("/tokens.css")
        )
        raise Refused(
            f"There's no theme {twin} in the MechFrame this site has ({commit[:7]}). It has "
            f"{', '.join(there)}. A newer one comes with `python -m mechframe upgrade all`."
        )
    return gitref.blobs(root, [listed[path]])[listed[path]]


def _write(site: Path, wanted: dict[str, bytes | None]) -> None:
    """Every file, or none: a write that fails puts back what was there."""
    before = {path: _bytes(site / path) for path in wanted}
    try:
        for path, data in wanted.items():
            _put(site / path, data)
    except BaseException:
        for path, data in before.items():
            _put(site / path, data)
        raise


def _bytes(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def _put(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def turn(site: Path, twin: str, *, root: Path = ROOT, dry_run: bool = False) -> Turned:
    """Give the site its twin, or take it out (`none`). Raises Refused before writing anything,
    and holds the site from its first read to its last write, as `add` does."""
    try:
        with modules.busy(site):
            return _turn(site, twin, root, dry_run)
    except modules.Refused as refusal:
        raise Refused(str(refusal)) from None


def _turn(site: Path, twin: str, root: Path, dry_run: bool) -> Turned:
    try:
        data = lock.read(site, root)
    except lock.LockError as error:
        raise Refused(str(error)) from None
    theme: str = data["theme"]
    was: str | None = data.get("twin")
    chosen = None if twin == NONE else twin
    if chosen is None and was is None:  # a file by the twin's name is the site's own
        return Turned(site, theme, None, None, (), wrote=not dry_run)
    css = None
    if chosen is not None:
        if not (site / KERNEL_PART).is_file():
            raise Refused(
                f"This site's kernel, {data['kernel']['version']}, is from before sites could "
                "offer light and dark: take a newer one first, with "
                "`python -m mechframe upgrade all`."
            )
        css = _bytes(site / CSS)  # the site's own copy, whatever it has changed there
        if css is None or chosen != was:
            if css is not None and was is None:
                raise Refused(f"{CSS} is a file of the site's own: move it, then run this again.")
            css = _themes_css(root, chosen, data["kernel"].get("commit"))
    wanted = files(site, theme, chosen, css)
    locked = {key: value for key, value in data.items() if key != "twin"}
    if chosen is not None:
        locked["twin"] = chosen
    changed = {path: new for path, new in wanted.items() if _bytes(site / path) != new}
    if not dry_run and (changed or locked != data):
        _write(site, {**changed, lock.NAME: lock.text(locked, root).encode("utf-8")})
    return Turned(site, theme, chosen, was, tuple(sorted(changed)), wrote=not dry_run)


def lines(turned: Turned) -> list[str]:
    """What `twin` prints: what it changed, and what to run next."""
    if not turned.files and turned.twin == turned.was:
        now = f"{turned.theme} and {turned.twin}" if turned.twin else f"{turned.theme} alone"
        return [f"{turned.site} has {now} already. Nothing to do."]
    did = "" if turned.wrote else "would "
    if turned.twin:
        said = (
            f"{turned.site} {did or 'now '}{'offers' if turned.wrote else 'offer'} "
            f"{turned.theme} and {turned.twin}: a visitor gets the one their device asks for, "
            "until they choose."
        )
    else:
        said = f"{turned.site} {did or 'now '}{'has' if turned.wrote else 'have'} {turned.theme} alone."
    found = [said, "", *(f"  {path}" for path in turned.files)]
    if not turned.wrote:
        return [*found, "", "Nothing was written."]
    if turned.twin:
        found += [
            "",
            "The kernel's own header, sign-in pages and admin have the button. A header of the "
            'site\'s own needs one: `<ColorSchemeButton />` from "@/kernel".',
        ]
    return [*found, "", "Next, in that folder:", *(f"  {each}" for each in commands())]


def commands() -> list[str]:
    return steps.in_web("run build", "test")


def as_json(turned: Turned) -> dict[str, Any]:
    """The run for a program."""
    return {
        "site": str(turned.site),
        "theme": turned.theme,
        "twin": turned.twin,
        "was": turned.was,
        "files": list(turned.files),
        "wrote": turned.wrote,
        "next": commands() if turned.wrote else [],
    }
