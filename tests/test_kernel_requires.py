"""A module that calls what the kernel added at a dev build requires that
build (decision 0102): until 1.0.0 the kernel is `0.1.0-dev.N`, N stepped at
each kernel contract change, so `mechframe add` and `mechframe check` refuse
the module on an older kernel rather than let it fail without a word."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from mechframe.ranges import satisfies

ROOT = Path(__file__).resolve().parent.parent
KERNEL = json.loads((ROOT / "kernel" / "kernel.json").read_text(encoding="utf-8"))["version"]

#: What each dev build added that a module may call, found by a pattern in its code.
ADDED: dict[str, dict[str, str]] = {
    "0.1.0-dev.1": {
        "decision 0092, refs pins": r"\b(pin|deleting)=True\b",
        "decision 0097, an admin page any of several permissions open": r"\banyOf\b",
        "decision 0100, jobs.oldest": r"\bjobs\.oldest\(",
        "decision 0101, kernel.session_live": r"\bsession_live\b",
    },
    "0.1.0-dev.2": {
        "decision 0105, kernel.people": (
            r"\bkernel_people\b"
            r"|\bpeople\.(accounts|at_address|by_ids|can|holders|holding|roles|Person)\b"
        ),
        "decision 0105, uploads.key_of": r"\buploads\.key_of\(",
    },
    "0.1.0-dev.3": {
        "decision 0099, the kit's Table that stacks on a phone": r"(?m)^\s+stacks(?:=\{.*\})?$|\sstacks(?:=\{\w+\})?\s*/?>",
    },
}
#: The build before each, which the module's range must refuse.
BEFORE = {
    "0.1.0-dev.1": "0.1.0-dev.0",
    "0.1.0-dev.2": "0.1.0-dev.1",
    "0.1.0-dev.3": "0.1.0-dev.2",
}


def _modules() -> list[Path]:
    return sorted(
        found.parent
        for found in (ROOT / "modules").glob("*/module.json")
        if not found.parent.name.startswith("_") or found.parent.name == "_template"
    )


def _code(module: Path) -> str:
    """The module's own backend and web code, its tests left out."""
    files = [*(module / "backend").rglob("*.py"), *(module / "web").rglob("*.ts*")]
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in files
        if "tests" not in path.relative_to(module).parts
        and not path.name.endswith(".test.tsx")
        and not path.name.endswith(".test.ts")
        and path.name != "schema.ts"
    )


def _requires(module: Path) -> str:
    manifest = json.loads((module / "module.json").read_text(encoding="utf-8"))
    return str(manifest["requires"]["kernel"])


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_every_module_takes_this_kernel(module: Path) -> None:
    assert satisfies(KERNEL, _requires(module)), f"{module.name} refuses the kernel {KERNEL}"


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_a_module_that_calls_a_dev_build_s_addition_requires_that_build(module: Path) -> None:
    code, written = _code(module), _requires(module)
    for build, added in ADDED.items():
        uses = [what for what, pattern in added.items() if re.search(pattern, code)]
        if uses:
            assert not satisfies(BEFORE[build], written), (
                f"{module.name} calls {', '.join(uses)}, added at the kernel {build}, "
                f"but its requires.kernel {written!r} takes {BEFORE[build]}"
            )


def test_the_newest_build_named_is_this_kernel_or_older() -> None:
    assert all(satisfies(KERNEL, f">={build}") for build in ADDED)
