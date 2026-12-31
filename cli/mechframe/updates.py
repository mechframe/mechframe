"""What an update touches, for a site's owner (`dev plans/contracts/site-updates.md`,
part 2; SPEC.md section 13; decision 0130).

`updates.json` in the checkout says what each change to the kernel or a module
touches: a design, a setting, money, or none of them. An upgrade names the
entries that are new to the site, and `held` says in plain words why an owner
should look before it goes live. A site that updates by itself waits on any of:

- a file both sides changed;
- a new setting a module can't run without;
- a migration marked `destructive = True`;
- an entry new to the site that touches anything;
- a copy from before `updates.json` was there, since nothing says what the
  changes since it touch.

Which entries are new: the kernel's by the base commit's own `updates.json`; a
module's by its version, since the lock doesn't hold the commit a module came from.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mechframe import versions

NAME = "updates.json"
KERNEL = "kernel"
#: What a change may touch, in the order they're said.
TOUCHES = ("design", "settings", "money")
#: Where a site keeps its migrations: `kernel/`, then a folder for each module.
MIGRATIONS = "backend/migrations/"


@dataclass(frozen=True)
class Update:
    """One entry of `updates.json`."""

    id: str
    module: str
    touches: tuple[str, ...]
    says: str
    version: str | None = None
    theme: str | None = None

    def as_json(self) -> dict[str, Any]:
        found: dict[str, Any] = {"id": self.id, "module": self.module}
        if self.version is not None:
            found["version"] = self.version
        if self.theme is not None:
            found["theme"] = self.theme
        return {**found, "touches": list(self.touches), "says": self.says}


@dataclass(frozen=True)
class Migration:
    """A migration the site doesn't have yet."""

    of: str
    revision: str
    destructive: bool

    def as_json(self) -> dict[str, Any]:
        return {"of": self.of, "revision": self.revision, "destructive": self.destructive}


@dataclass(frozen=True)
class Held:
    """One reason an update waits for the site's owner."""

    why: str
    says: str

    def as_json(self) -> dict[str, str]:
        return {"why": self.why, "says": self.says}


def read(data: Mapping[str, Any]) -> list[Update]:
    """The entries of an `updates.json` that meets its schema."""
    return [
        Update(
            id=each["id"],
            module=each["module"],
            touches=tuple(one for one in TOUCHES if one in each["touches"]),
            says=each["says"],
            version=each.get("version"),
            theme=each.get("theme"),
        )
        for each in data["updates"]
    ]


def fresh(
    now: Iterable[Update],
    had: Iterable[Update],
    *,
    kernel: bool,
    themes: Iterable[str],
    moved: Mapping[str, tuple[str, str]],
) -> list[Update]:
    """The entries new to a site that has `themes`. `had` are those its kernel's commit had; `moved` is each module
    the run takes, with its version in the site and the new one."""
    known, wears = {each.id for each in had}, set(themes)
    found = []
    for each in now:
        if each.theme is not None and each.theme not in wears:
            continue
        if each.module == KERNEL:
            if kernel and each.id not in known:
                found.append(each)
        elif each.module in moved and each.version is not None:
            was, to = (versions.parse(one) for one in moved[each.module])
            if was < versions.parse(each.version) <= to:
                found.append(each)
    return found


def migration(path: str, data: bytes) -> Migration | None:
    """The migration in a site's file at `path`, or None when it holds none. Read, never run:
    a `destructive` that isn't written out as True or False counts as True, as
    `kernel.migrate` takes any true value."""
    if not path.startswith(MIGRATIONS) or not path.endswith(".py"):
        return None
    revision: str | None = None
    destructive = False
    for node in ast.parse(data).body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        names = {each.id for each in targets if isinstance(each, ast.Name)}
        plain = value.value if isinstance(value, ast.Constant) else None
        if "revision" in names and isinstance(plain, str):
            revision = plain
        if "destructive" in names:
            destructive = bool(plain) if isinstance(value, ast.Constant) else True
    if revision is None:
        return None
    return Migration(path.removeprefix(MIGRATIONS).split("/", 1)[0], revision, destructive)


def listed(words: Sequence[str]) -> str:
    """`a`, `a and b`, or `a, b and c`."""
    if len(words) < 2:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def _sentence(text: str) -> str:
    said = " ".join(text.split())
    return said if said.endswith((".", "!", "?")) else f"{said}."


def named(each: Update) -> str:
    """Whose change it is, as a sentence starts."""
    if each.module == KERNEL:
        return "The kernel" if each.theme is None else f"The {each.theme} theme"
    return f"{each.module} {each.version}"


def touched(each: Update) -> Held:
    """Why an entry that touches something waits."""
    return Held("touches", f"{named(each)} touches {listed(each.touches)}: {_sentence(each.says)}")


def held(
    *,
    conflicts: Sequence[str],
    settings: Iterable[tuple[str, Mapping[str, Any]]],
    migrations: Iterable[Migration],
    updates: Iterable[Update],
    unsaid: Sequence[str],
) -> list[Held]:
    """Every reason the update waits, in the order an owner would want them. `unsaid` is
    whose copy in the site is from before `updates.json`."""
    found = []
    if conflicts:
        files = "a file" if len(conflicts) == 1 else f"{len(conflicts)} files"
        found.append(
            Held(
                "conflict",
                f"This site and MechFrame both changed {files}, so the two have to be merged by "
                f"hand: {listed(conflicts)}.",
            )
        )
    for of, setting in settings:
        if setting["required"]:
            found.append(
                Held(
                    "settings",
                    f"{of} can't run without a new setting, {setting['name']}: "
                    f"{_sentence(setting['description'])}",
                )
            )
    for step in migrations:
        if step.destructive:
            found.append(
                Held(
                    "migration",
                    f"{'The kernel' if step.of == KERNEL else step.of}'s migration "
                    f"{step.revision} removes or rewrites data the site already has.",
                )
            )
    found += [touched(each) for each in updates if each.touches]
    if unsaid:
        copies = ["the kernel" if each == KERNEL else each for each in unsaid]
        found.append(
            Held(
                "unsaid",
                f"The site's copy of {listed(copies)} is from before MechFrame said what each "
                "change touches, so someone has to read these changes.",
            )
        )
    return found
