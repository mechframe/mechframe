"""The commands the CLI prints, in this computer's own words (decision 0145): they were
PowerShell's alone, whatever they were printed on."""

from __future__ import annotations

import sys

import pytest

from mechframe import steps


def test_on_windows_theyre_powershells(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert steps.make_venv() == "py -3.12 -m venv .venv"
    assert steps.migrate("blog") == (".venv/Scripts/python.exe -m app.migrations upgrade blog@head")
    assert steps.on_the_path() == '$env:PYTHONPATH = "backend"'
    assert steps.in_web("npm ci", "npm test") == "cd web; npm ci; npm test; cd .."


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_anywhere_else_theyre_a_shells(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    assert steps.make_venv() == "python3.12 -m venv .venv"
    assert steps.migrate() == ".venv/bin/python -m app.migrations upgrade"
    assert steps.on_the_path() == "export PYTHONPATH=backend"
    assert steps.in_web("npm ci", "npm test") == "(cd web && npm ci && npm test)"
