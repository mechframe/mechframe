"""CI runs the Python tests as jobs side by side, and none of them may drop anything.

One job took 39 to 44 minutes by 2026-12-30, and its limit of 45 cut two green runs off; a day later
the modules' half took 44 by itself. A test that no part runs would never run again, and CI would
stay green, so what `tools.ci_parts` gives each part is held here to pyproject.toml's own lists and
to every test file there is, the ones of a module not made yet among them.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

from tools import ci_parts
from tools.module_coverage import ROOT, built

PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["tool"]
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
PYTHON_JOB = yaml.safe_load(WORKFLOW)["jobs"]["python"]


def _step(name: str) -> dict[str, str]:
    """One step of the job, by the start of its name."""
    (step,) = [each for each in PYTHON_JOB["steps"] if each["name"].startswith(name)]
    return step


def _runs(part: str, file: str, root: Path = ROOT) -> bool:
    """Whether `part` runs the tests in `file`, as pytest reads its arguments."""
    arguments = ci_parts.arguments(part, root)
    without = [each.removeprefix("--ignore=") for each in arguments if each.startswith("--ignore=")]
    paths = [each for each in arguments if not each.startswith("--")]
    return any(file.startswith(f"{each}/") for each in paths) and not any(
        file.startswith(f"{each}/") for each in without
    )


def _measured(part: str, root: Path = ROOT) -> list[str]:
    arguments = ci_parts.arguments(part, root)
    return [each.removeprefix("--cov=") for each in arguments if each.startswith("--cov=")]


def _parts_of(file: str, root: Path = ROOT) -> list[str]:
    return [part for part in ci_parts.PARTS if _runs(part, file, root)]


def test_ci_runs_every_part_and_asks_the_tool_what_is_in_it() -> None:
    assert PYTHON_JOB["strategy"]["matrix"]["part"] == list(ci_parts.PARTS)
    assert "include" not in PYTHON_JOB["strategy"]["matrix"]
    assert "exclude" not in PYTHON_JOB["strategy"]["matrix"]
    tests = _step("Tests, with Postgres")
    # Said on a line of its own: a tool that failed inside pytest's line would go unnoticed.
    first, second = tests["run"].strip().split("\n")
    assert first == "part=$(python -m tools.ci_parts ${{ matrix.part }})"
    assert second.startswith("python -m pytest ")
    assert second.endswith(" $part")
    assert "--cov-fail-under=85" in second
    # A bare `--cov` measures everything in every part, whatever else is named.
    assert not re.search(r"--cov(?![-=])", second)
    assert "if" not in tests


def test_every_test_file_is_run_by_one_part() -> None:
    files = [
        file.relative_to(ROOT).as_posix()
        for folder in PYPROJECT["pytest"]["ini_options"]["testpaths"]
        for file in (ROOT / folder).rglob("test_*.py")
    ]
    assert len(files) > 100
    assert {file: _parts_of(file) for file in files if len(_parts_of(file)) != 1} == {}


def test_every_measured_folder_is_held_to_the_floor_in_one_part() -> None:
    """Every part at 85 % means the whole is too: the floor is no lower than it was."""
    measured = [folder for part in ci_parts.PARTS for folder in _measured(part)]
    source = [folder for folder in PYPROJECT["coverage"]["run"]["source"] if folder != "modules"]
    assert sorted(measured) == sorted([*source, *(f"modules/{name}" for name in built())])


def test_each_module_is_measured_where_its_tests_run() -> None:
    named = [name for part in ci_parts.PARTS for name in ci_parts.modules(part)]
    assert sorted(named) == built()
    for part in ci_parts.PARTS:
        names = ci_parts.modules(part)
        assert [folder for folder in _measured(part) if folder.startswith("modules/")] == [
            f"modules/{name}" for name in names
        ]
        assert all(_runs(part, f"modules/{name}/tests/backend/test_it.py") for name in names)


def test_a_module_that_sells_is_one_that_is_there() -> None:
    """One renamed would leave its old name here, and its tests with the rest."""
    assert set(ci_parts.SELLING) <= set(built())


def test_a_new_module_needs_nothing_added(tmp_path: Path) -> None:
    backend = tmp_path / "modules" / "brand-new" / "backend" / "brand_new"
    backend.mkdir(parents=True)
    (backend / "service.py").write_text("")
    (tmp_path / "modules" / "brand-new" / "module.json").write_text("{}")
    assert ci_parts.modules("modules", tmp_path) == ["brand-new"]
    assert _measured("modules", tmp_path) == ["modules/brand-new"]
    for file in (
        "modules/brand-new/tests/contract/test_it.py",
        "modules/_template/tests/test_a.py",
    ):
        assert _parts_of(file, tmp_path) == ["modules"]


def test_the_tool_prints_a_part_and_refuses_what_is_not_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for part in ci_parts.PARTS:
        assert ci_parts.main([part]) == 0
        assert capsys.readouterr().out == " ".join(ci_parts.arguments(part)) + "\n"
    assert ci_parts.main(["selling", "--modules"]) == 0
    assert capsys.readouterr().out == " ".join(ci_parts.SELLING) + "\n"
    for wrong in ([], ["money"], ["selling", "--all"], ["--modules"]):
        assert ci_parts.main(wrong) == 2
        assert capsys.readouterr().out == ""


def test_what_runs_once_runs_in_one_part_and_each_module_in_its_own() -> None:
    """The checks that read files need only one part, and the gate can't go green without it
    (`CI result` needs them all)."""
    for name in ("Lint", "Format", "Types", "Manifests"):
        assert _step(name)["if"] == "matrix.part == 'modules'", name
    floor = _step("Each module's coverage")
    assert floor["if"] == "matrix.part != 'kernel'"
    assert floor["run"].strip().split("\n") == [
        "modules=$(python -m tools.ci_parts ${{ matrix.part }} --modules)",
        "python -m tools.module_coverage coverage.json $modules",
    ]


def test_the_required_check_waits_for_every_part() -> None:
    result = WORKFLOW.split("\n  result:\n", 1)[1]
    assert "\n    name: CI result\n" in result
    assert "needs: [changes, touches, python, web, mcp, mac, secrets]" in result


@pytest.mark.skipif(shutil.which("bash") is None, reason="no bash here")
@pytest.mark.parametrize(
    ("result", "mac", "passes"),
    [
        ("success", "success", True),
        ("skipped", "skipped", True),
        ("failure", "success", False),
        ("cancelled", "success", False),
        ("abandoned", "success", False),
        # GitHub had no Mac free, which the owner lets pass, and nothing else with it.
        ("success", "abandoned", True),
        ("success", "failure", False),
        # A Mac that started and ran out of time.
        ("success", "cancelled", False),
        ("failure", "abandoned", False),
        ("cancelled", "cancelled", False),
        ("abandoned", "abandoned", False),
    ],
)
def test_only_a_check_that_passed_or_had_nothing_to_do_counts(
    result: str, mac: str, passes: bool
) -> None:
    """GitHub had no Mac free for #351 and called the job `abandoned`: `CI result`, which looked for
    `failure` and `cancelled`, was green with the Mac's tests never run, and said nothing of it."""
    (step,) = yaml.safe_load(WORKFLOW)["jobs"]["result"]["steps"]
    env = {**os.environ, "RESULTS": f"success {result} {mac} success", "MAC": mac}
    bash = shutil.which("bash") or "bash"
    done = subprocess.run([bash, "-e", "-c", step["run"]], env=env, check=False)  # noqa: S603
    assert (done.returncode == 0) is passes


def test_the_mac_runs_what_windows_does() -> None:
    jobs = yaml.safe_load(WORKFLOW)["jobs"]
    mac, windows = jobs["mac"], jobs["mcp"]
    assert mac["runs-on"].startswith("macos")
    assert mac["steps"] == windows["steps"]
