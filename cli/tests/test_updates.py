"""What an update touches, and why a site holds one for its owner (`mechframe upgrade --json`;
`dev plans/contracts/site-updates.md`, part 2; decision 0130)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mechframe import updates
from mechframe.__main__ import main

from .conftest import set_updates, tree, write
from .test_upgrade import KERNEL_FILE, commit, git
from .test_upgrade_modules import ROUTER, SITE_ROUTER, change, repo, site

__all__ = ["repo", "site"]  # fixtures

Answer = Callable[..., tuple[int, dict[str, Any]]]


@pytest.fixture
def answer(repo: Path, site: Path, capsys: pytest.CaptureFixture[str]) -> Answer:
    """An upgrade's exit code and its JSON."""

    def run(*what: str) -> tuple[int, dict[str, Any]]:
        capsys.readouterr()
        code = main(["upgrade", *what, "--json", "--site", str(site), "--root", str(repo)])
        return code, json.loads(capsys.readouterr().out)

    return run


def entry(**fields: Any) -> dict[str, Any]:
    return {
        "id": "2026-12-30-larger-notes",
        "module": "fixture-notes",
        "version": "0.1.1",
        "touches": ["design"],
        "says": "Notes are set larger",
        **fields,
    }


def kernel_entry(**fields: Any) -> dict[str, Any]:
    made = entry(id="2026-12-30-dimmed-fields", module="kernel", says="Locked fields are dimmed.")
    del made["version"]
    return {**made, **fields}


def new_notes(repo: Path, version: str = "0.1.1") -> None:
    write(repo / ROUTER, f"router = '{version}'\n")
    change(repo, "fixture-notes", version=version)


def why(said: dict[str, Any]) -> list[str]:
    return [each["why"] for each in said["held"]]


# --- it goes by itself ------------------------------------------------------------------------


def test_a_plain_change_is_held_for_nothing_and_named_in_full(
    repo: Path, site: Path, answer: Answer
) -> None:
    write(repo / "modules/fixture-notes/migrations/0002_more.py", "revision = 'notes_0002'\n")
    new_notes(repo)
    tip = commit(repo, "second")
    before = tree(site)
    code, said = answer("all", "--dry-run")
    assert (code, tree(site)) == (0, before)
    assert (said["commit"], said["from"], said["wrote"], said["dry_run"]) == (
        tip,
        "main",
        False,
        True,
    )
    assert said["modules"] == [{"id": "fixture-notes", "was": "0.1.0", "now": "0.1.1"}]
    assert said["files"]["added"] == ["backend/migrations/fixture-notes/0002_more.py"]
    assert SITE_ROUTER in said["files"]["written"]
    assert said["migrations"] == [
        {"of": "fixture-notes", "revision": "notes_0002", "destructive": False}
    ]
    assert (said["conflicts"], said["settings"], said["updates"], said["held"]) == ([], [], [], [])
    code, said = answer("all")
    assert (code, said["wrote"], said["held"]) == (0, True, [])


def test_an_entry_that_touches_nothing_is_told_and_doesnt_hold(repo: Path, answer: Answer) -> None:
    new_notes(repo)
    set_updates(repo, entry(touches=[], says="A stylesheet's comment."))
    commit(repo, "second")
    code, said = answer("all")
    assert (code, said["held"]) == (0, [])
    assert [each["says"] for each in said["updates"]] == ["A stylesheet's comment."]


def test_a_site_with_nothing_to_take_is_held_for_nothing(answer: Answer) -> None:
    code, said = answer("all")
    assert (code, said["wrote"], said["held"], said["updates"]) == (0, False, [], [])


# --- it waits ---------------------------------------------------------------------------------


def test_what_touches_the_site_is_held_in_plain_words(
    repo: Path, site: Path, answer: Answer, capsys: pytest.CaptureFixture[str]
) -> None:
    new_notes(repo)
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    set_updates(repo, entry(touches=["money", "design"]), kernel_entry())
    commit(repo, "second")
    _, said = answer("all", "--dry-run")
    assert said["held"] == [
        {
            "why": "touches",
            "says": "fixture-notes 0.1.1 touches design and money: Notes are set larger.",
        },
        {"why": "touches", "says": "The kernel touches design: Locked fields are dimmed."},
    ]
    assert main(["upgrade", "all", "--site", str(site), "--root", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "For the site's owner to see before it goes live:" in out
    assert "  The kernel touches design: Locked fields are dimmed." in out


def test_an_entry_is_told_once(repo: Path, answer: Answer) -> None:
    new_notes(repo)
    set_updates(repo, entry(), kernel_entry())
    commit(repo, "second")
    assert len(answer("all")[1]["held"]) == 2
    write(repo / KERNEL_FILE, "SESSIONS = 3\n")
    new_notes(repo, "0.1.2")
    commit(repo, "third")
    _, said = answer("all")
    assert (said["wrote"], said["held"]) == (True, [])


def test_only_whats_taken_is_told(repo: Path, answer: Answer) -> None:
    """A module's entry waits for the run that takes the module, whichever goes first."""
    new_notes(repo)
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    set_updates(repo, entry(), kernel_entry(), entry(id="2026-12-30-pins", module="fixture-pins"))
    commit(repo, "second")
    _, said = answer("kernel")
    assert [each["module"] for each in said["updates"]] == ["kernel"]
    _, said = answer("fixture-notes")
    assert [each["module"] for each in said["updates"]] == ["fixture-notes"]


def test_a_themes_entry_is_for_the_sites_that_have_it(repo: Path, answer: Answer) -> None:
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    set_updates(
        repo,
        kernel_entry(id="2026-12-30-other", theme="vibrant-mindz"),
        kernel_entry(id="2026-12-30-ours", theme="machined-light", says="A darker line."),
    )
    commit(repo, "second")
    _, said = answer("all", "--dry-run")
    assert [each["says"] for each in said["held"]] == [
        "The machined-light theme touches design: A darker line."
    ]


def test_a_conflict_is_held(repo: Path, site: Path, answer: Answer) -> None:
    new_notes(repo)
    commit(repo, "second")
    write(site / SITE_ROUTER, "router = 'ours'\n")
    code, said = answer("all")
    assert (code, why(said), said["wrote"]) == (1, ["conflict"], False)
    assert said["conflicts"] == [{"path": SITE_ROUTER, "why": "changed on both sides"}]
    assert said["held"][0]["says"] == (
        "This site and MechFrame both changed a file, so the two have to be merged by hand: "
        f"{SITE_ROUTER}."
    )


@pytest.mark.parametrize("required", [True, False])
def test_a_new_setting_holds_only_when_its_required(
    repo: Path, answer: Answer, required: bool
) -> None:
    env = json.loads((repo / "modules/fixture-notes/module.json").read_text("utf-8"))["env"]
    env.append({"name": "FIXTURE_TOKEN", "required": required, "description": "Opens the feed"})
    change(repo, "fixture-notes", env=env, version="0.1.1")
    commit(repo, "second")
    _, said = answer("all", "--dry-run")
    assert said["settings"] == [
        {"of": "fixture-notes", "name": "FIXTURE_TOKEN", "required": required}
    ]
    assert [each["says"] for each in said["held"]] == (
        ["fixture-notes can't run without a new setting, FIXTURE_TOKEN: Opens the feed."]
        if required
        else []
    )


def test_a_setting_that_becomes_required_is_held(repo: Path, answer: Answer) -> None:
    env = json.loads((repo / "modules/fixture-notes/module.json").read_text("utf-8"))["env"]
    optional = next(each for each in env if not each["required"])
    optional["required"] = True
    change(repo, "fixture-notes", env=env, version="0.1.1")
    commit(repo, "second")
    _, said = answer("all", "--dry-run")
    assert (why(said), said["settings"]) == (["settings"], [])


def test_a_destructive_migration_is_held(repo: Path, answer: Answer) -> None:
    write(
        repo / "kernel/migrations/kernel_0002.py",
        "revision = 'kernel_0002'\ndestructive = True\n",
    )
    write(repo / "modules/fixture-notes/migrations/0002_more.py", "revision = 'notes_0002'\n")
    change(repo, "fixture-notes", version="0.1.1")
    commit(repo, "second")
    _, said = answer("all", "--dry-run")
    assert said["held"] == [
        {
            "why": "migration",
            "says": "The kernel's migration kernel_0002 removes or rewrites data the site "
            "already has.",
        }
    ]


def test_a_refusal_is_an_answer_too(
    repo: Path, site: Path, answer: Answer, capsys: pytest.CaptureFixture[str]
) -> None:
    change(repo, "fixture-notes", version="0.0.9")
    commit(repo, "second")
    before = tree(site)
    code, said = answer("all")
    assert (code, why(said), tree(site)) == (2, ["refused"], before)
    assert said["refused"] == said["held"][0]["says"]
    assert "never goes back" in said["refused"]


# --- a copy from before anything was said -----------------------------------------------------


class TestACopyFromBeforeThereWereEntries:
    @pytest.fixture
    def repo(self, site_maker: Path) -> Path:
        """A checkout whose first commit has no `updates.json`."""
        git(site_maker, "init", "-q", "-b", "main")
        git(site_maker, "config", "core.autocrlf", "false")
        (site_maker / updates.NAME).unlink()
        commit(site_maker, "first")
        return site_maker

    def test_its_held_until_it_catches_up(self, repo: Path, site: Path, answer: Answer) -> None:
        write(repo / KERNEL_FILE, "SESSIONS = 2\n")
        new_notes(repo)
        commit(repo, "a change nobody spoke for")
        assert why(answer("all", "--dry-run")[1]) == ["unsaid"]  # the ref says nothing yet either
        set_updates(repo)
        commit(repo, "entries begin")
        _, said = answer("all")
        assert said["held"] == [
            {
                "why": "unsaid",
                "says": "The site's copy of the kernel and fixture-notes is from before MechFrame "
                "said what each change touches, so someone has to read these changes.",
            }
        ]
        write(repo / KERNEL_FILE, "SESSIONS = 3\n")
        new_notes(repo, "0.1.2")
        commit(repo, "after")
        _, said = answer("all")
        assert (said["wrote"], said["held"]) == (True, [])

    def test_a_module_left_behind_while_the_kernel_went_on_is_still_held(
        self, repo: Path, site: Path, answer: Answer
    ) -> None:
        """The lock has a commit for the kernel alone, so a module's version says how old it is."""
        new_notes(repo)
        commit(repo, "a change nobody spoke for")
        set_updates(repo)
        write(repo / KERNEL_FILE, "SESSIONS = 2\n")
        commit(repo, "entries begin")
        assert why(answer("kernel")[1]) == ["unsaid"]
        _, said = answer("all")
        (reason,) = said["held"]
        assert reason["says"].startswith("The site's copy of fixture-notes is from before")


def test_entries_that_dont_validate_are_refused(repo: Path, answer: Answer) -> None:
    new_notes(repo)
    set_updates(repo, entry(touches=["everything"]))
    commit(repo, "second")
    code, said = answer("all")
    assert code == 2
    assert "updates.json doesn't validate" in said["refused"]


# --- reading a migration ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "destructive"),
    [
        ("revision = 'x_1'\n", False),
        ("revision = 'x_1'\ndestructive = False\n", False),
        ("revision = 'x_1'\ndestructive = True\n", True),
        ("revision: str = 'x_1'\ndestructive: bool = True\n", True),
        ("revision = 'x_1'\ndestructive = bool(1)\n", True),  # not written out: it may be true
    ],
)
def test_a_migration_is_read_without_running_it(text: str, destructive: bool) -> None:
    found = updates.migration("backend/migrations/shop/0002_x.py", text.encode())
    assert found == updates.Migration("shop", "x_1", destructive)


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("backend/migrations/shop/helpers.py", "destructive = True\n"),
        ("backend/migrations/shop/notes.md", "revision = 'x_1'"),
        ("backend/modules/shop/service.py", "revision = 'x_1'\n"),
    ],
)
def test_what_isnt_a_migration_is_none(path: str, text: str) -> None:
    assert updates.migration(path, text.encode()) is None
