"""MechFrame itself, for `mechframe mcp`: downloaded, kept and never changed (decision 0145).

Every other command copies from the checkout its own code sits in and fetches nothing. Someone
who only has the tool has no checkout, so the server keeps one for them, in this computer's own
cache folder:

| Path there | What |
| --- | --- |
| `mechframe.git/` | MechFrame's history, bare: an upgrade reads the copy a site was made from |
| `at/<commit>/` | The files at one commit, whole from the moment it's there: a clone that borrows its history from `mechframe.git/` |
| `at/<commit>.used` | When they were last used |
| `asked.json` | Which branch was taken, and when GitHub was last asked |

It takes `released`, what MechFrame's test site ran well first (decision 0132), and `main` while
there's no such branch. A branch that went back or was rewritten is refused, as a site's database
can't follow one. Each commit has a folder of its own, so two servers on one computer never change
a file under each other.

Only Git talks to the network, and only to `SOURCE`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mechframe import gitref, new

SOURCE = "https://github.com/mechframe/mechframe"
#: The branches to take from, the first there is.
FOLLOWS = ("released", "main")
#: How long a download is used before GitHub is asked again, in seconds.
FRESH = 3600
#: How long files no server has used are kept, in seconds.
KEEP = 30 * 24 * 3600
#: How long Git has to answer, in seconds: for a download, and for what's newest.
ANSWER, ASKED = 300, 30
#: How long the copy there is stays good after GitHub couldn't be reached, in seconds.
AGAIN = 300
#: The files as MechFrame has them, on Windows too, and none of this computer's own hooks.
PLAIN = ("core.autocrlf=false", "core.longpaths=true", "core.hooksPath=/dev/null")
#: Where a site's files are copied from.
COPIED = ("kernel/", "modules/", "templates/", "themes/")
#: What would send Git to another repository than the one it's given.
ELSEWHERE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")


class Unavailable(Exception):
    """There's no MechFrame to work from; the message says why, and what to do."""


@dataclass(frozen=True)
class Copy:
    """MechFrame at one commit, as files."""

    root: Path
    commit: str
    branch: str
    #: why the newest couldn't be asked for, when it couldn't
    note: str = ""
    #: what names a clone's changes that aren't in its commit
    edits: str = ""


class Source(Protocol):
    def copy(self) -> Copy: ...


def git(*args: str, cwd: Path | None = None, wait: int = ANSWER) -> str:
    """What Git answers. Raises Unavailable with what it said."""
    found = shutil.which("git")
    if found is None:
        raise Unavailable("Git isn't installed, or isn't on the PATH: https://git-scm.com.")
    env = {key: value for key, value in os.environ.items() if key not in ELSEWHERE}
    # A question on a terminal no one sees would hang the server.
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        done = subprocess.run(  # noqa: S603 (Git itself, on what this file names)
            [found, *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=wait,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise Unavailable(f"git {args[0]} took more than {wait} seconds.") from None
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Unavailable(said[-1] if said else f"git {args[0]} failed and didn't say why.")
    return done.stdout.decode("utf-8", "replace")


def home() -> Path:
    """This computer's folder for what a program can download again."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "mechframe"


def _settle(mine: Path, place: Path) -> None:
    """Puts a finished folder in its place, unless another server got there first."""
    try:
        mine.rename(place)
    except OSError:
        shutil.rmtree(mine, ignore_errors=True)
        if not place.is_dir():
            raise


def _edits(root: Path) -> str:
    """One hash for all a clone holds that its commit doesn't, and "" for nothing. A file Git
    ignores counts where a site's files come from, since it's copied like any other."""
    listed = ("status", "--porcelain", "--no-renames", "-z", "-uall", "--ignored=matching")
    said = git("--no-optional-locks", "-c", "core.fsmonitor=false", *listed, cwd=root)
    found = []
    for entry in filter(None, said.split("\0")):
        ignored, path = entry.startswith("!!"), root / entry[3:]
        if ignored and (not entry[3:].startswith(COPIED) or path.name in new.LEFT_OUT):
            continue
        for each in sorted(path.rglob("*")) if ignored and path.is_dir() else [path]:
            inside = each.read_bytes() if each.is_file() else b""
            found.append(f"{entry[:2]} {each} {hashlib.sha256(inside).hexdigest()}")
    return hashlib.sha256("\n".join(found).encode("utf-8")).hexdigest() if found else ""


class Checkout:
    """A clone someone already has: used as it is, and nothing is fetched."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def copy(self) -> Copy:
        if not (self.root / "kernel" / "kernel.json").is_file():
            raise Unavailable(f"{self.root} isn't a clone of MechFrame.")
        commit = gitref.commit_of(self.root, "HEAD")
        if commit is None or not gitref.is_repository(self.root):
            raise Unavailable(
                f"{self.root} isn't a Git clone: an update reads MechFrame's history."
            )
        return Copy(self.root, commit, "your own clone", edits=_edits(self.root))


class Download:
    """MechFrame from `source`, kept under `folder`."""

    def __init__(
        self, folder: Path | None = None, *, source: str = SOURCE, follow: str | None = None
    ) -> None:
        self.folder = (folder or home()).resolve()
        self.source = source
        self.follows = (follow,) if follow else FOLLOWS
        self.repo = self.folder / "mechframe.git"
        self.asked = self.folder / "asked.json"
        self._one = threading.Lock()
        self._again = 0.0
        self._note = ""

    def copy(self) -> Copy:
        """The newest there is, asked for at most once an hour."""
        with self._one:
            branch, when = self._last()
            if branch is None or (time.time() - when > FRESH and time.time() > self._again):
                self._note = ""
                try:
                    branch = self._fetch()
                except Unavailable as error:
                    if branch is None:
                        raise Unavailable(
                            f"MechFrame couldn't be downloaded from {self.source}: {error}"
                        ) from None
                    self._again = time.time() + AGAIN
                    self._note = f"GitHub couldn't be asked for a newer MechFrame: {error}"
            commit = self._head(branch)
            root = self._files(commit)
            self._tidy(commit)
            return Copy(root, commit, branch, self._note)

    def _last(self) -> tuple[str | None, float]:
        """The branch taken last and when, or None when there's nothing to use."""
        try:
            said = json.loads(self.asked.read_text("utf-8"))
            branch, when = str(said["branch"]), float(said["when"])
        except (OSError, ValueError, KeyError, TypeError):
            return None, 0
        return (branch, when) if branch in self.follows and self.repo.is_dir() else (None, 0)

    def _fetch(self) -> str:
        there = git("ls-remote", "--heads", self.source, *self.follows, wait=ASKED).splitlines()
        heads = {line.split("refs/heads/", 1)[1] for line in there if "refs/heads/" in line}
        branch = next((each for each in self.follows if each in heads), None)
        if branch is None:
            raise Unavailable(f"it has no branch {' or '.join(self.follows)}")
        self._make_repo()
        ref = f"refs/heads/{branch}"
        # With no `+`, Git refuses a branch that went back or was rewritten.
        git("fetch", "--no-tags", "--quiet", self.source, f"{ref}:{ref}", cwd=self.repo)
        self._head(branch)  # Git answers well for some it didn't take, a shallow one's among them
        said = json.dumps({"branch": branch, "when": time.time()})
        self.asked.write_text(said + "\n", encoding="utf-8")
        return branch

    def _head(self, branch: str) -> str:
        """The branch's commit here."""
        try:
            return git(
                "rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}", cwd=self.repo
            ).strip()
        except Unavailable:
            raise Unavailable(f"Git took no commit for {branch}") from None

    def _make_repo(self) -> None:
        if self.repo.is_dir():
            return
        mine = self.folder / f"mechframe.git.{os.getpid()}"
        shutil.rmtree(mine, ignore_errors=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet", "--bare", "--template=", str(mine))
        _settle(mine, self.repo)

    def _files(self, commit: str) -> Path:
        root = self.folder / "at" / commit[:12]
        if not root.is_dir():
            # Made beside it, then renamed: no one ever sees half of it.
            mine = root.with_name(f"{root.name}.{os.getpid()}")
            shutil.rmtree(mine, ignore_errors=True)
            plain = [part for each in PLAIN for part in ("-c", each)]
            asked = ("--quiet", "--shared", "--no-checkout", "--template=", *plain)
            git("clone", *asked, str(self.repo), str(mine))
            git("checkout", "--quiet", "--detach", commit, cwd=mine)
            _settle(mine, root)
        root.with_name(f"{root.name}.used").write_text("", encoding="utf-8")
        return root

    def _tidy(self, commit: str) -> None:
        """Takes away files no server has used for a month."""
        for folder in (self.folder / "at").iterdir():
            used = folder.with_name(f"{folder.name}.used")
            if not folder.is_dir() or folder.name == commit[:12]:
                continue
            with suppress(OSError):  # another server is taking it away too
                last = (used if used.is_file() else folder).stat().st_mtime
                if time.time() - last > KEEP:
                    shutil.rmtree(folder, ignore_errors=True)
                    used.unlink(missing_ok=True)
