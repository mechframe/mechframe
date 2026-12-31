"""What `mechframe mcp`'s tools stand on (decision 0145): where they may write, when, and how.

- **One folder.** A site is inside the folder the server was started for, links followed, and
  nothing in the site leads out of it, or into a folder no one looks through.
- **Nothing unsaved.** A site that exists is in Git with every change committed before a tool
  changes it, so whatever a tool does can be looked at and taken back.
- **The plan first.** A tool that writes answers with what it would do and a code. It writes only
  when it's called again with that code, and only if it would still do exactly that.
- **MechFrame's own CLI does the work,** the downloaded copy's: its code and its files are always
  of the same day.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from mechframe import download, lock
from mechframe.download import Copy

#: How long a command of the CLI's that writes nothing has, in seconds.
ENOUGH = 300
#: What puts a new site in Git. `main` is the branch its CI and its updates know.
INTO_GIT = 'git init -b main, git add -A, git commit -m "New site"'
#: Folders of a site no tool writes to and no one looks through.
SKIPPED = frozenset({".git", ".venv", "node_modules"})
_ID = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


class Refused(Exception):
    """A tool won't do it; the message says why, and what to do. Nothing was written."""


def an_id(given: str, what: str = "module's id") -> str:
    """`given`, once it's shaped like a module's id or a theme's name: never one of the CLI's own
    options."""
    if not _ID.fullmatch(given):
        raise Refused(f"{given!r} isn't a {what}: how_to_start lists them.")
    return given


class Folder:
    """The folder the server was started for."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def site(self, given: str) -> Path:
        """`given`, inside this folder. Raises Refused with why it isn't."""
        if self.root == Path(self.root.anchor) or self.root == Path.home().resolve():
            raise Refused(
                f"This server was started for {self.root}, which is too much to let it write in. "
                "Start it for the folder the site is in: python -m mechframe mcp --folder <folder>"
            )
        site = (self.root / given).resolve()
        if not site.is_relative_to(self.root):
            raise Refused(f"{site} is outside {self.root}, the only folder this server may use.")
        return site

    def existing(self, given: str) -> Path:
        site = self.site(given)
        if not (site / lock.NAME).is_file():
            raise Refused(
                f"{site} isn't a MechFrame site: it has no {lock.NAME}. Name the site's folder, "
                f"from {self.root}."
            )
        return site


def _leads_out(site: Path) -> str | None:
    """The first link in the site that ends outside it, or in a folder this doesn't look through,
    where another link could; or None."""
    for folder, names, files in os.walk(site):
        names[:] = [name for name in names if name not in SKIPPED]
        for name in (*names, *files):
            path = Path(folder, name)
            linked = path.is_symlink() or path.is_junction()
            if not linked:
                continue
            end = path.resolve()
            if not end.is_relative_to(site) or SKIPPED & {
                part.casefold() for part in end.relative_to(site).parts
            }:
                return path.relative_to(site).as_posix()
    return None


def _inside(site: Path, relative: str) -> str:
    """What's in one of the site's files, as a hash; "" for none, or for one that isn't its."""
    path = (site / relative).resolve()
    if not path.is_relative_to(site) or not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def saved(site: Path, merged: Iterable[str] = ()) -> str:
    """What names the site as it is, its commit and what's in `merged`, once every change in it
    is saved but those."""
    merged = sorted(merged)
    ask = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false")
    try:
        tracked, why = bool(download.git(*ask, "ls-files", "--", lock.NAME, cwd=site)), ""
    except download.Unavailable as error:
        tracked, why = False, f" ({error})"
    if not tracked:
        raise Refused(
            f"{site} isn't in Git yet{why}, so a change couldn't be taken back. In that folder: "
            f"{INTO_GIT}."
        )
    listed = ("status", "--porcelain", "--no-renames", "-z", "-uall", "--", ".")
    inside = download.git(*ask, "rev-parse", "--show-prefix", cwd=site).strip()
    said = download.git(*ask, *listed, cwd=site).split("\0")
    changed = {entry[3:].removeprefix(inside) for entry in said if entry} - set(merged)
    if changed:
        named = ", ".join(sorted(changed)[:8])
        more = f" and {len(changed) - 8} more" if len(changed) > 8 else ""
        raise Refused(
            f"{site} has changes that aren't committed: {named}{more}. Commit them (or put them "
            "aside) first, so this change can be told apart and taken back."
        )
    leads = _leads_out(site)
    if leads is not None:
        raise Refused(
            f"{leads} is a link to somewhere outside the site, or into a folder such as "
            "node_modules: MechFrame won't write through it."
        )
    head = download.git(*ask, "rev-parse", "HEAD", cwd=site).strip()
    return " ".join([head, *(f"{each}={_inside(site, each)}" for each in merged)])


def run(copy: Copy, *asked: str, writes: bool = False) -> dict[str, Any]:
    """What the copy's own `python -m mechframe <asked> --json` answers. One that `writes` is
    left to finish: stopped half-way, it couldn't put back what it had written."""
    env = {**os.environ, "PYTHONPATH": str(copy.root / "cli"), "PYTHONUTF8": "1"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        done = subprocess.run(  # noqa: S603 (this Python, on MechFrame's own code)
            [sys.executable, "-P", "-m", "mechframe", *asked, "--json"],
            cwd=copy.root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=None if writes else ENOUGH,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise Refused(f"mechframe {asked[0]} took more than {ENOUGH} seconds.") from None
    try:
        said = json.loads(done.stdout)
    except ValueError:
        said = None
    if not isinstance(said, dict):
        why = done.stderr.strip().splitlines()
        last = why[-1] if why else "it said nothing"
        if "unrecognized arguments" in last or "invalid choice" in last:
            last = f"MechFrame's copy ({copy.commit[:8]}) is older than this server and lacks it"
        raise Refused(f"mechframe {asked[0]} didn't work: {last}.")
    if "refused" in said:
        raise Refused(str(said["refused"]))
    return said


def code(*parts: object) -> str:
    """What names a plan: the same for the same plan, and for no other."""
    text = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def shorter(value: Any, most: int = 25) -> Any:
    """An answer without its long lists of file names: the first few, and how many."""
    if isinstance(value, dict):
        return {key: shorter(each, most) for key, each in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, str):
        if len(value) > most and all(isinstance(each, str) for each in value):
            return [*value[:most], f"... and {len(value) - most} more"]
        return [shorter(each, most) for each in value]
    return value
