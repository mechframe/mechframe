"""CI runs the Python tests as two jobs side by side, and neither half may drop anything.

One job took 39 to 44 minutes by 2026-12-30, and its limit of 45 cut two green runs off. A folder
named in neither half would never be tested again, and CI would stay green, so the halves are held
here to pyproject.toml's own lists: every test folder and every measured folder, each in one half.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tomllib

import pytest
import yaml

from tools.module_coverage import ROOT

PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["tool"]
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
PYTHON_JOB = WORKFLOW.split("\n  python:\n", 1)[1].split("\n  web:\n", 1)[0]


def _halves(key: str) -> dict[str, list[str]]:
    """Each half's `key`, word by word, from the job's `include` list."""
    found = re.findall(r"^ {10}- part: (\w+)\n((?: {12}\S.*\n)+)", PYTHON_JOB, re.MULTILINE)
    lines = {part: re.search(rf"^ {{12}}{key}: (.+)$", rest, re.MULTILINE) for part, rest in found}
    return {part: line[1].split() if line else [] for part, line in lines.items()}


def _step(name: str) -> str:
    """One step of the job, by the start of its name."""
    (step,) = [
        each
        for each in re.split(r"^ {6}- ", PYTHON_JOB, flags=re.MULTILINE)
        if each.startswith(f"name: {name}")
    ]
    return step


def test_each_half_is_run_and_each_is_described() -> None:
    parts = re.search(r"^ {8}part: \[(.+)\]$", PYTHON_JOB, re.MULTILINE)
    assert parts
    assert parts[1].split(", ") == list(_halves("tests")) == ["kernel", "modules"]


def test_every_test_folder_is_in_one_half() -> None:
    halves = _halves("tests")
    assert all(halves.values())
    folders = [folder for half in halves.values() for folder in half]
    assert sorted(folders) == sorted(PYPROJECT["pytest"]["ini_options"]["testpaths"])


def test_every_measured_folder_is_held_to_the_floor_in_one_half() -> None:
    """Both halves at 85 % means the whole is too: the floor is no lower than it was."""
    measured = [
        folder.removeprefix("--cov=") for half in _halves("measures").values() for folder in half
    ]
    assert sorted(measured) == sorted(PYPROJECT["coverage"]["run"]["source"])


def test_the_tests_step_runs_its_half_and_measures_it() -> None:
    step = _step("Tests, with Postgres")
    assert "--cov-fail-under=85" in step
    assert "${{ matrix.measures }} ${{ matrix.tests }}" in step
    # A bare `--cov` measures everything in both halves, whatever else is named.
    assert not re.search(r"--cov(?![-=])", step)
    assert " if:" not in step


def test_what_runs_once_runs_in_the_half_that_can_answer_it() -> None:
    """Each module's floor is read from the modules' half; the checks that read files need
    only one half, and the gate can't go green without it (`CI result` needs both)."""
    for name in ("Lint", "Format", "Types", "Manifests", "Each module's coverage"):
        assert "\n        if: matrix.part == 'modules'\n" in _step(name), name
    assert "--cov=modules" in _halves("measures")["modules"]


def test_the_required_check_waits_for_both_halves() -> None:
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
        ("success", "cancelled", True),
        ("success", "abandoned", True),
        ("success", "failure", False),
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


def test_the_mac_runs_what_windows_does_and_a_slow_step_there_fails() -> None:
    """Only a job GitHub gave up on may pass, so a step that hangs has to fail before the job's own
    limit, which GitHub calls `cancelled` too."""
    jobs = yaml.safe_load(WORKFLOW)["jobs"]
    mac, windows = jobs["mac"], jobs["mcp"]
    assert mac["runs-on"].startswith("macos")
    assert mac["steps"] == windows["steps"]
    limits = [step["timeout-minutes"] for step in mac["steps"] if "run" in step]
    assert sum(limits) < mac["timeout-minutes"]
