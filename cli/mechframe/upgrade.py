"""`mechframe upgrade kernel|all|<id>...`: a site takes the kernel's changes, its
modules' or both from a Git ref of this checkout (`dev plans/contracts/mechframe-upgrade.md`
and `site-updates.md`; decisions 0053 and 0129).

Every file is compared three ways: L, what the site was given (the lock's hash
for the kernel's and a module's files, the base commit's copy for the template's); S, the
site's file now; and N, the new copy from `--from`'s commit.

| Case | Does |
| --- | --- |
| S = L, N differs | writes N |
| S differs, N = L | keeps the site's |
| S = N | writes nothing; the lock takes N |
| all three differ | a conflict |
| new in N, nothing there / the site's own file there | writes it / a conflict |
| new in N in the site's own folders, nothing there / a file there | writes it / keeps the site's |
| gone from N, S = L / S differs | deletes it / a conflict |
| missing from the site, N = L / N differs | stays missing / a conflict |

It runs whole or not at all. With any conflict, nothing in the site changes
but `.mechframe/upgrade/`: a diff per conflict, the base to N, for an agent to
apply to the site's file, and `README.txt`. `--merged <path>` keeps the site's
file once it's merged, and the lock takes N's hash.

The template's files are a site's to edit (its README, `web/package.json` and that one's
lockfile), so there a change on both sides is a conflict only where the two touch: where
Git can join them (`gitref.joined`), the site's file takes N's change and keeps its own
(decision 0133). A copied file of the kernel's or a module's is never joined.

The base is the lock's `kernel.commit`. An older lock has none, so its base
is found among `--from`'s commits by the lock's hashes, and refused when those
that match differ in the template's files; `--base` names one instead.

The template's files (`templates/site/` with the site's name and theme written
in, the pins, the theme's `tokens.css`) follow the same rule, except the
site's own: `backend/app/site/`, `web/src/site/`, the two registries,
`.env.example` and `.railway/railway.ts`. The template's new settings are
printed instead. A file new in the template's site folders since the base is
written where the site has none, and is the site's from then on, since a
template file may import it (VM Website's item 7). A run holds the site by
`.mechframe-busy`, as `add` does.

`all` is the kernel, the template and every module the site has, in one run, so
a module and the kernel build it needs land together. A module's own files need
no base commit: the lock holds a hash for each, and only a conflict's diff looks
the old copy up, by that hash, in the file's history. What the site ends up with
is checked before anything is written, as `add` checks it: each module's
`requires` and `conflicts`, and settings no one else sets. A module whose
settings changed has its block in `.env.example` written again and the new ones
listed in `.railway/railway.ts`. A site that is ahead of `--from` is refused: a
database can't follow its files back.

A run also answers what it touches (`updates.py`): the entries of `updates.json`
new to the site, its new migrations, and `held`, each reason the site's owner
should look before it goes live. `--json` is for a site's own nightly job.
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from mechframe import (
    __version__,
    gitref,
    layout,
    lock,
    modules,
    new,
    ranges,
    registries,
    settings,
    steps,
    twin,
    updates,
    versions,
)
from mechframe.hashes import digest, digest_bytes
from mechframe.source import ROOT, schema_problems
from mechframe.updates import Held, Migration, Update

PATCHES = ".mechframe/upgrade"
#: Where the template's files are the site's own from the day it's made.
OWN_FOLDERS = ("backend/app/site/", "web/src/site/")
OWN_FILES = frozenset({registries.PYTHON, registries.WEB, settings.ENV, settings.RAILWAY})
TOKENS = twin.TOKENS
KERNEL_MANIFEST = "backend/kernel/kernel.json"
#: What `upgrade` takes besides a module's id.
KERNEL, ALL = "kernel", "all"
#: The reason an add gives for a template file new in the site's own folders.
OWN_ADDED = "the site's own from now on"
#: The kinds of verdict that change a file in the site.
WRITES = ("add", "write", "join", "delete")
#: What the site has differently once the run is over, whoever wrote it.
TAKEN = (*WRITES, "merged", "same")
_SETTING = re.compile(r"^([A-Z][A-Z0-9_]*)=", re.MULTILINE)


class Refused(Exception):
    """`upgrade` won't run; the message says why. Nothing was written."""


class Ahead(Refused):
    """The site's copy is newer than `--from`'s: nothing here for it to take."""


@dataclass(frozen=True)
class Entry:
    """One file of the site, three ways: each as its hash and its bytes, or None where there's none."""

    path: str
    base: str | None
    base_data: bytes | None
    new: str | None
    new_data: bytes | None
    site: str | None
    #: a template file new in the site's own folders: written where there's none, never compared
    own: bool = False
    #: whose file it is: the kernel's (the template's too), or a module's id
    of: str = KERNEL
    #: a module's file's path in the checkout, for its history
    source: str = ""
    #: one of the template's, which a site may edit: both sides' changes are joined if they can be
    template: bool = False

    @property
    def owner(self) -> str:
        return "the kernel" if self.of == KERNEL else self.of


@dataclass(frozen=True)
class Verdict:
    path: str
    kind: str
    why: str = ""


@dataclass(frozen=True)
class Moved:
    """One module this run takes: its version in the site, and the new copy's."""

    id: str
    was: str
    now: str


@dataclass
class Outcome:
    site: Path
    ref: str
    #: the kernel's base commit; None when the run takes modules alone
    base: str | None
    new: str
    from_version: str
    to_version: str
    how: str
    what: tuple[str, ...] = (KERNEL,)
    modules: list[Moved] = field(default_factory=list)
    #: the site's modules `--from` doesn't have, which `all` leaves as they are
    absent: list[str] = field(default_factory=list)
    #: the site's modules not taken, whose libraries' new pins are
    left: list[str] = field(default_factory=list)
    verdicts: list[Verdict] = field(default_factory=list)
    dry_run: bool = False
    wrote: bool = False
    #: the template's files left alone because the site's name isn't known
    unread: list[str] = field(default_factory=list)
    #: the template's new settings, to add by hand
    settings: list[str] = field(default_factory=list)
    #: the modules' new settings, each with its module, written into the site's two files
    module_settings: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    #: the settings a module needs now and didn't, each with its module
    needed: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    #: what `updates.json` says of the changes new to the site
    updates: list[Update] = field(default_factory=list)
    #: the migrations new to the site
    migrations: list[Migration] = field(default_factory=list)
    #: whose copy in the site is from before `updates.json`, so nothing says what changed
    unsaid: list[str] = field(default_factory=list)
    base_given: str | None = None

    @property
    def conflicts(self) -> list[Verdict]:
        return [each for each in self.verdicts if each.kind == "conflict"]

    def count(self, kind: str) -> int:
        return sum(1 for each in self.verdicts if each.kind == kind)

    @property
    def held(self) -> list[Held]:
        """Why the site's owner should look before this goes live; empty when it can go by itself."""
        return updates.held(
            conflicts=[each.path for each in self.conflicts],
            settings=self.needed,
            migrations=self.migrations,
            updates=self.updates,
            unsaid=self.unsaid,
        )

    @property
    def exit_code(self) -> int:
        return 1 if self.conflicts else 0


class _Reader:
    """A checkout's blobs, read once each."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._data: dict[str, bytes] = {}
        self._hash: dict[str, str] = {}

    def load(self, ids: Iterable[str]) -> None:
        wanted = [each for each in set(ids) if each not in self._data]
        self._data.update(gitref.blobs(self.root, wanted))

    def data(self, blob: str) -> bytes:
        if blob not in self._data:
            self.load([blob])
        return self._data[blob]

    def hash(self, blob: str) -> str:
        if blob not in self._hash:
            self._hash[blob] = digest_bytes(self.data(blob))
        return self._hash[blob]


def _copied(root: Path, commit: str, copies: list[layout.Copy]) -> dict[str, tuple[str, str]]:
    """Every file `copies` take at `commit`, by its path in the site: its path here, and its blob."""
    listed = gitref.files(root, commit, [each.source for each in copies])
    found: dict[str, tuple[str, str]] = {}
    for path, blob in listed.items():
        for each in copies:
            if not each.folder and path == each.source:
                found[each.target] = (path, blob)
                break
            if each.folder and path.startswith(each.source + "/"):
                relative = PurePosixPath(path[len(each.source) + 1 :])
                if not layout.left_out(relative):
                    found[f"{each.target}/{relative}"] = (path, blob)
                break
    return found


def kernel_blobs(root: Path, commit: str) -> dict[str, str]:
    """The kernel's files a site gets at `commit`, by their paths in the site, with their blobs."""
    copied = _copied(root, commit, layout.kernel_copies())
    return {path: blob for path, (_, blob) in copied.items()}


def own(relative: str) -> bool:
    """Whether a template file is the site's own from the day it's made."""
    return relative.startswith(OWN_FOLDERS) or relative in OWN_FILES


def _themes(data: dict[str, Any]) -> list[str]:
    return [data["theme"], *([data["twin"]] if data.get("twin") else [])]


def worn(data: dict[str, Any]) -> dict[str, str]:
    """The site's themes, its own and its twin (decision 0148): each one's `tokens.css` in the
    checkout, and where the site has it."""
    found = {f"themes/{data['theme']}/tokens.css": TOKENS}
    if data.get("twin"):
        found[f"themes/{data['twin']}/tokens.css"] = twin.CSS
    return found


def template_blobs(root: Path, commit: str, themes: Mapping[str, str]) -> dict[str, str]:
    """The template's files a site gets at `commit` (its own left out), by their paths in the site;
    `themes` as `worn` gives them."""
    listed = gitref.files(root, commit, [new.TEMPLATE, *new.REQUIREMENTS, *themes])
    found: dict[str, str] = {}
    for path, blob in listed.items():
        if path.startswith(new.TEMPLATE + "/"):
            relative = path[len(new.TEMPLATE) + 1 :]
            folders = PurePosixPath(relative).parts[:-1]
            if any(part in new.LEFT_OUT for part in folders) or own(relative):
                continue
            found[relative] = blob
        elif path in new.REQUIREMENTS:
            found[path] = blob
        elif path in themes:
            found[themes[path]] = blob
    return found


def own_blobs(root: Path, commit: str) -> dict[str, str]:
    """The template's files in the site's own folders at `commit`, by their paths in the site."""
    found: dict[str, str] = {}
    for path, blob in gitref.files(root, commit, [new.TEMPLATE]).items():
        relative = path[len(new.TEMPLATE) + 1 :]
        folders = PurePosixPath(relative).parts[:-1]
        if relative.startswith(OWN_FOLDERS) and not any(part in new.LEFT_OUT for part in folders):
            found[relative] = blob
    return found


def site_name(site: Path) -> str | None:
    """The site's name as `new` wrote it in `.env.example`'s `SITE_NAME`; None when it isn't there."""
    path = site / settings.ENV
    if not path.is_file():
        return None
    found = re.search(r"^SITE_NAME=(.*)$", path.read_text("utf-8"), re.MULTILINE)
    if found is None:
        return None
    value = found.group(1).strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return re.sub(r"\\(.)", r"\1", value[1:-1])
    return value or None


def _settings(data: bytes | None) -> set[str]:
    return set(_SETTING.findall(data.decode("utf-8", "replace"))) if data else set()


@contextmanager
def _busy(site: Path) -> Iterator[None]:
    claim = site / modules.BUSY
    try:
        claim.open("x").close()
    except FileExistsError:
        raise Refused(
            f"Another mechframe add, remove or upgrade is writing to {site}. If none is, "
            f"one stopped half-way: delete {modules.BUSY} there and run it again."
        ) from None
    try:
        yield
    finally:
        claim.unlink(missing_ok=True)


def _matches(reader: _Reader, blobs: dict[str, str], files: dict[str, str]) -> bool:
    if set(blobs) != set(files):
        return False
    reader.load(blobs.values())
    return all(reader.hash(blobs[path]) == files[path] for path in files)


def _found_base(
    reader: _Reader, files: dict[str, str], tip: str, ref: str, themes: Iterable[str]
) -> str:
    """An older lock's base: the commit on `tip`'s history whose kernel is the
    lock's, when every such commit holds the same template, pins and tokens."""
    root = reader.root
    commits = gitref.history(root, tip)
    trees = gitref.objects(root, [f"{commit}:kernel" for commit in commits])
    by_tree: dict[str, list[str]] = {}
    for commit, tree in zip(commits, trees, strict=True):
        if tree is not None:
            by_tree.setdefault(tree, []).append(commit)
    holding = {
        commit
        for group in by_tree.values()
        if _matches(reader, kernel_blobs(root, group[0]), files)
        for commit in group
    }
    candidates = [commit for commit in commits if commit in holding]
    if not candidates:
        raise Refused(
            f"The lock has no kernel.commit, and no commit on {ref} holds the kernel it records: "
            "the site was made from files Git doesn't have. Name the MechFrame commit it was made "
            "from with --base <commit>."
        )
    inputs = [new.TEMPLATE, *new.REQUIREMENTS, *themes]
    ids = gitref.objects(root, [f"{commit}:{path}" for commit in candidates for path in inputs])
    held = {tuple(ids[at : at + len(inputs)]) for at in range(0, len(ids), len(inputs))}
    if len(held) > 1:
        raise Refused(
            f"The lock has no kernel.commit, and the {len(candidates)} commits that hold its kernel, "
            f"{candidates[-1][:7]} to {candidates[0][:7]}, differ in the template's files, pins or "
            "tokens.css, so the lock can't say which one the site was made from. Name it with "
            "--base <commit>: the MechFrame commit the site was made from (`git log` in this "
            "checkout, around the day it was made)."
        )
    return candidates[0]


def _base(
    reader: _Reader, data: dict[str, Any], given: str | None, tip: str, ref: str
) -> tuple[str, str]:
    """The commit the site's copy came from, and how it was known."""
    root = reader.root
    files: dict[str, str] = data["kernel"]["files"]
    if given is not None:
        commit = gitref.commit_of(root, given)
        if commit is None:
            raise Refused(f"--base {given} isn't a commit in {root}.")
        if not _matches(reader, kernel_blobs(root, commit), files):
            raise Refused(
                f"--base {given} doesn't hold the kernel the lock records: name the commit the "
                "site was made from."
            )
        return commit, "--base"
    recorded = data["kernel"].get("commit")
    if recorded:
        commit = gitref.commit_of(root, recorded)
        if commit is None:
            raise Refused(
                f"The lock's kernel.commit {recorded[:7]} isn't in {root}: fetch it there, or "
                "name the site's base with --base <commit>."
            )
        return commit, "the lock"
    return _found_base(reader, files, tip, ref, worn(data)), "found by the lock's hashes"


def _entries(
    reader: _Reader,
    site: Path,
    data: dict[str, Any],
    base: str,
    tip: str,
    name: str | None,
    unread: list[str],
) -> list[Entry]:
    root = reader.root
    theme: str = data["theme"]
    entries: list[Entry] = []
    recorded: dict[str, str] = data["kernel"]["files"]
    old, now = kernel_blobs(root, base), kernel_blobs(root, tip)
    reader.load([*old.values(), *now.values()])
    for path in sorted(set(recorded) | set(now)):
        here = site / path
        entries.append(
            Entry(
                path=path,
                base=recorded.get(path),
                base_data=reader.data(old[path]) if path in old else None,
                new=reader.hash(now[path]) if path in now else None,
                new_data=reader.data(now[path]) if path in now else None,
                site=digest(here) if here.is_file() else None,
            )
        )
    themes = worn(data)
    old, now = template_blobs(root, base, themes), template_blobs(root, tip, themes)
    reader.load([*old.values(), *now.values()])
    for path in sorted(set(old) | set(now)):
        raw = [reader.data(found[path]) if path in found else None for found in (old, now)]
        if name is None and any(
            each is not None and new.NAME_MARK.encode() in each for each in raw
        ):
            unread.append(path)
            continue
        given, coming = (
            None if each is None else new.written_in(each, path, name or "", theme) for each in raw
        )
        here = site / path
        entries.append(
            Entry(
                path=path,
                base=None if given is None else digest_bytes(given),
                base_data=given,
                new=None if coming is None else digest_bytes(coming),
                new_data=coming,
                site=digest(here) if here.is_file() else None,
                template=True,
            )
        )
    # New in the site's own folders since the base: a template file may import it.
    old, now = own_blobs(root, base), own_blobs(root, tip)
    fresh = sorted(set(now) - set(old))
    reader.load([now[path] for path in fresh])
    needs_name: list[str] = []
    for path in fresh:
        theirs = reader.data(now[path])
        here = site / path
        if name is None and new.NAME_MARK.encode() in theirs:
            # Skipped while the lock moved on, it would never be offered again (CodeRabbit
            # on #114): the run stops instead, unless the site has its own file there.
            if not here.is_file():
                needs_name.append(path)
            continue
        coming = new.written_in(theirs, path, name or "", theme)
        entries.append(
            Entry(
                path=path,
                base=None,
                base_data=None,
                new=digest_bytes(coming),
                new_data=coming,
                site=digest(here) if here.is_file() else None,
                own=True,
            )
        )
    if needs_name:
        raise Refused(
            "New in the template's site folders, and written with the site's name: "
            + ", ".join(needs_name)
            + ". Put SITE_NAME=<the site's name> back in .env.example, as mechframe new wrote "
            "it, and run it again. Nothing was written."
        )
    return entries


def _module_entries(
    reader: _Reader, site: Path, module_id: str, recorded: dict[str, str], tip: str
) -> list[Entry]:
    """A module's files three ways. The lock's hashes are the base; `_old_copy` finds what they hash."""
    copies = layout.module_copies(module_id)
    now = _copied(reader.root, tip, copies)
    reader.load(blob for _, blob in now.values())
    entries: list[Entry] = []
    for path in sorted(set(recorded) | set(now)):
        here = site / path
        blob = now[path][1] if path in now else None
        entries.append(
            Entry(
                path=path,
                base=recorded.get(path),
                base_data=None,
                new=reader.hash(blob) if blob else None,
                new_data=reader.data(blob) if blob else None,
                site=digest(here) if here.is_file() else None,
                of=module_id,
                source=now[path][0] if path in now else _source(copies, path),
            )
        )
    return entries


def _source(copies: list[layout.Copy], path: str) -> str:
    """Where a site's file at `path` was copied from in the checkout."""
    for each in copies:
        if not each.folder and path == each.target:
            return each.source
    for each in copies:
        if each.folder and path.startswith(each.target + "/"):
            return f"{each.source}/{path[len(each.target) + 1 :]}"
    return ""


def _old_copy(reader: _Reader, entry: Entry, tip: str) -> bytes | None:
    """The copy the lock's hash was made from, looked up in the file's own history."""
    if entry.base is None or not entry.source:
        return None
    commits = gitref.touching(reader.root, tip, entry.source)
    found = gitref.objects(reader.root, [f"{commit}:{entry.source}" for commit in commits])
    for blob in dict.fromkeys(each for each in found if each is not None):
        if reader.hash(blob) == entry.base:
            return reader.data(blob)
    return None


def _manifest(reader: _Reader, module_id: str, tip: str, ref: str) -> dict[str, Any] | None:
    """The module's manifest at `tip`, or None where it has no such module, or hasn't built it."""
    blob = gitref.objects(reader.root, [f"{tip}:modules/{module_id}/module.json"])[0]
    if blob is None:
        return None
    data: dict[str, Any] = json.loads(reader.data(blob))
    if data.get("status") == "planned":
        return None
    problems = schema_problems("module", data, reader.root)
    if problems:
        raise Refused(
            f"{ref}'s modules/{module_id}/module.json doesn't validate: " + "; ".join(problems)
        )
    return data


def _said(reader: _Reader, commit: str) -> list[Update] | None:
    """`updates.json`'s entries at `commit`, or None where there's no such file yet."""
    blob = gitref.objects(reader.root, [f"{commit}:{updates.NAME}"])[0]
    if blob is None:
        return None
    data = json.loads(reader.data(blob))
    problems = schema_problems("updates", data, reader.root)
    if problems:
        raise Refused(f"{commit[:7]}'s {updates.NAME} doesn't validate: " + "; ".join(problems))
    return updates.read(data)


def _touched(
    reader: _Reader, outcome: Outcome, themes: Iterable[str]
) -> tuple[list[Update], list[str]]:
    """The entries new to the site, and whose copy in it is from before there were any."""
    root, tip, base = reader.root, outcome.new, outcome.base
    moved = {each.id: (each.was, each.now) for each in outcome.modules if each.was != each.now}
    changed = [*([updates.KERNEL] if base not in (None, tip) else []), *sorted(moved)]
    if not changed:
        return [], []
    now = _said(reader, tip)
    if now is None:
        return [], changed
    had = _said(reader, base) if base else []
    found = updates.fresh(now, had or [], kernel=base is not None, themes=themes, moved=moved)
    # A module's lock entry has no commit, so its version is held to the one it had when
    # `updates.json` began.
    began = gitref.touching(root, tip, updates.NAME)[-1]
    first = gitref.objects(root, [f"{began}:modules/{each}/module.json" for each in moved])
    unsaid = [updates.KERNEL] if had is None else []
    for (module_id, (was, _)), blob in zip(moved.items(), first, strict=True):
        if blob is not None:
            then = json.loads(reader.data(blob))["version"]
            if versions.parse(was) < versions.parse(then):
                unsaid.append(module_id)
    return found, unsaid


def _meets(version: str, written: str) -> bool:
    try:
        return ranges.satisfies(version, written)
    except ranges.RangeError:
        return False


def _unfit(
    kernel: str,
    manifests: dict[str, dict[str, Any]],
    have: dict[str, str],
    taken: set[str],
    env: str,
) -> list[str]:
    """What's wrong with the site this run would leave, where the run has a part in it.
    `taken` is what it takes; `manifests` and `have` are every module as it would be."""
    found: list[str] = []
    for module_id, manifest in sorted(manifests.items()):
        needs = manifest.get("requires", {})
        wants = needs.get("kernel")
        if wants and taken & {module_id, KERNEL} and not _meets(kernel, wants):
            found.append(f"{module_id} {have[module_id]} needs the kernel {wants}, not {kernel}")
        for other, written in sorted(needs.get("modules", {}).items()):
            if not taken & {module_id, other}:
                continue
            if other not in have:
                found.append(
                    f"{module_id} {have[module_id]} needs {other} {written}, which the site "
                    f"doesn't have: `mechframe add {other}` first"
                )
            elif not _meets(have[other], written):
                found.append(
                    f"{module_id} {have[module_id]} needs {other} {written}, not {have[other]}"
                )
        for other in sorted(set(manifest.get("conflicts", [])) & set(have)):
            if taken & {module_id, other}:
                found.append(f"{module_id} and {other} can't be in one site: they conflict")
        if module_id in taken:
            mine = {each["name"] for each in manifest.get("env", [])}
            others = settings.active(env, outside=module_id)
            for other, theirs in manifests.items():
                if other != module_id:
                    others |= {each["name"] for each in theirs.get("env", [])}
            if mine & others:
                shared = ", ".join(sorted(mine & others))
                found.append(f"{module_id} reads {shared}, which the site sets already")
    return found


def _newer(entry: Entry) -> str:
    return f"the new {entry.of}"


def judge(entry: Entry) -> Verdict:
    """The table's verdict for one file (the module's docstring)."""
    was, now, here = entry.base, entry.new, entry.site
    if was is None and now is None:
        return Verdict(entry.path, "unchanged")
    if was is None:
        if here is None:
            return Verdict(entry.path, "add", OWN_ADDED if entry.own else "")
        if here == now:
            return Verdict(entry.path, "same")
        if entry.own:
            return Verdict(entry.path, "keep", "the site's own")
        return Verdict(
            entry.path,
            "conflict",
            f"new in {entry.owner}, and the site has a file of its own there",
        )
    if now is None:
        if here is None:
            return Verdict(entry.path, "dropped")
        if here == was:
            return Verdict(entry.path, "delete")
        return Verdict(entry.path, "conflict", f"gone from {_newer(entry)}, and the site edited it")
    if here is None:
        if now == was:
            return Verdict(entry.path, "missing")
        return Verdict(
            entry.path, "conflict", f"missing from the site, and {_newer(entry)} changed it"
        )
    if here == now:
        return Verdict(entry.path, "unchanged" if was == now else "same")
    if here == was:
        return Verdict(entry.path, "write")
    if now == was:
        return Verdict(entry.path, "keep")
    return Verdict(entry.path, "conflict", "changed on both sides")


def _join(entry: Entry, site: Path) -> bytes | None:
    """The site's copy of a template's file with the new copy's change in it, when both changed
    it and in places apart; None when someone has to put them together."""
    if not entry.template or entry.base_data is None or entry.new_data is None:
        return None
    here = site / entry.path
    if not here.is_file():
        return None
    return gitref.joined(here.read_bytes(), entry.base_data, entry.new_data)


def _patch(entry: Entry, base: bytes | None, was: str, tip: str) -> bytes:
    """The new copy's change to the file since the site's copy, as a unified diff.
    `was` says where that copy is from; `base` is None where there was none."""
    try:
        before = (base or b"").replace(b"\r\n", b"\n").decode("utf-8")
        after = (entry.new_data or b"").replace(b"\r\n", b"\n").decode("utf-8")
    except UnicodeDecodeError:
        return (
            f"# {entry.path} isn't text: compare the site's file with {tip[:7]}'s by hand.\n"
        ).encode()
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{entry.path}" if base is not None else "/dev/null",
        tofile=f"b/{entry.path}" if entry.new_data is not None else "/dev/null",
    )
    head = f"# {entry.path}: {entry.owner}'s change from {was} to {tip[:7]}.\n"
    return (head + "".join(lines)).encode("utf-8")


def _command(outcome: Outcome, merged: Iterable[str]) -> str:
    parts = [f"python -m mechframe upgrade {' '.join(outcome.what)}", f'--site "{outcome.site}"']
    if outcome.ref != "main":
        parts.append(f"--from {outcome.ref}")
    if outcome.base_given is not None:
        parts.append(f"--base {outcome.base_given}")
    parts += [f"--merged {path}" for path in merged]
    return " ".join(parts)


def _write_patches(
    reader: _Reader, site: Path, outcome: Outcome, entries: dict[str, Entry], merged: list[str]
) -> None:
    folder = site / PATCHES
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for each in outcome.conflicts:
        entry = entries[each.path]
        base, was = entry.base_data, f"{(outcome.base or '')[:7]} (the site's copy)"
        if entry.of != KERNEL:
            base, was = _old_copy(reader, entry, outcome.new), "the site's copy"
            if base is None and entry.base is not None:
                was = "nothing (the site's copy isn't in this file's history, so all of it is here)"
        target = folder / f"{each.path}.patch"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_patch(entry, base, was, outcome.new))
    paths = [*merged, *(each.path for each in outcome.conflicts)]
    listed = "\n".join(f"  {each.path}: {each.why}" for each in outcome.conflicts)
    since = f" (base {outcome.base[:7]}, {outcome.how})" if outcome.base else ""
    whose = "the kernel" if outcome.what == (KERNEL,) else "MechFrame"
    text = (
        f"mechframe upgrade {' '.join(outcome.what)} stopped: {len(outcome.conflicts)} files "
        f"changed on both sides since the site's copy{since} and {whose} at "
        f"{outcome.new[:7]} ({outcome.ref}). Nothing else in the site was written.\n\n"
        f"Each .patch here is {whose}'s change to that file since the site's copy. Apply it to "
        "the site's file by hand, keeping the site's own change, then run it again from "
        "MechFrame's checkout, naming every file you merged:\n\n"
        f"  {_command(outcome, paths)}\n\n"
        f"The files:\n{listed}\n\n"
        "This folder goes once the upgrade runs through.\n"
    )
    (folder / "README.txt").write_text(text, encoding="utf-8", newline="\n")


def _clear_patches(site: Path) -> None:
    shutil.rmtree(site / PATCHES, ignore_errors=True)
    with suppress(OSError):
        (site / PATCHES).parent.rmdir()  # .mechframe/, when nothing else is in it


def _normal(path: str) -> str:
    return PurePosixPath(path.replace("\\", "/")).as_posix().removeprefix("./")


def run(
    site: Path,
    what: Sequence[str] = (KERNEL,),
    *,
    root: Path = ROOT,
    ref: str = "main",
    base: str | None = None,
    merged: Sequence[str] = (),
    dry_run: bool = False,
) -> Outcome:
    """Bring `what` in the site to `ref`'s. Raises Refused before writing anything."""
    if not gitref.is_repository(root):
        raise Refused(
            f"{root} isn't a Git checkout: mechframe upgrade reads the kernel from Git. "
            "Run it from a clone of MechFrame."
        )
    if not site.is_dir():
        raise Refused(f"{site} isn't a folder: is this a MechFrame site?")
    with _busy(site):
        # Read while held, so an add or remove that ends meanwhile isn't written over (Codex on #111).
        try:
            data = lock.read(site, root)
        except lock.LockError as error:
            raise Refused("; ".join(error.problems)) from None
        return _run(
            site, data, root, tuple(what), ref, base, [_normal(each) for each in merged], dry_run
        )


def _chosen(data: dict[str, Any], what: tuple[str, ...]) -> tuple[bool, list[str]]:
    """Whether the kernel is taken, and which of the site's modules."""
    installed: dict[str, Any] = data["modules"]
    if ALL in what:
        if len(what) > 1:
            raise Refused("`all` is the kernel and every module the site has: name it alone.")
        return True, sorted(installed)
    ids = sorted(set(what) - {KERNEL})
    strange = [each for each in ids if each not in installed]
    if strange:
        raise Refused(
            f"{', '.join(strange)} {'is' if len(strange) == 1 else 'are'}n't in the site. "
            f"Name the kernel, all, or its modules: {', '.join(sorted(installed)) or 'none'}."
        )
    return KERNEL in what, ids


def _forward(reader: _Reader, data: dict[str, Any], tip: str, ref: str, moved: list[Moved]) -> None:
    """Refuses a run that would take the site back: its database can't follow."""
    recorded = data["kernel"].get("commit")
    if recorded and recorded != tip and gitref.is_ancestor(reader.root, tip, recorded):
        raise Ahead(
            f"The site's copy ({recorded[:7]}) is newer than {ref} ({tip[:7]}): an upgrade never "
            "goes back, since the site's database can't."
        )
    back = [each for each in moved if versions.parse(each.now) < versions.parse(each.was)]
    if back:
        listed = ", ".join(f"{each.id} {each.was} (there, {each.now})" for each in back)
        raise Ahead(
            f"The site has newer copies than {ref}: {listed}. An upgrade never goes back, since "
            "the site's database can't."
        )


def _run(
    site: Path,
    data: dict[str, Any],
    root: Path,
    what: tuple[str, ...],
    ref: str,
    given: str | None,
    merged: list[str],
    dry_run: bool,
) -> Outcome:
    with_kernel, ids = _chosen(data, what)
    if given is not None and not with_kernel:
        raise Refused("--base names the kernel's base: it goes with `upgrade kernel` or `all`.")
    tip = gitref.commit_of(root, ref)
    if tip is None:
        raise Refused(
            f"There's no commit {ref} in {root}: name a branch, tag or commit with --from."
        )
    reader = _Reader(root)
    installed: dict[str, dict[str, Any]] = data["modules"]
    coming = {each: _manifest(reader, each, tip, ref) for each in ids}
    absent = [each for each, manifest in coming.items() if manifest is None]
    if absent and what != (ALL,):
        raise Refused(f"{ref} has no module {', '.join(absent)} to take.")
    manifests = {each: manifest for each, manifest in coming.items() if manifest is not None}
    moved = [
        Moved(each, installed[each]["version"], manifest["version"])
        for each, manifest in manifests.items()
    ]
    _forward(reader, data, tip, ref, moved)

    entries: list[Entry] = []
    unread: list[str] = []
    base, how = None, ""
    kernel_version: str = data["kernel"]["version"]
    updated = {**data, "mechframe": __version__, "modules": dict(installed)}
    if with_kernel:
        for theme, blob in zip(
            _themes(data),
            gitref.objects(root, [f"{tip}:{each}" for each in worn(data)]),
            strict=True,
        ):
            if blob is None:
                raise Refused(f"{ref} has no theme {theme}, one this site uses.")
        base, how = _base(reader, data, given, tip, ref)
        now = kernel_blobs(root, tip)
        if KERNEL_MANIFEST not in now:
            raise Refused(f"{ref} has no kernel/kernel.json.")
        kernel_manifest = json.loads(reader.data(now[KERNEL_MANIFEST]))
        kernel_version = kernel_manifest["version"]
        entries += _entries(reader, site, data, base, tip, site_name(site), unread)
        updated["spec"] = kernel_manifest["spec"]
        updated["kernel"] = {
            "version": kernel_version,
            "files": {path: reader.hash(blob) for path, blob in now.items()},
            "commit": tip,
        }
    for module_id, manifest in manifests.items():
        found = _module_entries(reader, site, module_id, installed[module_id]["files"], tip)
        entries += found
        updated["modules"][module_id] = {
            **installed[module_id],
            "version": manifest["version"],
            "files": {each.path: each.new for each in found if each.new is not None},
        }

    env_path = site / settings.ENV
    env_text = env_path.read_text("utf-8") if env_path.is_file() else ""
    if manifests:
        problems = _unfit(
            kernel_version,
            {each: manifests.get(each) or modules.site_manifest(site, each) for each in installed},
            {each: entry["version"] for each, entry in updated["modules"].items()},
            {*manifests, *([KERNEL] if with_kernel else [])},
            env_text,
        )
        if problems:
            hint = "" if what == (ALL,) else " `mechframe upgrade all` takes everything together."
            raise Refused("; ".join(problems) + f". Nothing was written.{hint}")

    by_path = {each.path: each for each in entries}
    verdicts = [judge(each) for each in entries]
    # A merge may settle a file outright (the new copy taken whole, or a file the kernel
    # removed deleted): it's no longer a conflict and follows the table, so the command
    # README.txt gives still runs (Codex on #111). Only a path it doesn't compare is refused.
    compared = {each.path for each in verdicts}
    stray = [path for path in merged if path not in compared]
    if stray:
        raise Refused(
            f"--merged {', '.join(stray)}: not a file this upgrade compares, so there's nothing "
            "to merge. Name the files it listed."
        )
    verdicts = [
        Verdict(each.path, "merged") if each.kind == "conflict" and each.path in merged else each
        for each in verdicts
    ]
    joined: dict[str, bytes] = {}
    for at, each in enumerate(verdicts):
        both = _join(by_path[each.path], site) if each.kind == "conflict" else None
        if both is not None:
            joined[each.path] = both
            verdicts[at] = Verdict(each.path, "join", "both changes, in places apart")
    fresh: set[str] = set()
    if base is not None:
        env = [
            gitref.objects(root, [f"{commit}:{new.TEMPLATE}/{settings.ENV}"])[0]
            for commit in (base, tip)
        ]
        fresh = (
            _settings(reader.data(env[1]) if env[1] else None)
            - _settings(reader.data(env[0]) if env[0] else None)
            - _settings(env_text.encode("utf-8"))
        )
    outcome = Outcome(
        site=site,
        ref=ref,
        base=base,
        new=tip,
        from_version=data["kernel"]["version"],
        to_version=kernel_version,
        how=how,
        what=what,
        modules=moved,
        absent=absent,
        left=(
            sorted(set(installed) - set(ids))
            if any(each.path in new.REQUIREMENTS and each.kind in TAKEN for each in verdicts)
            else []
        ),
        verdicts=verdicts,
        dry_run=dry_run,
        unread=unread,
        settings=sorted(fresh),
        base_given=given,
    )
    # A module's settings go into the site's files here, unlike the kernel's, which are printed.
    resettled: dict[str, dict[str, Any]] = {}
    for module_id, manifest in manifests.items():
        had = modules.site_manifest(site, module_id).get("env", [])
        if manifest["env"] != had:
            resettled[module_id] = manifest
            names = {one["name"] for one in had}
            needed = {one["name"] for one in had if one["required"]}
            outcome.module_settings += [
                (module_id, one) for one in manifest["env"] if one["name"] not in names
            ]
            outcome.needed += [
                (module_id, one)
                for one in manifest["env"]
                if one["required"] and one["name"] not in needed
            ]
    outcome.updates, outcome.unsaid = _touched(reader, outcome, _themes(data))
    for each in verdicts:
        coming_data = by_path[each.path].new_data
        if each.kind == "add" and coming_data is not None:
            step = updates.migration(each.path, coming_data)
            if step is not None:
                outcome.migrations.append(step)
    if dry_run:
        return outcome
    if outcome.conflicts:
        _write_patches(reader, site, outcome, by_path, merged)
        return outcome
    changes = [each for each in verdicts if each.kind in WRITES]
    if not changes and lock.text(updated, root) == lock.text(data, root):
        _clear_patches(site)
        return outcome
    try:
        texts = _resettled(site, resettled)
    except (settings.SettingsError, modules.Refused) as error:
        raise Refused(str(error)) from None
    journal = modules.Journal()
    try:
        for each in changes:
            target = site / each.path
            if each.kind == "delete":
                journal.delete(target)
            else:
                written = joined.get(each.path, by_path[each.path].new_data)
                if written is None:  # never: an add or a write has a new copy
                    raise RuntimeError(f"{each.path} has no new copy to write.")
                journal.write(target, written)
        for relative, text in texts.items():
            journal.write(site / relative, text)
        if manifests:
            modules.write_registries(journal, site, sorted(installed))
        journal.write(site / lock.NAME, lock.text(updated, root).encode("utf-8"))
    except BaseException:
        journal.undo()
        raise
    outcome.wrote = True
    _clear_patches(site)
    return outcome


def _resettled(site: Path, changed: dict[str, dict[str, Any]]) -> dict[str, bytes]:
    """`.env.example` and `railway.ts` with each changed module's settings, as `add` writes them."""
    if not changed:
        return {}
    env, env_ending = modules.site_text(site, settings.ENV)
    script, script_ending = modules.site_text(site, settings.RAILWAY)
    for module_id, manifest in changed.items():
        env = settings.env_with(env, module_id, manifest["env"])
        script = settings.railway_with(script, module_id, [one["name"] for one in manifest["env"]])
    return {
        settings.ENV: registries.encoded(env, env_ending),
        settings.RAILWAY: registries.encoded(script, script_ending),
    }


def _verdict_line(each: Verdict) -> str:
    line = f"{each.kind:<7} {each.path}"
    return f"{line} ({each.why})" if each.why else line


def next_commands(outcome: Outcome) -> list[str]:
    """What the site's folder runs once the files are in, for its own Python and Node."""
    taken = {each.path for each in outcome.verdicts if each.kind in TAKEN}
    found = []
    if taken & set(new.REQUIREMENTS):
        found.append(steps.install())
    if taken & {"web/package.json", "web/package-lock.json"}:
        found += steps.in_web("ci")
    found += [steps.on_the_path(), steps.migrate(), steps.test_server(), steps.tests()]
    if any(path.startswith("web/") for path in taken):
        found += steps.in_web("run typecheck", "test", "run build")
    return found


def _next_steps(outcome: Outcome) -> list[str]:
    found = [*next_commands(outcome), steps.check(outcome.site)]
    return ["", "Next, in the site's folder:", *(f"  {each}" for each in found)]


def _span(outcome: Outcome) -> str:
    """What the run takes, from which version to which."""
    parts = []
    if outcome.base:
        parts.append(
            f"the kernel {outcome.from_version} (base {outcome.base[:7]}, {outcome.how}) to "
            f"{outcome.to_version}"
        )
    moved = [each for each in outcome.modules if each.was != each.now]
    parts += [f"{each.id} {each.was} to {each.now}" for each in moved]
    same = len(outcome.modules) - len(moved)
    if same:
        parts.append(f"{same} module{'' if same == 1 else 's'} at the same version")
    return f"{', '.join(parts)} ({outcome.new[:7]}, {outcome.ref})"


def lines(outcome: Outcome) -> list[str]:
    """What the run did, or would do, and what's next."""
    shown = [each for each in outcome.verdicts if each.kind not in ("unchanged", "dropped")]
    span = _span(outcome)
    found: list[str] = []
    if outcome.dry_run:
        found.append(f"Would upgrade {span}; nothing was written:")
        found += [f"  {_verdict_line(each)}" for each in shown] or ["  nothing to change"]
    elif outcome.conflicts:
        found += [
            f"Stopped: {len(outcome.conflicts)} files changed on both sides, so nothing was "
            f"written but the diffs in {PATCHES}/ (its README.txt says how to merge them):",
            *(f"  {_verdict_line(each)}" for each in outcome.conflicts),
            "Merge each into the site's file, then run it again with --merged <path> for "
            "every one you merged.",
        ]
    elif not outcome.wrote:
        have = "kernel is" if outcome.what == (KERNEL,) else "copy is"
        found.append(
            f"The site's {have} already {outcome.ref}'s ({outcome.new[:7]}): nothing to write."
        )
    else:
        found.append(
            f"Upgraded {span}: {outcome.count('add')} added, {outcome.count('write')} written, "
            f"{outcome.count('delete')} deleted; {outcome.count('keep')} kept as the site's edits, "
            f"{outcome.count('merged')} merged."
        )
        both = [each.path for each in outcome.verdicts if each.kind == "join"]
        if both:
            found.append(
                "Changed on both sides in places apart, so each has the two changes: "
                + ", ".join(both)
            )
    if outcome.absent:
        found.append(
            f"Left as they are, since {outcome.ref} has no such module: "
            + ", ".join(outcome.absent)
        )
    if outcome.left and not outcome.conflicts:
        found.append(
            "The Python pins are new, and these modules are left as they are: "
            + ", ".join(outcome.left)
            + ". A library's new version can break a module's old copy: take them too, with "
            "`mechframe upgrade all`, before this goes live."
        )
    if outcome.unread:
        found.append(
            "Not compared, since .env.example has no SITE_NAME to write in: "
            + ", ".join(outcome.unread)
            + ". Each is kept as it is."
        )
    if outcome.settings:
        found.append(
            "New settings in the template, to add to .env.example and to .railway/railway.ts "
            "(as preserve()): " + ", ".join(outcome.settings)
        )
    if outcome.module_settings:
        written = "written into" if outcome.wrote else "for"
        found.append(
            f"New settings, {written} {settings.ENV} and {settings.RAILWAY}, to set in .env and in "
            "Railway's variables:"
        )
        found += [modules.setting_line(each) for _, each in outcome.module_settings]
    # A conflict has its own words above.
    waits = [each for each in outcome.held if each.why != "conflict"]
    if waits:
        found.append("For the site's owner to see before it goes live:")
        found += [f"  {each.says}" for each in waits]
    yours = [each.path for each in outcome.verdicts if each.kind == "add" and each.why == OWN_ADDED]
    if outcome.wrote and yours:
        found.append(
            "New in the template's site folders, written since there was none, and the site's "
            "own from now on: " + ", ".join(yours)
        )
    if outcome.wrote:
        found += _next_steps(outcome)
    return found


def as_json(outcome: Outcome) -> dict[str, Any]:
    """The run for a program: what it brings, and why it should wait (`held`, empty when it
    needn't)."""
    kinds = {
        "added": "add",
        "written": "write",
        "joined": "join",
        "deleted": "delete",
        "kept": "keep",
        "merged": "merged",
        "same": "same",
    }
    return {
        "what": list(outcome.what),
        "from": outcome.ref,
        "commit": outcome.new,
        "base": outcome.base,
        "dry_run": outcome.dry_run,
        "wrote": outcome.wrote,
        "kernel": (
            {"was": outcome.from_version, "now": outcome.to_version} if outcome.base else None
        ),
        "modules": [
            {"id": each.id, "was": each.was, "now": each.now}
            for each in outcome.modules
            if each.was != each.now
        ],
        "files": {
            name: [each.path for each in outcome.verdicts if each.kind == kind]
            for name, kind in kinds.items()
        },
        "conflicts": [{"path": each.path, "why": each.why} for each in outcome.conflicts],
        "settings": [
            *({"of": KERNEL, "name": name} for name in outcome.settings),
            *(
                {"of": of, "name": each["name"], "required": each["required"]}
                for of, each in outcome.module_settings
            ),
        ],
        "migrations": [each.as_json() for each in outcome.migrations],
        "updates": [each.as_json() for each in outcome.updates],
        "left": outcome.left,
        "held": [each.as_json() for each in outcome.held],
        "next": next_commands(outcome),
    }


def refusal_json(refusal: Refused) -> dict[str, Any]:
    """A run that was refused, for a program: it waits, and says why."""
    return {"refused": str(refusal), "held": [Held("refused", str(refusal)).as_json()]}
