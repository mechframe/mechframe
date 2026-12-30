"""Which commit the sites that update themselves get (`tools/release.py`; decision 0132)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from tools import release
from tools.release import HOURS, Build, NotYet, Refused, build, main, ready

ROOT = Path(__file__).resolve().parent.parent


def git(folder: Path, *args: str) -> str:
    who = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    done = subprocess.run(  # noqa: S603  (Git itself, on the test's own throwaway repository)
        ["git", "-C", str(folder), *who, *args],  # noqa: S607
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return done.stdout.strip()


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A clone whose main has three commits, and whose origin is bare."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    for folder in (origin, clone):
        folder.mkdir()
    git(origin, "init", "-q", "--bare", "-b", "main")
    git(clone, "init", "-q", "-b", "main")
    git(clone, "remote", "add", "origin", str(origin))
    for number in range(3):
        git(clone, "commit", "-q", "--allow-empty", "-m", str(number))
    git(clone, "push", "-q", "origin", "main")
    git(clone, "fetch", "-q", "origin")
    return clone


def at(checkout: Path, back: int) -> str:
    return git(checkout, "rev-parse", f"main~{back}" if back else "main")


def released(checkout: Path) -> str:
    git(checkout, "fetch", "-q", "origin")
    return git(checkout, "rev-parse", "origin/released")


def answer(commit: Any = "a" * 40, hours: float = HOURS + 3, **changes: Any) -> dict[str, Any]:
    said = {"commit": commit, "up_seconds": int(hours * 3600)}
    return {"status": "ok", "version": "0.1.0", "database": "ok", "build": said, **changes}


def test_what_the_test_site_ran_for_a_day_is_released(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    commit = at(checkout, 1)
    monkeypatch.setattr(release, "_asked", lambda url: answer(commit))
    assert main(["--site", "https://test.example"], root=checkout) == 0
    assert released(checkout) == commit
    assert capsys.readouterr().out == f"Released {commit[:7]}, the first.\n"
    assert main(["--site", "https://test.example"], root=checkout) == 0
    assert "is released already" in capsys.readouterr().out


def test_one_it_has_run_for_less_waits_and_nothings_wrong(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(release, "_asked", lambda url: answer(at(checkout, 0), hours=3))
    assert main(["--site", "https://test.example"], root=checkout) == 0
    assert f"for 3 of {HOURS} hours" in capsys.readouterr().out
    assert "released" not in git(checkout, "ls-remote", "--heads", "origin")


@pytest.mark.parametrize(
    ("said", "why"),
    [
        (answer(status="unavailable"), "isn't well"),
        ("nothing like it", "isn't well"),
        ({"status": "ok", "version": "0.1.0", "database": "ok"}, "HEALTH_SHOWS_BUILD"),
        (answer(commit=None), "HEALTH_SHOWS_BUILD"),
    ],
)
def test_a_test_site_that_isnt_well_or_doesnt_say_releases_nothing(said: Any, why: str) -> None:
    with pytest.raises(Refused, match=why):
        build(said)


def test_a_day_is_counted_from_when_it_last_started() -> None:
    assert ready(Build("a" * 40, HOURS)) == "a" * 40
    with pytest.raises(NotYet):
        ready(Build("a" * 40, HOURS - 0.1))


def test_it_only_moves_forward(checkout: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--commit", at(checkout, 1)], root=checkout) == 0
    git(checkout, "fetch", "-q", "origin")
    assert main(["--commit", at(checkout, 2)], root=checkout) == 1
    assert "it never goes back" in capsys.readouterr().err
    assert released(checkout) == at(checkout, 1)
    assert main(["--commit", at(checkout, 0)], root=checkout) == 0
    assert released(checkout) == at(checkout, 0)


def test_only_a_commit_on_main_is_released(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(checkout, "checkout", "-q", "-b", "else")
    git(checkout, "commit", "-q", "--allow-empty", "-m", "someone's branch")
    for named in (git(checkout, "rev-parse", "HEAD"), "nothing-like-it"):
        assert main([f"--commit={named}"], root=checkout) == 1
        assert "isn't a commit on main" in capsys.readouterr().err


def test_the_test_site_is_asked_over_https_alone(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--site", "http://test.example"]) == 1
    assert "https://" in capsys.readouterr().err


def test_the_job_runs_before_the_sites_take_theirs_and_names_no_site() -> None:
    ours = (ROOT / ".github/workflows/release.yml").read_text("utf-8")
    theirs = (ROOT / "templates/site/.github/workflows/update.yml").read_text("utf-8")
    assert 'cron: "45 8 * * *"' in ours
    assert 'cron: "15 9 * * *"' in theirs
    assert "vars.TEST_SITE_URL" in ours
