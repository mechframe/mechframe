"""Whether each change that could touch a site's look, settings or money says so
in `updates.json` (`dev plans/contracts/site-updates.md`, part 2; SPEC.md section 13;
decision 0130).

    python -m tools.updates --since origin/main   # exit 1 and a line per change with no entry

A site that updates by itself holds what touches any of those for its owner, so a
change nobody spoke for would go live unseen. Against the commit named, an entry is
needed for:

- a stylesheet a site gets: the kernel's, the template's, or one of a module's;
- a theme's `tokens.css`, for the sites with that theme;
- a new setting in the template's `.env.example`;
- anything a site gets of a module that takes money: `payments`, and each that
  requires it.

An entry whose `touches` is empty is an answer too: the change was looked at and a
site's owner wouldn't see it. A module's entry names the version that brings it, so
that version is new in the same change. Nothing is asked for a module or a theme the
commit doesn't have yet, since no site has it.

What it can't see, whoever writes the change still says: a look that changes in a
component's code alone, a new default, a new price rule.

It needs Git and Python alone, so CI runs it before anything is installed.
`problems` is the part that needs no commit, which `tools.validate_schemas` runs.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))

from mechframe import gitref, layout, updates, versions  # noqa: E402 (the CLI's own reading)

#: The module that takes money; each that requires it does too.
MONEY = "payments"
TEMPLATE = "templates/site/"
TEMPLATE_ENV = f"{TEMPLATE}.env.example"
_SETTING = re.compile(r"^([A-Z][A-Z0-9_]*)=", re.MULTILINE)
#: What a site gets of a module that says nothing a visitor or an owner would see.
_WORDS = ("MODULE.md", "CHANGELOG.md")


class _Commit:
    """One commit's files, by path."""

    def __init__(self, root: Path, commit: str) -> None:
        self.root, self.commit = root, commit
        self._modules: dict[str, dict[str, Any]] | None = None

    def text(self, path: str) -> str | None:
        blob = gitref.objects(self.root, [f"{self.commit}:{path}"])[0]
        if blob is None:
            return None
        return gitref.blobs(self.root, [blob])[blob].decode("utf-8")

    def updates(self) -> list[updates.Update]:
        text = self.text(updates.NAME)
        return [] if text is None else updates.read(json.loads(text))

    @property
    def modules(self) -> dict[str, dict[str, Any]]:
        """Each built module's manifest, by its id."""
        if self._modules is None:
            found = {
                path: blob
                for path, blob in gitref.files(self.root, self.commit, ["modules"]).items()
                if re.fullmatch(r"modules/[^_/][^/]*/module\.json", path)
            }
            data = gitref.blobs(self.root, found.values())
            manifests = {path.split("/")[1]: json.loads(data[blob]) for path, blob in found.items()}
            self._modules = {
                module_id: manifest
                for module_id, manifest in manifests.items()
                if manifest.get("status") != "planned"
            }
        return self._modules

    def takes_money(self, module_id: str) -> bool:
        needs = self.modules.get(module_id, {}).get("requires", {}).get("modules", {})
        return module_id == MONEY or MONEY in needs

    def settings(self) -> set[str]:
        return set(_SETTING.findall(self.text(TEMPLATE_ENV) or ""))


def _copied(path: str, copies: list[layout.Copy]) -> bool:
    """Whether a site gets the checkout's file at `path`."""
    for each in copies:
        if not each.folder and path == each.source:
            return True
        if each.folder and path.startswith(each.source + "/"):
            return not layout.left_out(PurePosixPath(path[len(each.source) + 1 :]))
    return False


def asks(before: _Commit, after: _Commit, changed: list[str]) -> dict[tuple[str, str | None], str]:
    """What the change must speak for, and why: a module's id or `kernel`, with a theme's
    name where only its sites are touched."""
    found: dict[tuple[str, str | None], str] = {}
    for path in changed:
        parts = path.split("/")
        style = path.endswith(".css")
        if path.startswith("themes/") and parts[-1] == "tokens.css" and len(parts) == 3:
            if before.text(path) is not None:
                found.setdefault((updates.KERNEL, parts[1]), f"{path} changed")
        elif style and (path.startswith(TEMPLATE) or _copied(path, layout.kernel_copies())):
            found.setdefault((updates.KERNEL, None), f"{path} changed")
        elif parts[0] == "modules" and len(parts) > 2 and parts[1] in before.modules:
            if parts[-1] in _WORDS or not _copied(path, layout.module_copies(parts[1])):
                continue
            if style:
                found.setdefault((parts[1], None), f"{path} changed")
            elif before.takes_money(parts[1]) or after.takes_money(parts[1]):
                found.setdefault((parts[1], None), f"{path} changed, and {parts[1]} takes money")
    fresh = sorted(after.settings() - before.settings())
    if fresh:
        found.setdefault((updates.KERNEL, None), f"{TEMPLATE_ENV} has a new setting, {fresh[0]}")
    return found


def compare(root: Path, since: str) -> list[str]:
    """What's wrong with the change from `since` to HEAD, a line for each."""
    start, tip = gitref.commit_of(root, since), gitref.commit_of(root, "HEAD")
    if start is None or tip is None:
        raise gitref.GitError(f"There's no commit {since if start is None else 'HEAD'} here.")
    start = gitref.meeting(root, start, tip)
    before, after = _Commit(root, start), _Commit(root, tip)
    had = {each.id for each in before.updates()}
    now = after.updates()
    fresh = [each for each in now if each.id not in had]
    found = [
        f"{updates.NAME}: {gone} is gone. A site that's behind still reads it: put it back."
        for gone in sorted(had - {each.id for each in now})
    ]
    for each in fresh:
        manifest = after.modules.get(each.module)
        if manifest is None or each.version is None:
            continue  # the kernel's; a module that isn't there is `problems`' to say
        was = before.modules.get(each.module, {}).get("version")
        if each.version != manifest["version"]:
            found.append(
                f"{updates.NAME}: {each.id} names {each.module} {each.version}, and this change "
                f"makes it {manifest['version']}: name that."
            )
        elif was is not None and versions.parse(each.version) <= versions.parse(was):
            found.append(
                f"{updates.NAME}: {each.id} names {each.module} {each.version}, which is out "
                "already, so a site that has it would never hear: give the module a new version."
            )
    spoken = {(each.module, each.theme) for each in fresh}
    for (module_id, theme), why in asks(before, after, gitref.changed(root, start, tip)).items():
        if {(module_id, theme), (module_id, None)} & spoken:
            continue
        only = f', "theme": "{theme}"' if theme else ""
        found.append(
            f"{why}, and no new entry in {updates.NAME} says what it touches. Add one with "
            f'"module": "{module_id}"{only}: `touches` is any of {updates.listed(updates.TOUCHES)}, '
            "or empty when a site's owner wouldn't see it."
        )
    return found


def problems(root: Path, data: Mapping[str, Any]) -> list[str]:
    """What's wrong with an `updates.json` that meets its schema, whatever changed."""
    found: list[str] = []
    seen: set[str] = set()
    for each in updates.read(data):
        if each.id in seen:
            found.append(f"{each.id} is there twice")
        seen.add(each.id)
        if each.theme is not None and not (root / "themes" / each.theme).is_dir():
            found.append(f"{each.id}: there's no theme {each.theme}")
        if each.module == updates.KERNEL or each.version is None:
            continue
        path = root / "modules" / each.module / "module.json"
        if not path.is_file():
            found.append(f"{each.id}: there's no module {each.module}")
            continue
        current = json.loads(path.read_text("utf-8"))["version"]
        if versions.parse(each.version) > versions.parse(current):
            found.append(f"{each.id}: {each.module} is at {current}, not {each.version} yet")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.updates", description=__doc__)
    parser.add_argument("--since", required=True, help="the commit to compare HEAD with")
    args = parser.parse_args(argv)
    try:
        found = compare(ROOT, args.since)
    except gitref.GitError as error:
        print(error, file=sys.stderr)
        return 2
    for line in found:
        print(line)
    if not found:
        print(f"{updates.NAME} speaks for everything this change could touch.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
