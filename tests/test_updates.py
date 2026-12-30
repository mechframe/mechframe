"""CI fails a change that could touch a site and doesn't say so (`tools.updates`;
SPEC.md section 13; decision 0130)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tools.updates import ROOT, compare, main
from tools.validate_schemas import check

_GIT = shutil.which("git")
assert _GIT, "these tests need Git"
GIT: str = _GIT
CSS = "modules/gallery/web/gallery.css"
Judge = Callable[..., list[str]]


def git(root: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 (Git itself, on the test's own throwaway repository)
        [GIT, "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, "utf-8", newline="\n")


def module(root: Path, module_id: str, version: str, *needs: str) -> None:
    data = {
        "id": module_id,
        "version": version,
        "status": "experimental",
        "requires": {"kernel": "^0.1", "modules": dict.fromkeys(needs, "^0.1")},
    }
    write(root, f"modules/{module_id}/module.json", json.dumps(data))


def says(root: Path, *entries: dict[str, Any]) -> None:
    write(root, "updates.json", json.dumps({"updates": list(entries)}))


def entry(module_id: str = "gallery", version: str | None = "0.1.1", **more: Any) -> dict[str, Any]:
    made = {
        "id": "2026-12-30-new-look",
        "module": module_id,
        "touches": ["design"],
        "says": "The gallery's frames are thinner.",
    }
    return {**made, **({"version": version} if version else {}), **more}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small checkout on `main`: the kernel, a theme, and modules with and without money."""
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, "kernel/web/src/ui/kit.css", "a {}\n")
    write(root, "themes/plain/tokens.css", "a {}\n")
    write(root, "templates/site/.env.example", "DEBUG=false\n")
    module(root, "gallery", "0.1.0")
    write(root, CSS, "a {}\n")
    write(root, "modules/gallery/web/Gallery.tsx", "export {};\n")
    module(root, "payments", "0.1.0")
    module(root, "tickets", "0.1.0", "payments")
    write(root, "modules/tickets/backend/tickets/service.py", "PRICE = 1\n")
    says(root)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    git(root, "switch", "-q", "-c", "work")
    return root


@pytest.fixture
def judged(repo: Path) -> Judge:
    """What's wrong once the work is committed."""

    def run() -> list[str]:
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "work")
        return compare(repo, "main")

    return run


# --- what needs an entry ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "text", "named"),
    [
        ("kernel/web/src/ui/kit.css", "a { b: c }\n", '"module": "kernel"'),
        ("themes/plain/tokens.css", "a { b: c }\n", '"module": "kernel", "theme": "plain"'),
        ("templates/site/.env.example", "DEBUG=false\nNEW_KEY=\n", "a new setting, NEW_KEY"),
        (CSS, "a { b: c }\n", '"module": "gallery"'),
        ("modules/tickets/backend/tickets/service.py", "PRICE = 2\n", "and tickets takes money"),
        ("modules/payments/web/Pay.tsx", "export {};\n", "and payments takes money"),
    ],
)
def test_a_change_that_could_touch_a_site_needs_an_entry(
    repo: Path, judged: Judge, path: str, text: str, named: str
) -> None:
    write(repo, path, text)
    (line,) = judged()
    assert path in line
    assert named in line


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("modules/gallery/web/Gallery.tsx", "export const a = 1;\n"),
        ("modules/tickets/MODULE.md", "# Tickets\n"),
        ("modules/tickets/CHANGELOG.md", "## 0.1.1\n"),
        ("modules/tickets/tests/backend/test_price.py", "\n"),
        ("modules/tickets/web/tickets.test.tsx", "\n"),
        ("harness/web/src/kit.css", "a { b: c }\n"),
        ("templates/site/.env.example", "# How to run it\nDEBUG=true\n"),
        ("docs/notes.md", "Notes\n"),
        ("themes/fresh/tokens.css", "a {}\n"),  # no site has a theme that's new
        ("modules/fresh/web/fresh.css", "a {}\n"),  # or a module
    ],
)
def test_a_change_no_site_would_feel_needs_none(
    repo: Path, judged: Judge, path: str, text: str
) -> None:
    write(repo, path, text)
    assert judged() == []


def test_a_new_module_that_takes_money_needs_none(repo: Path, judged: Judge) -> None:
    module(repo, "raffles", "0.1.0", "payments")
    write(repo, "modules/raffles/backend/raffles/service.py", "PRICE = 1\n")
    assert judged() == []


def test_a_module_that_starts_taking_money_needs_one(repo: Path, judged: Judge) -> None:
    module(repo, "gallery", "0.1.1", "payments")
    (line,) = judged()
    assert "and gallery takes money" in line


def test_a_stylesheet_moved_is_a_change(repo: Path, judged: Judge) -> None:
    (repo / CSS).rename(repo / "modules/gallery/web/frames.css")
    (line,) = judged()
    assert CSS in line or "frames.css" in line


# --- the entry --------------------------------------------------------------------------------


@pytest.mark.parametrize("touches", [["design"], []])
def test_an_entry_speaks_for_its_module(repo: Path, judged: Judge, touches: list[str]) -> None:
    write(repo, CSS, "a { b: c }\n")
    module(repo, "gallery", "0.1.1")
    says(repo, entry(touches=touches))
    assert judged() == []


def test_an_entry_for_another_module_doesnt(repo: Path, judged: Judge) -> None:
    write(repo, CSS, "a { b: c }\n")
    module(repo, "tickets", "0.1.1", "payments")
    says(repo, entry("tickets"))
    (line,) = judged()
    assert line.startswith(CSS)


def test_a_themes_entry_speaks_for_it_alone(repo: Path, judged: Judge) -> None:
    write(repo, "themes/plain/tokens.css", "a { b: c }\n")
    write(repo, "kernel/web/src/ui/kit.css", "a { b: c }\n")
    says(repo, entry("kernel", None, theme="plain"))
    (line,) = judged()
    assert line.startswith("kernel/web/src/ui/kit.css")


def test_the_kernels_entry_speaks_for_every_theme(repo: Path, judged: Judge) -> None:
    write(repo, "themes/plain/tokens.css", "a { b: c }\n")
    says(repo, entry("kernel", None))
    assert judged() == []


def test_an_entry_already_out_doesnt_speak_for_a_new_change(repo: Path, judged: Judge) -> None:
    git(repo, "switch", "-q", "main")
    module(repo, "gallery", "0.1.1")
    says(repo, entry())
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "out")
    git(repo, "switch", "-q", "-C", "work")
    write(repo, CSS, "a { b: c }\n")
    (line,) = judged()
    assert line.startswith(CSS)


@pytest.mark.parametrize(
    ("made", "named", "said"),
    [("0.1.1", "0.1.2", "this change makes it 0.1.1"), ("0.1.0", "0.1.0", "is out already")],
)
def test_an_entry_names_the_version_that_brings_it(
    repo: Path, judged: Judge, made: str, named: str, said: str
) -> None:
    """A site finds a module's entries by its version, so one under an old version is never told."""
    write(repo, CSS, "a { b: c }\n")
    module(repo, "gallery", made)
    says(repo, entry(version=named))
    (line,) = judged()
    assert said in line


def test_an_entry_stays_once_its_out(repo: Path, judged: Judge) -> None:
    git(repo, "switch", "-q", "main")
    says(repo, entry("kernel", None))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "out")
    git(repo, "switch", "-q", "-C", "work")
    says(repo)
    (line,) = judged()
    assert "2026-12-30-new-look is gone" in line


def test_what_main_did_meanwhile_isnt_this_changes(repo: Path, judged: Judge) -> None:
    git(repo, "switch", "-q", "main")
    write(repo, CSS, "a { b: c }\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "someone else's")
    git(repo, "switch", "-q", "work")
    write(repo, "docs/notes.md", "Notes\n")
    assert judged() == []


# --- the command, and CI's job ----------------------------------------------------------------


def test_it_runs_with_nothing_installed() -> None:
    """CI's job has Git and Python alone: `-S` leaves every installed package out."""
    done = subprocess.run(
        [sys.executable, "-S", "-m", "tools.updates", "--since", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
    )
    assert (done.returncode, done.stderr) == (0, "")


def test_a_commit_that_isnt_there_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--since", "no-such-branch"]) == 2
    assert "no-such-branch" in capsys.readouterr().err


def test_ci_runs_it_on_every_pull_request_and_waits_for_it() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    job = workflow.split("\n  touches:\n", 1)[1].split("\n  python:\n", 1)[0]
    assert "if: github.event_name == 'pull_request'" in job
    assert "fetch-depth: 2" in job
    assert "run: python3 -m tools.updates --since HEAD^1" in job
    result = workflow.split("\n  result:\n", 1)[1]
    assert "needs: [changes, touches," in result


# --- what `tools.validate_schemas` holds ------------------------------------------------------


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """The repo's own manifests, with an `updates.json` to try."""
    for name in ("schema", "recipes", "themes"):
        shutil.copytree(ROOT / name, tmp_path / name)
    for name in ("kernel/kernel.json", "modules/media/module.json", "modules/media/MODULE.md"):
        write(tmp_path, name, (ROOT / name).read_text("utf-8"))
    for name in ("catalog.json", "advisories.json"):
        shutil.copy(ROOT / name, tmp_path / name)
    return tmp_path


@pytest.mark.parametrize(
    ("made", "problem"),
    [
        (entry("kernel", None), None),
        (entry("media", "0.1.0"), None),
        (entry("kernel", None, theme="vibrant-mindz"), None),
        (entry("kernel", None, theme="no-such"), "there's no theme no-such"),
        (entry("no-such"), "there's no module no-such"),
        (entry("media", "99.0.0"), "not 99.0.0 yet"),
        (entry("media", None), "'version' is a required property"),
        (entry("kernel", "0.1.0"), "should not be valid under"),
        (entry("media", "0.1.0", theme="vibrant-mindz"), "should not be valid under"),
        (entry("kernel", None, touches=["looks"]), "'looks' is not one of"),
        (entry("kernel", None, id="new-look"), "does not match"),
    ],
)
def test_an_entry_holds_together(checkout: Path, made: dict[str, Any], problem: str | None) -> None:
    says(checkout, made)
    found = check(checkout).problems
    if problem is None:
        assert found == []
    else:
        (line,) = found
        assert line.startswith("updates.json: ")
        assert problem in line


def test_two_entries_cant_share_an_id(checkout: Path) -> None:
    says(checkout, entry("kernel", None), entry("media", "0.1.0"))
    (line,) = check(checkout).problems
    assert line == "updates.json: 2026-12-30-new-look is there twice"
