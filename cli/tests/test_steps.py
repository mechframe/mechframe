"""The commands the CLI prints, in this computer's own words (decision 0145): they were
PowerShell's alone, whatever they were printed on."""

from __future__ import annotations

import shutil
import sys

import pytest

from mechframe import steps


def test_on_windows_theyre_powershells(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert steps.migrate("blog") == (".venv/Scripts/python.exe -m app.migrations upgrade blog@head")
    assert steps.on_the_path() == '$env:PYTHONPATH = "backend"'
    assert steps.test_server().startswith('$env:TEST_DATABASE_URL = "postgresql://')
    assert steps.test_server().endswith('"; $env:MECHFRAME_REQUIRE_DB = "1"')


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_anywhere_else_theyre_a_shells(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    assert steps.migrate() == ".venv/bin/python -m app.migrations upgrade"
    assert steps.on_the_path() == "export PYTHONPATH=backend"
    # Quoted, since a shell reads < and > in the address to fill in.
    assert steps.test_server().startswith("export TEST_DATABASE_URL='postgresql://")
    assert steps.test_server().endswith("' MECHFRAME_REQUIRE_DB=1")


@pytest.mark.parametrize(
    ("platform", "running", "found", "said"),
    [
        ("linux", (3, 12, 4), {"python3.12"}, "python3.12"),
        ("linux", (3, 13, 1), {"python3.12", "python3.13"}, "python3.12"),
        ("darwin", (3, 13, 1), {"python3.13"}, "python3.13"),
        ("darwin", (3, 13, 1), set(), "'/a folder/python'"),
        ("win32", (3, 12, 4), {"py"}, "py -3.12"),
        ("win32", (3, 13, 1), {"py"}, "py -3.13"),
        ("win32", (3, 13, 1), set(), '& "/a folder/python"'),
    ],
)
def test_a_sites_python_is_one_this_computer_has(
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    running: tuple[int, int, int],
    found: set[str],
    said: str,
) -> None:
    """3.12 where it's found, since a live site runs it; or the Python that runs this
    (PR 351's review)."""
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "version_info", running)
    monkeypatch.setattr(sys, "executable", "/a folder/python")
    monkeypatch.setattr(shutil, "which", lambda name: name if name in found else None)
    assert steps.make_venv() == f"{said} -m venv .venv"


def test_each_npm_command_is_one_of_its_own() -> None:
    """Joined with PowerShell's `;`, a failed check was followed by a build that passed (PR 351's
    review)."""
    assert steps.in_web("ci", "test") == ["npm --prefix web ci", "npm --prefix web test"]
