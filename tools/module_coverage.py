"""Each module's line coverage against SPEC.md section 16's floor.

    python -m pytest --cov --cov-report=json        # writes coverage.json
    python -m tools.module_coverage coverage.json   # exit 1 when a module is under it
    python -m tools.module_coverage coverage.json blog payments   # those modules only

CI's `--cov-fail-under=85` holds everything measured, together, to 85 %. SPEC
16 asks it of each module ("85% line coverage of the module as the default
floor"), so a well-tested kernel mustn't carry a module under it: each built
module's backend (`modules/<id>/backend/`; scaffolds, tests and migrations
left out) is summed from the report and held to the floor. A built module with
a backend and nothing of it measured fails too, so a coverage setting that
stops measuring modules can't pass by finding none.

Exits 0 when every module is at the floor or over it, 1 when one isn't, and 2
when the report can't be read or a module named isn't built.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

#: SPEC.md section 16: the default floor of a module's line coverage, in percent.
FLOOR = 85.0


@dataclass(frozen=True)
class Measured:
    module: str
    statements: int
    covered: int

    @property
    def percent(self) -> float:
        return 100.0 * self.covered / self.statements if self.statements else 100.0


def _module_of(path: str) -> str | None:
    """The module whose backend holds `path`, or None for any other file. A
    relative path (coverage's, for the files under the run's folder) starts
    with `modules/`; an absolute one may hold the checkout anywhere."""
    path = path.replace("\\", "/")
    parts = path.split("/")
    absolute = path.startswith("/") or path[1:2] == ":"
    for at in range(len(parts) - 2) if absolute else range(min(1, len(parts) - 2)):
        if parts[at] == "modules" and parts[at + 2] == "backend":
            name = parts[at + 1]
            return None if name.startswith(("_", ".")) else name
    return None


def measure(report: dict[str, Any]) -> dict[str, Measured]:
    """Each module's statements and the lines run, summed over its backend's files."""
    sums: dict[str, tuple[int, int]] = {}
    for path, entry in report["files"].items():
        module = _module_of(path)
        if module is None:
            continue
        summary = entry["summary"]
        statements, covered = sums.get(module, (0, 0))
        sums[module] = (
            statements + summary["num_statements"],
            covered + summary["covered_lines"],
        )
    return {
        module: Measured(module, statements, covered)
        for module, (statements, covered) in sorted(sums.items())
    }


def built(root: Path = ROOT) -> list[str]:
    """Every built module with Python in its backend, in id order."""
    modules = root / "modules"
    if not modules.is_dir():
        return []
    return sorted(
        folder.name
        for folder in modules.iterdir()
        if folder.is_dir()
        and not folder.name.startswith(("_", "."))
        and (folder / "module.json").is_file()
        and any((folder / "backend").rglob("*.py"))
    )


def problems(
    report: dict[str, Any], root: Path = ROOT, floor: float = FLOOR, only: list[str] | None = None
) -> tuple[list[Measured], list[str]]:
    """The modules measured, and a line for each one under `floor` or not measured.
    `only` checks those modules alone; one that isn't built is a ValueError."""
    modules = built(root)
    for name in only or []:
        if name not in modules:
            raise ValueError(f"{name!r} isn't a built module with a backend")
    wanted = only or modules
    found = {name: each for name, each in measure(report).items() if name in wanted}
    lines = [f"{name}: nothing of its backend was measured" for name in wanted if name not in found]
    lines += [
        f"{each.module}: {each.percent:.2f} % of its lines, under the floor of {floor:g} %"
        for each in found.values()
        if each.percent < floor
    ]
    return list(found.values()), lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else Path("coverage.json")
    try:
        report = json.loads(path.read_text("utf-8"))
        report["files"].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"{path}: can't be read as coverage's JSON report ({error!r})")
        return 2
    try:
        measured, lines = problems(report, ROOT, only=args[1:] or None)
    except ValueError as error:
        print(error)
        return 2
    for each in measured:
        print(f"{each.module}: {each.covered} of {each.statements} lines, {each.percent:.2f} %")
    for line in lines:
        print(line)
    print("FAILED" if lines else f"every module at {FLOOR:g} % of its lines or more: ok")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
