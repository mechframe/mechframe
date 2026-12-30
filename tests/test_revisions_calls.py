"""A module that keeps versions says so, and one that says so keeps them
(SPEC.md sections 7 and 10, decision 0134).

The start holds a manifest's `"revisions": true` to its module's `REVISIONS`,
but it can't see a service: one that called `revisions.keep` for a type nobody
registered would fail at someone's first save, and one that never called
`revisions.trash` would delete for good what its dialog says waits 30 days.
"""

from __future__ import annotations

import ast
import json
import runpy
import textwrap
from pathlib import Path

import pytest

from kernel import revisions
from kernel.modules import InstalledModule, Manifest

ROOT = Path(__file__).resolve().parent.parent
#: What a service says of a thing: all three, or the hook does half its work.
SAID = frozenset({"before", "keep", "trash"})


def _modules() -> list[Path]:
    return sorted(
        found.parent
        for found in (ROOT / "modules").glob("*/module.json")
        if not found.parent.name.startswith("_") or found.parent.name == "_template"
    )


def calls_in(code: str) -> set[str]:
    """Which of the three `code` calls on `kernel.revisions`, by whatever name it has there."""
    tree = ast.parse(code)
    names = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "kernel"
        for alias in node.names
        if alias.name == "revisions"
    }
    return {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in names
    } & SAID


def _calls(module: Path) -> set[str]:
    return {
        name
        for path in (module / "backend").rglob("*.py")
        for name in calls_in(path.read_text(encoding="utf-8"))
    }


def _keeps(module: Path) -> bool:
    manifest = json.loads((module / "module.json").read_text(encoding="utf-8"))
    return any(each.get("revisions") is True for each in manifest.get("content_types") or [])


def test_the_guard_sees_a_call_by_any_name_and_not_another_modules() -> None:
    assert calls_in("from kernel import revisions\nrevisions.keep(db, 'a.b', id, by=by)") == {
        "keep"
    }
    assert calls_in("from kernel import revisions as kept\nkept.trash(db, 'a.b', id)") == {"trash"}
    assert calls_in("from kernel import revisions\nrevisions.trashed(db, 'a.b', ids)") == set()
    assert calls_in("from kernel import audit\nrevisions = []\nrevisions.keep()") == set()


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_a_modules_service_and_its_manifest_agree(module: Path) -> None:
    called = _calls(module)
    if not _keeps(module):
        assert not called, (
            f"{module.name} calls revisions.{', '.join(sorted(called))}, but its module.json's "
            "content_types lists nothing with revisions: true."
        )
        return
    missing = SAID - called
    assert not missing, (
        f"{module.name}'s module.json says it keeps versions, but its code never calls "
        f"revisions.{', '.join(sorted(missing))}."
    )


def test_the_templates_example_is_a_whole_source(tmp_path: Path) -> None:
    """A new module is written from it: what a source must give, and what the start checks of
    one, stay in the example as the hook changes."""
    template = ROOT / "modules" / "_template"
    code = (template / "backend" / "my_module" / "revisions.py").read_text(encoding="utf-8")
    lines = (ast.get_docstring(ast.parse(code)) or "").splitlines()
    first = lines.index("    class Items(revisions.Source):")
    last = lines.index("    REVISIONS = (Items(),)")
    example = tmp_path / "example.py"
    example.write_text(textwrap.dedent("\n".join(lines[first : last + 1])), encoding="utf-8")
    given = runpy.run_path(str(example), init_globals={"revisions": revisions})
    manifest = json.loads((template / "module.json").read_text(encoding="utf-8"))
    manifest["content_types"] = [{"key": "my-module.item", "label": "Item", "revisions": True}]
    module = InstalledModule(Manifest.from_dict(manifest), revisable=given["REVISIONS"])
    assert set(revisions.build([module])) == {"my-module.item"}
    [source] = given["REVISIONS"]
    written = {
        name
        for name, each in vars(revisions.Source).items()
        if getattr(each, "__isabstractmethod__", False)
    }
    assert written <= set(vars(type(source)))
    said = calls_in("from kernel import revisions\n" + "\n".join(_calls_shown(lines[last:])))
    assert said == SAID


def _calls_shown(lines: list[str]) -> list[str]:
    """The example's own lines that call the hook, as code."""
    return [
        line.strip().removeprefix("await ")
        for line in lines
        if line.strip().startswith("await revisions.")
    ]
