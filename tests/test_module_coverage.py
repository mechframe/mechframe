"""Each module's line coverage is held to SPEC.md section 16's floor in CI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tools.module_coverage import FLOOR, ROOT, main, measure, problems


def _module(root: Path, name: str, *, backend: bool = True) -> None:
    folder = root / "modules" / name
    folder.mkdir(parents=True)
    (folder / "module.json").write_text("{}", "utf-8")
    if backend:
        package = folder / "backend" / name.replace("-", "_")
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("", "utf-8")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    _module(tmp_path, "blog")
    _module(tmp_path, "print-on-demand")
    _module(tmp_path, "_template")  # the template and scaffolds aren't modules
    _module(tmp_path, "notes", backend=False)  # a module with no Python has nothing to measure
    return tmp_path


def _of(files: dict[str, tuple[int, int]]) -> dict[str, Any]:
    """Coverage's JSON report: each path's statements and the lines run."""
    return {
        "files": {
            path: {"summary": {"num_statements": statements, "covered_lines": covered}}
            for path, (statements, covered) in files.items()
        }
    }


GOOD = {
    "modules/blog/backend/blog/service.py": (100, 90),
    "modules/blog/backend/blog/router.py": (100, 100),
    "modules/print-on-demand/backend/print_on_demand/service.py": (20, 17),
}


def test_every_module_at_or_over_the_floor_passes(root: Path) -> None:
    measured, found = problems(_of(GOOD), root)
    assert found == []
    assert [(each.module, each.covered, each.statements) for each in measured] == [
        ("blog", 190, 200),
        ("print-on-demand", 17, 20),  # 85 % exactly: the floor itself passes
    ]


def test_a_module_under_the_floor_is_named_though_the_whole_passes(root: Path) -> None:
    files = {
        **GOOD,
        "kernel/backend/kernel/auth.py": (10_000, 10_000),  # a well-tested kernel carries no module
        "modules/print-on-demand/backend/print_on_demand/service.py": (20, 16),
    }
    _, found = problems(_of(files), root)
    assert found == ["print-on-demand: 80.00 % of its lines, under the floor of 85 %"]


def test_a_built_module_with_nothing_measured_fails(root: Path) -> None:
    """The positive control: a setting that stops measuring modules can't pass by finding none."""
    _, found = problems(_of({"kernel/backend/kernel/auth.py": (10, 10)}), root)
    assert found == [
        "blog: nothing of its backend was measured",
        "print-on-demand: nothing of its backend was measured",
    ]


def test_tests_migrations_scaffolds_and_other_folders_are_left_out(root: Path) -> None:
    files = {
        **GOOD,
        "modules/blog/tests/backend/test_service.py": (50, 0),
        "modules/blog/migrations/blog_0001_posts.py": (50, 0),
        "modules/_template/backend/_template/router.py": (50, 0),
        "harness/modules/blog/backend/fake.py": (50, 0),
    }
    measured, found = problems(_of(files), root)
    assert found == []
    assert [each.module for each in measured] == ["blog", "print-on-demand"]


def test_windows_and_absolute_paths_are_read(root: Path) -> None:
    files = {
        "modules\\blog\\backend\\blog\\service.py": (10, 5),
        "/home/runner/work/mechframe/mechframe/modules/blog/backend/blog/router.py": (10, 5),
        "C:\\DEV\\x\\modules\\print-on-demand\\backend\\print_on_demand\\a.py": (1, 1),
    }
    assert {each.module: each.covered for each in measure(_of(files)).values()} == {
        "blog": 10,
        "print-on-demand": 1,
    }


def test_only_the_modules_named_are_checked(root: Path) -> None:
    """For a run of some modules' tests, as before a push."""
    files = {"modules/blog/backend/blog/service.py": (10, 9)}
    measured, found = problems(_of(files), root, only=["blog"])
    assert found == []
    assert [each.module for each in measured] == ["blog"]
    _, found = problems(_of(files), root, only=["print-on-demand"])
    assert found == ["print-on-demand: nothing of its backend was measured"]


def test_naming_a_module_that_isnt_built_is_refused(root: Path) -> None:
    with pytest.raises(ValueError, match="'shop' isn't a built module with a backend"):
        problems(_of(GOOD), root, only=["shop"])


def test_main_prints_each_module_and_exits_on_the_verdict(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tools.module_coverage.ROOT", root)
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(_of(GOOD)), "utf-8")
    assert main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "blog: 190 of 200 lines, 95.00 %" in out
    assert out.rstrip().endswith(f"every module at {FLOOR:g} % of its lines or more: ok")

    path.write_text(json.dumps(_of({**GOOD, "modules/blog/backend/blog/x.py": (100, 0)})), "utf-8")
    assert main([str(path)]) == 1
    out = capsys.readouterr().out
    assert "blog: 63.33 % of its lines, under the floor of 85 %" in out
    assert out.rstrip().endswith("FAILED")


@pytest.mark.parametrize("text", [None, "{not json", '{"no": "files"}'])
def test_main_refuses_a_report_it_cant_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str | None
) -> None:
    path = tmp_path / "coverage.json"
    if text is not None:
        path.write_text(text, "utf-8")
    assert main([str(path)]) == 2
    assert "can't be read" in capsys.readouterr().out


def test_main_refuses_a_module_that_isnt_built(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tools.module_coverage.ROOT", root)
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(_of(GOOD)), "utf-8")
    assert main([str(path), "shop"]) == 2
    assert "'shop' isn't a built module" in capsys.readouterr().out


def test_the_repo_measures_its_modules_and_ci_holds_each_to_the_floor() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["tool"]["coverage"]["run"]
    assert "modules" in config["source"]
    assert {"modules/*/tests/*", "modules/*/migrations/*", "modules/_*/*"} <= set(config["omit"])
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    assert "--cov-report=json" in ci
    assert "python -m tools.module_coverage coverage.json" in ci


def test_a_backend_file_nothing_imports_counts_against_its_module(tmp_path: Path) -> None:
    """Under the repo's own coverage settings, a module's backend file that no test imports
    is measured at none of its lines, not left out: a module's folder and its `backend`
    aren't packages, so coverage looks there only with `include_namespace_packages`
    (CodeRabbit on #227)."""
    package = tmp_path / "modules" / "demo" / "backend" / "demo"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", "utf-8")
    (package / "used.py").write_text("def used():\n    return 1\n", "utf-8")
    (package / "never.py").write_text(
        "def a():\n    return 2\n\n\ndef b():\n    return 3\n", "utf-8"
    )
    (tmp_path / "run.py").write_text(
        "import sys\nsys.path.insert(0, 'modules/demo/backend')\nimport demo.used\ndemo.used.used()\n",
        "utf-8",
    )
    # A clean run of its own: none of pytest-cov's settings reach it.
    env = {key: value for key, value in os.environ.items() if not key.startswith("COV_CORE")}
    settings = f"--rcfile={ROOT / 'pyproject.toml'}"
    for command in (
        ["run", settings, "--source=modules", "run.py"],
        ["json", settings, "-o", "coverage.json"],
    ):
        subprocess.run(  # noqa: S603 (this repo's own Python and coverage, on files it just wrote)
            [sys.executable, "-m", "coverage", *command], cwd=tmp_path, env=env, check=True
        )
    report = json.loads((tmp_path / "coverage.json").read_text("utf-8"))
    assert any(name.replace("\\", "/").endswith("demo/never.py") for name in report["files"])
    assert measure(report)["demo"].percent < FLOOR
