"""`mechframe add <id>` and `mechframe remove <id>` (SPEC.md section 12; the
K5 contract §2 and §4 item 4; decision 0050).

`add` runs SPEC 12's steps 1 to 5. It checks the module against the lock (its
`requires` and `conflicts`, the kernel's version, settings no one else sets)
and writes nothing on a refusal. A module it requires that the site doesn't
have comes in with it, first, checked the same way (decision 0145). Then it
copies them, writes both registries, their settings into `.env.example` and
`.railway/railway.ts`, and their versions and hashes into the lock. It prints
steps 6 and 7 (migrations, tests) for the site's own Python to run.

`remove` refuses while another module requires its module. It removes the
module's code (its backend package with its manifest, and its web folder),
its registry entries and its lock entry, and comments its settings out. It
keeps the module's tables and, so the database's version stays known to
Alembic, its migrations in `backend/migrations/<id>/`; its `railway.ts`
lines stay too, so an apply keeps what the owner typed into Railway.

`--dry-run` makes every check, says what it would do and writes nothing.

Each runs whole or not at all: a failure half-way puts every file back. A run
holds the site by `.mechframe-busy` from its first read to its last write,
so two that overlap never plan from the same old lock.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

from mechframe import layout, lock, ranges, registries, settings, steps
from mechframe.hashes import digest
from mechframe.source import ROOT, load_json, module_dirs, module_manifest, package, schema_problems

BUSY = ".mechframe-busy"
_ID = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")


class Refused(Exception):
    """`add` or `remove` won't do it; the message says why. Nothing was written."""


@dataclass
class Journal:
    """Every file a run changes, with what it held, so `undo` puts each back."""

    before: dict[Path, bytes | None] = field(default_factory=dict)
    folders: list[Path] = field(default_factory=list)

    def _keep(self, path: Path) -> None:
        if path not in self.before:
            self.before[path] = path.read_bytes() if path.is_file() else None

    def _parents(self, path: Path) -> None:
        missing = [parent for parent in path.parents if not parent.exists()]
        self.folders += reversed(missing)
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, path: Path, data: bytes) -> None:
        self._keep(path)
        self._parents(path)
        path.write_bytes(data)

    def copy(self, source: Path, target: Path) -> None:
        self._keep(target)
        self._parents(target)
        shutil.copyfile(source, target)

    def delete(self, path: Path) -> None:
        self._keep(path)
        path.unlink()

    def undo(self) -> None:
        for path, data in reversed(list(self.before.items())):
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for folder in reversed(self.folders):
            with suppress(OSError):  # not empty, or gone already
                folder.rmdir()


@contextmanager
def _busy(site: Path) -> Iterator[None]:
    """This run's hold on the site, from its first read to its last write, so
    two runs that overlap can't both plan from the old lock (Codex on #94)."""
    if not site.is_dir():
        raise Refused(f"{site} isn't a folder: is this a MechFrame site?")
    claim = site / BUSY
    try:
        claim.open("x").close()
    except FileExistsError:
        raise Refused(
            f"Another mechframe add or remove is writing to {site}. If none is, "
            f"one stopped half-way: delete {BUSY} there and run it again."
        ) from None
    try:
        yield
    finally:
        claim.unlink(missing_ok=True)


@dataclass(frozen=True)
class Added:
    site: Path
    id: str
    version: str
    files: int
    settings: list[dict[str, Any]]
    migrations: bool
    #: False on a dry run
    wrote: bool = True


@dataclass(frozen=True)
class Removed:
    site: Path
    id: str
    files: int
    edited: list[str]
    added: list[str]
    migrations: bool
    railway: list[str]
    #: False on a dry run
    wrote: bool = True


def _lock(site: Path, root: Path) -> dict[str, Any]:
    try:
        return lock.read(site, root)
    except lock.LockError as error:
        raise Refused("; ".join(error.problems)) from None


def built(root: Path = ROOT) -> list[str]:
    """Every module this checkout has built: not a scaffold, not planned."""
    found = []
    for folder in module_dirs(root):
        data = load_json(folder / "module.json")
        if data.get("status") != "planned":
            found.append(folder.name)
    return found


def checked_manifest(module_id: str, root: Path = ROOT) -> dict[str, Any]:
    """The checkout's manifest for a module it has built. Raises Refused."""
    if not _ID.match(module_id):
        raise Refused(f"{module_id!r} can't be a module's id.")
    known = built(root)
    data = module_manifest(module_id, root)
    if data is None or module_id not in [folder.name for folder in module_dirs(root)]:
        listed = ", ".join(known) or "none yet"
        raise Refused(f"This checkout has no module {module_id}. Its modules: {listed}.")
    if data.get("status") == "planned":
        listed = ", ".join(known) or "none yet"
        raise Refused(f"{module_id} isn't built yet: it's planned. Built: {listed}.")
    problems = schema_problems("module", data, root)
    if problems:
        raise Refused(f"modules/{module_id}/module.json doesn't validate: " + "; ".join(problems))
    return data


def site_manifest(site: Path, module_id: str) -> dict[str, Any]:
    """A module's manifest as the site has it (its copy), else nothing."""
    path = site / "backend" / "modules" / package(module_id) / "module.json"
    try:
        data: dict[str, Any] = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data


def _meets(version: str, written: str, what: str) -> bool:
    try:
        return ranges.satisfies(version, written)
    except ranges.RangeError as error:
        raise Refused(f"{what}: {error}") from None


def site_text(site: Path, relative: str) -> tuple[str, str]:
    """A site file's text with LF line endings, and its own line ending."""
    path = site / relative
    try:
        raw = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise Refused(
            f"{relative} is missing from {site}: is it a site `mechframe new` made?"
        ) from None
    ending = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), ending


def _order(module_id: str, installed: Iterable[str], root: Path) -> list[str]:
    """The module and every one it needs that the site doesn't have, each after those it needs."""
    have = set(installed)
    ordered: list[str] = []

    def visit(each: str, path: tuple[str, ...]) -> None:
        if each in have or each in ordered:
            return
        if each in path:
            raise Refused(f"These require each other in a loop: {' -> '.join([*path, each])}.")
        try:
            needs = checked_manifest(each, root)["requires"].get("modules", {})
        except Refused as refusal:
            raise Refused(f"{path[-1]} needs {each}. {refusal}" if path else str(refusal)) from None
        for other in sorted(needs):
            visit(other, (*path, each))
        ordered.append(each)

    visit(module_id, ())
    return ordered


def _plan_add(site: Path, data: dict[str, Any], module_id: str, root: Path) -> list[dict[str, Any]]:
    """The manifests of what `add` brings, in the order it brings them. Every refusal it makes
    is made here, before it writes anything."""
    installed = data["modules"]
    if module_id in installed:
        raise Refused(
            f"{module_id} {installed[module_id]['version']} is in the site already. "
            f"`mechframe upgrade {module_id}` takes its newer copy."
        )
    # The site as it would be: each module coming in is checked against those before it too.
    have = {each: entry["version"] for each, entry in installed.items()}
    manifests = {each: site_manifest(site, each) for each in installed}
    kernel = data["kernel"]["version"]
    env, _ = site_text(site, settings.ENV)
    coming: list[dict[str, Any]] = []
    for each in _order(module_id, installed, root):
        manifest = checked_manifest(each, root)
        _fits(site, kernel, manifest, have, manifests, [one["id"] for one in coming], env)
        coming.append(manifest)
        have[each] = manifest["version"]
        manifests[each] = manifest
    return coming


def _fits(
    site: Path,
    kernel: str,
    manifest: dict[str, Any],
    have: dict[str, str],
    manifests: dict[str, dict[str, Any]],
    coming: Iterable[str],
    env: str,
) -> None:
    """Refuses a module that can't join a site holding `have`, `manifests` theirs and `coming`
    the ones this run brings."""
    module_id = manifest["id"]
    needs = manifest["requires"]
    if not _meets(kernel, needs["kernel"], f"{module_id}'s requires.kernel"):
        raise Refused(f"{module_id} needs the kernel {needs['kernel']}; the site's is {kernel}.")
    for other, written in sorted(needs.get("modules", {}).items()):
        if not _meets(have[other], written, f"{module_id}'s requires.modules.{other}"):
            whose = "this brings" if other in coming else "the site has"
            raise Refused(f"{module_id} needs {other} {written}; {whose} {other} {have[other]}.")
    clashes = sorted(set(manifest["conflicts"]) & set(have))
    clashes += sorted(
        other
        for other in have
        if module_id in manifests[other].get("conflicts", []) and other not in clashes
    )
    if clashes:
        raise Refused(f"{module_id} and {', '.join(clashes)} can't be in one site: they conflict.")
    taken = settings.active(env, outside=module_id)
    for theirs in manifests.values():
        taken |= {each["name"] for each in theirs.get("env", [])}
    shared = sorted({each["name"] for each in manifest["env"]} & taken)
    if shared:
        raise Refused(f"{module_id} reads {', '.join(shared)}, which the site sets already.")
    for each in layout.module_copies(module_id):
        if each.folder and each.target.startswith("backend/migrations/"):
            continue  # a `remove` keeps a module's migrations
        if (site / each.target).exists():
            raise Refused(
                f"{each.target} is in the site, but {module_id} isn't in its lock: "
                "move it away, or put back the lock that had it."
            )


def check_recipe(template: Path, kernel: str, module_ids: Sequence[str], root: Path) -> None:
    """Refuses what `add` would, for a site not made yet: `module_ids`, each after those it
    needs, on the `template` alone."""
    env, _ = site_text(template, settings.ENV)
    script, _ = site_text(template, settings.RAILWAY)
    have: dict[str, str] = {}
    manifests: dict[str, dict[str, Any]] = {}
    for module_id in module_ids:
        manifest = checked_manifest(module_id, root)
        _fits(template, kernel, manifest, have, manifests, have, env)
        try:
            env = settings.env_with(env, module_id, manifest["env"])
            names = [each["name"] for each in manifest["env"]]
            script = settings.railway_with(script, module_id, names)
        except settings.SettingsError as error:
            raise Refused(str(error)) from None
        have[module_id] = manifest["version"]
        manifests[module_id] = manifest


def _bound(site: Path, module_ids: list[str]) -> list[str]:
    """The modules whose web binding the site has."""
    return [
        each
        for each in module_ids
        if (site / "web" / "src" / "modules" / each / "module.web.ts").is_file()
    ]


def write_registries(journal: Journal, site: Path, module_ids: list[str]) -> None:
    for relative, text in (
        (registries.PYTHON, registries.python(module_ids)),
        (registries.WEB, registries.web(_bound(site, module_ids))),
    ):
        path = site / relative
        journal.write(path, registries.encoded(text, registries.newline(path)))


def _write_lock(journal: Journal, site: Path, data: dict[str, Any], root: Path) -> None:
    journal.write(site / lock.NAME, lock.text(data, root).encode("utf-8"))


def add(
    site: Path,
    module_id: str,
    *,
    root: Path = ROOT,
    today: date | None = None,
    dry_run: bool = False,
) -> list[Added]:
    """Add the module to the site, after any it needs that the site doesn't have. Raises
    Refused, having written nothing."""
    with _busy(site):
        return _add(site, module_id, root, today, dry_run)


def _add(site: Path, module_id: str, root: Path, today: date | None, dry_run: bool) -> list[Added]:
    data = _lock(site, root)
    manifests = _plan_add(site, data, module_id, root)
    env, env_ending = site_text(site, settings.ENV)
    script, script_ending = site_text(site, settings.RAILWAY)
    try:
        for manifest in manifests:
            env = settings.env_with(env, manifest["id"], manifest["env"])
            names = [each["name"] for each in manifest["env"]]
            script = settings.railway_with(script, manifest["id"], names)
    except settings.SettingsError as error:
        raise Refused(str(error)) from None
    coming = {
        manifest["id"]: layout.files(root, layout.module_copies(manifest["id"]))
        for manifest in manifests
    }
    added = [
        Added(
            site,
            manifest["id"],
            manifest["version"],
            len(coming[manifest["id"]]),
            list(manifest["env"]),
            any(
                target.startswith(f"backend/migrations/{manifest['id']}/")
                for _, target in coming[manifest["id"]]
            ),
            wrote=not dry_run,
        )
        for manifest in manifests
    ]
    if dry_run:
        return added
    journal = Journal()
    try:
        for each in added:
            copied: dict[str, str] = {}
            for source, target in coming[each.id]:
                journal.copy(source, site / target)
                copied[target] = digest(site / target)
            data["modules"][each.id] = {
                "version": each.version,
                "added": (today or date.today()).isoformat(),
                "files": dict(sorted(copied.items())),
            }
        write_registries(journal, site, sorted(data["modules"]))
        journal.write(site / settings.ENV, registries.encoded(env, env_ending))
        journal.write(site / settings.RAILWAY, registries.encoded(script, script_ending))
        _write_lock(journal, site, data, root)
    except BaseException:
        journal.undo()
        raise
    return added


def _module_folders(module_id: str) -> list[str]:
    """What `remove` takes away: the module's code, not its migrations."""
    return [f"backend/modules/{package(module_id)}", f"web/src/modules/{module_id}"]


def remove(site: Path, module_id: str, *, root: Path = ROOT, dry_run: bool = False) -> Removed:
    """Remove the module from the site, keeping its tables. Raises Refused, having written nothing."""
    with _busy(site):
        return _remove(site, module_id, root, dry_run)


def _remove(site: Path, module_id: str, root: Path, dry_run: bool) -> Removed:
    data = _lock(site, root)
    installed = data["modules"]
    if module_id not in installed:
        raise Refused(
            f"{module_id} isn't in the site. Its modules: {', '.join(sorted(installed)) or 'none'}."
        )
    needing = sorted(
        other
        for other in installed
        if other != module_id
        and module_id in site_manifest(site, other).get("requires", {}).get("modules", {})
    )
    if needing:
        raise Refused(
            f"{', '.join(needing)} {'needs' if len(needing) == 1 else 'need'} {module_id}: remove {'it' if len(needing) == 1 else 'them'} first."
        )
    env, env_ending = site_text(site, settings.ENV)
    script, _ = site_text(site, settings.RAILWAY)
    entry = installed[module_id]
    recorded: dict[str, str] = entry["files"]
    edited = sorted(
        path
        for path, hashed in recorded.items()
        if (site / path).is_file() and digest(site / path) != hashed
    )
    going: list[Path] = []
    added: list[str] = []
    for folder in _module_folders(module_id):
        top = site / folder
        if not top.is_dir():
            continue
        for path in sorted(top.rglob("*")):
            if not path.is_file():
                continue
            going.append(path)
            inside = PurePosixPath(path.relative_to(top).as_posix())
            relative = f"{folder}/{inside}"
            if relative not in recorded and not layout.left_out(inside):
                added.append(relative)
    kept = [
        name
        for name in (each["name"] for each in site_manifest(site, module_id).get("env", []))
        if name in settings.listed(script)
    ]
    migrations = (site / "backend" / "migrations" / module_id).is_dir()
    gone = Removed(site, module_id, len(going), edited, added, migrations, kept, wrote=not dry_run)
    if dry_run:
        return gone
    journal = Journal()
    try:
        for path in going:
            journal.delete(path)
        for folder in _module_folders(module_id):
            top = site / folder
            if top.is_dir():
                shutil.rmtree(top)  # only folders are left: every file went above
        del installed[module_id]
        write_registries(journal, site, sorted(installed))
        journal.write(
            site / settings.ENV,
            registries.encoded(settings.env_without(env, module_id), env_ending),
        )
        _write_lock(journal, site, data, root)
    except BaseException:
        journal.undo()
        raise
    return gone


def setting_line(setting: dict[str, Any]) -> str:
    """One setting as `add` prints it: its name, whether it's required, what it is."""
    need = " (required)" if setting["required"] else ""
    return f"  {setting['name']}{need}: {' '.join(str(setting['description']).split())}"


def added_next(made: Sequence[Added]) -> list[str]:
    """Steps 6 and 7 of SPEC 12, for the site's own Python and Node to run."""
    return [
        steps.on_the_path(),
        *(steps.migrate(each.id) for each in made if each.migrations),
        steps.test_server(),
        steps.tests(),
        *steps.in_web("run typecheck", "test", "run build"),
    ]


def added_lines(made: Sequence[Added]) -> list[str]:
    """What `add` prints: steps 4, 6 and 7 of SPEC 12."""
    asked = made[-1]
    did = "Added" if asked.wrote else "Would add"
    found = [
        f"{did} {each.id} {each.version} first, which {asked.id} needs: {each.files} files."
        for each in made[:-1]
    ]
    found.append(
        f"{did} {asked.id} {asked.version} to {asked.site}: {asked.files} files, both "
        f"registries, {settings.ENV}, {settings.RAILWAY} and the lock."
    )
    needed = [setting for each in made for setting in each.settings]
    if needed:
        found += ["", "Its settings, to set in .env and in Railway's variables:"]
        found += [setting_line(each) for each in needed]
    if not asked.wrote:
        return [*found, "", "Nothing was written."]
    return [*found, "", "Next, in the site's folder:", *(f"  {each}" for each in added_next(made))]


def added_json(made: Sequence[Added]) -> dict[str, Any]:
    """The run for a program."""
    return {
        "site": str(made[-1].site),
        "id": made[-1].id,
        "wrote": made[-1].wrote,
        "added": [
            {
                "id": each.id,
                "version": each.version,
                "files": each.files,
                "settings": each.settings,
                "migrations": each.migrations,
            }
            for each in made
        ],
        "next": added_next(made),
    }


def removed_json(gone: Removed) -> dict[str, Any]:
    """The run for a program."""
    return {
        "site": str(gone.site),
        "id": gone.id,
        "wrote": gone.wrote,
        "files": gone.files,
        "edited": gone.edited,
        "added": gone.added,
        "keeps_migrations": gone.migrations,
        "keeps_settings": gone.railway,
    }


def removed_lines(gone: Removed) -> list[str]:
    """What `remove` prints: what went, and what stayed."""
    did, went = ("Removed", "gone") if gone.wrote else ("Would remove", "going")
    found = [
        f"{did} {gone.id} from {gone.site}: {gone.files} files, its registry entries and its lock entry."
    ]
    if gone.edited:
        found.append(f"  Edited here, and {went} with it: {', '.join(gone.edited)}")
    if gone.added:
        found.append(f"  Added here, and {went} with it: {', '.join(gone.added)}")
    found += ["Kept:", "  its tables, in the database"]
    if gone.migrations:
        found.append(
            f"  its migrations, in backend/migrations/{gone.id}/, so the database's version stays known"
        )
    found.append(f"  its settings, commented out in {settings.ENV}")
    if gone.railway:
        found.append(
            f"  its settings in {settings.RAILWAY} as preserve(), so an apply keeps what was "
            "typed into Railway: delete those lines to have the next apply remove them"
        )
    return found if gone.wrote else [*found, "", "Nothing was written."]
