"""A site's own update from MechFrame, step by step (`tools/site_update.py`;
`dev plans/contracts/site-updates.md`, part 4; decision 0131).

The site is a real one made from the fixtures' checkout, in a Git repository with a bare
`origin`. The host, the pages and GitHub are stand-ins that say what they were asked for.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from mechframe import upgrade
from tools import site_update
from tools.site_issue import Note
from tools.site_pages import HEALTH, HOME, WallError
from tools.site_update import AHEAD, BRANCH, PUT_BACK, WATCH, Live, Stop, take, tell

from .conftest import set_updates, write
from .test_upgrade import KERNEL_FILE, SITE_KERNEL_FILE, commit, git
from .test_upgrade_modules import ROUTER, SITE_ROUTER, change
from .test_upgrade_modules import repo as repo
from .test_upgrade_modules import site as made

__all__ = ["made", "repo"]  # fixtures

MIGRATION = "modules/fixture-notes/migrations/0002_more.py"
TOLD = {"id": "2026-12-30-notes", "module": "fixture-notes", "version": "0.1.1"}


class Issue:
    """The site's one issue."""

    def __init__(self) -> None:
        self.note: Note | None = None
        self.closed: list[str] = []

    def open(self) -> Note | None:
        return self.note

    def say(self, note: Note) -> None:
        self.note = note

    def close(self, says: str) -> None:
        self.note = None
        self.closed.append(says)

    @property
    def state(self) -> str:
        return self.note.state if self.note else ""

    @property
    def says(self) -> str:
        return self.note.body if self.note else ""


class Host:
    """What was copied, and what each deploy held. `answers` are the deploys that work."""

    def __init__(self, *answers: bool, copies: bool = True) -> None:
        self.answers, self.copies = list(answers), copies
        self.did: list[str] = []
        self.ahead: list[bool] = []

    def copy(self, name: str) -> None:
        if not self.copies:
            raise Stop("The host wouldn't copy the database: not allowed")
        self.did.append("copy")

    def tidy(self) -> None:
        self.did.append("tidy")

    def up(self, folder: Path) -> bool:
        assert (folder / "mechframe.lock.json").is_file()
        assert not (folder / "node_modules").exists()
        text = (folder / SITE_ROUTER).read_text("utf-8").strip()
        self.did.append(text if text.startswith("router = ") else "the first")
        self.ahead.append((folder / AHEAD).is_file())
        return self.answers.pop(0) if self.answers else True


class Pages:
    """A look at a time: each names what's wrong, and the last goes on."""

    def __init__(self, *looks: dict[str, str]) -> None:
        self.looks = [{HEALTH: "", HOME: "", "/about": "", **each} for each in looks or ({},)]
        self.read = 0

    def enter(self) -> None:
        pass

    def look(self) -> dict[str, str]:
        self.read += 1
        return self.looks.pop(0) if len(self.looks) > 1 else self.looks[0]


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    folder = tmp_path / "origin.git"
    folder.mkdir()
    git(folder, "init", "-q", "--bare", "-b", "main")
    return folder


@pytest.fixture
def site(made: Path, origin: Path) -> Path:
    git(made, "init", "-q", "-b", "main")
    git(made, "config", "core.autocrlf", "false")
    git(made, "remote", "add", "origin", str(origin))
    commit(made, "the site")
    git(made, "push", "-q", "origin", "main")
    return made


@pytest.fixture
def issue() -> Issue:
    return Issue()


@pytest.fixture
def update(repo: Path) -> Callable[..., str]:
    """MechFrame's next commit: a module's new copy, a migration in it if asked, and what
    `updates.json` says of it."""

    def make(*touches: str, migration: str = "", number: int = 2) -> str:
        write(repo / ROUTER, f"router = {number}\n")
        change(repo, "fixture-notes", version=f"0.1.{number - 1}")
        if migration:
            write(repo / MIGRATION, migration)
        said = {**TOLD, "version": f"0.1.{number - 1}", "id": f"2026-12-30-notes-{number}"}
        set_updates(repo, {**said, "touches": list(touches), "says": "Notes load faster."})
        return commit(repo, f"number {number}")

    return make


@pytest.fixture
def taken(site: Path, repo: Path, issue: Issue, update: Callable[..., str]) -> Callable[..., Live]:
    """The site with an update committed on its branch, ready to go live."""

    def make(host: Host, pages: Pages, *, migration: str = "") -> Live:
        update(migration=migration)
        found = take(site, repo, issue)
        assert found.go, found.says
        return Live(
            site,
            issue,
            host,
            pages,
            commit=found.commit,
            mechframe=found.mechframe,
            sleep=lambda _: None,
        )

    return make


def on(origin: Path, branch: str = "main") -> str:
    return git(origin, "rev-parse", branch)


def files(origin: Path, branch: str = "main") -> list[str]:
    return git(origin, "ls-tree", "-r", "--name-only", branch).splitlines()


# --- taking it --------------------------------------------------------------------------------


def test_an_update_that_touches_nothing_goes_to_the_checks_on_a_branch(
    site: Path, repo: Path, origin: Path, issue: Issue, update: Callable[..., str]
) -> None:
    before = on(origin)
    tip = update()
    found = take(site, repo, issue)
    assert (found.go, found.mechframe) == (True, tip)
    assert on(origin) == before  # the site's main is untouched
    assert on(origin, BRANCH) == found.commit
    assert git(origin, "rev-parse", f"{BRANCH}^") == before
    assert git(origin, "show", f"{BRANCH}:{SITE_ROUTER}") == "router = 2"
    message = git(origin, "log", "-1", "--format=%B", BRANCH)
    assert "fixture-notes 0.1.0 to 0.1.1" in message
    assert "Notes load faster." in message
    assert issue.note is None


def test_nothing_new_goes_no_further(site: Path, repo: Path, issue: Issue) -> None:
    found = take(site, repo, issue)
    assert (found.go, found.says) == (False, "MechFrame has nothing new for this site.")
    assert issue.note is None


def test_words_for_agents_alone_arent_worth_a_deploy(
    site: Path, repo: Path, origin: Path, issue: Issue
) -> None:
    write(repo / "modules/fixture-notes/CHANGELOG.md", "# Changelog\n\nMore words.\n")
    commit(repo, "words")
    assert not take(site, repo, issue).go
    assert BRANCH not in git(origin, "branch", "--format=%(refname:short)").split()


def test_a_site_ahead_of_what_it_follows_waits_quietly(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    """Taken by hand from a later commit: nothing for its owner to do."""
    update()
    assert take(site, repo, issue).go
    git(repo, "checkout", "-q", "HEAD^")
    found = take(site, repo, issue)
    assert not found.go
    assert "newer" in found.says
    assert issue.note is None


def test_an_update_that_touches_the_design_waits_and_says_how_to_say_yes(
    site: Path,
    repo: Path,
    origin: Path,
    issue: Issue,
    update: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-site")
    before = on(origin)
    tip = update("design")
    assert not take(site, repo, issue).go
    assert issue.state == "held"
    assert "fixture-notes 0.1.1 touches design: Notes load faster." in issue.says
    assert "https://github.com/someone/their-site/actions/workflows/update.yml" in issue.says
    assert f"```\n{tip}\n```" in issue.says
    # Said once: why it waits has it, so what's in it doesn't say it again.
    assert issue.says.split("<!--")[0].count("Notes load faster.") == 1
    assert on(origin) == before
    git(site, "reset", "-q", "--hard")
    found = take(site, repo, issue, approve=tip)
    assert "Notes load faster." in git(origin, "log", "-1", "--format=%B", found.commit)


@pytest.mark.parametrize(
    ("touches", "goes"),
    [(["design"], True), (["design", "money"], True), (["settings"], False)],
    ids=["design", "design and money", "a setting"],
)
def test_the_test_site_runs_a_design_or_money_change_before_anyone_is_asked(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str], touches: list[str], goes: bool
) -> None:
    update(*touches)
    assert take(site, repo, issue, tries=True).go is goes
    assert issue.state == ("" if goes else "held")


def test_the_test_site_still_asks_after_one_was_put_back(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    issue.note = Note("unwell", "0" * 40, "The one before.")
    update("design")
    assert not take(site, repo, issue, tries=True).go
    waits, brings = issue.says.split("<!--")[0].split("**What's in it:**")
    assert site_update.PUT_BACK in waits
    assert "touches design" not in waits  # not a reason here, so it's said below instead
    assert "Notes load faster." in brings


@pytest.mark.parametrize(("follows", "tries"), [("main", True), ("released", False), ("", False)])
def test_a_site_that_follows_main_is_a_test_site(
    site: Path, monkeypatch: pytest.MonkeyPatch, follows: str, tries: bool
) -> None:
    seen: list[bool] = []

    def took(*_: object, tries: bool, **__: object) -> site_update.Taken:
        seen.append(tries)
        return site_update.Taken(False, "Nothing new.")

    monkeypatch.setattr(site_update, "take", took)
    monkeypatch.setattr(site_update.GitHub, "here", lambda: None)
    monkeypatch.setenv("FOLLOWS", follows)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    assert site_update.main(["take", "--site", str(site)]) == 0
    assert seen == [tries]


@pytest.mark.parametrize(
    ("event", "follows", "hours", "looks"),
    [
        ("schedule", "main", 19, False),
        ("schedule", "main", 21, True),
        ("workflow_dispatch", "main", 1, True),
        ("schedule", "released", 1, True),
    ],
    ids=["too soon", "a day on", "started by someone", "a site that isn't the test site"],
)
def test_the_test_site_runs_each_version_a_day_however_late_the_schedule_starts(
    site: Path,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    event: str,
    follows: str,
    hours: int,
    looks: bool,
) -> None:
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{int(time.time()) - hours * 3600} +0000")
    git(site, "commit", "-q", "--amend", "--no-edit")
    monkeypatch.setattr(site_update, "ROOT", repo)
    monkeypatch.setattr(site_update.GitHub, "here", Issue)
    monkeypatch.setenv("FOLLOWS", follows)
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    assert site_update.main(["take", "--site", str(site)]) == 0
    assert ("nothing new for this site" in capsys.readouterr().out) is looks


def test_a_yes_covers_the_commit_it_names_and_none_after(
    site: Path, repo: Path, origin: Path, issue: Issue, update: Callable[..., str]
) -> None:
    yes = update("design")
    assert not take(site, repo, issue).go
    git(site, "checkout", "-qf", "main")
    git(site, "reset", "-q", "--hard")
    update("money", number=3)
    found = take(site, repo, issue, approve=yes)
    assert (found.go, found.mechframe) == (True, yes)
    assert git(origin, "show", f"{BRANCH}:{SITE_ROUTER}") == "router = 2"


@pytest.mark.parametrize("named", ["nothing-like-it", "--all"])
def test_a_yes_for_no_commit_of_mechframes_is_refused(
    site: Path, repo: Path, issue: Issue, named: str
) -> None:
    with pytest.raises(Stop, match="isn't a commit of MechFrame's that this site follows"):
        take(site, repo, issue, approve=named)


def test_a_yes_for_a_commit_not_released_yet_is_refused(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    later = update()
    git(repo, "checkout", "-q", "HEAD^")
    with pytest.raises(Stop, match="that this site follows"):
        take(site, repo, issue, approve=later)


def test_a_file_both_sides_changed_is_taken_by_hand_even_with_a_yes(
    site: Path, repo: Path, issue: Issue
) -> None:
    write(site / SITE_KERNEL_FILE, "SESSIONS = 'the site'\n")
    commit(site, "its own")
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    tip = commit(repo, "second")
    for approve in ("", tip):
        assert not take(site, repo, issue, approve=approve).go
        assert issue.state == "hand"
        assert SITE_KERNEL_FILE in issue.says
        git(site, "clean", "-qfdx")


def test_a_migration_that_removes_data_is_taken_by_hand(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    tip = update(migration="revision = '0002'\ndestructive = True\n")
    assert not take(site, repo, issue, approve=tip).go
    assert issue.state == "hand"
    assert "removes or rewrites data" in issue.says


def test_the_sites_own_workflows_are_changed_by_hand(site: Path, repo: Path, issue: Issue) -> None:
    write(repo / "templates/site/.github/workflows/ci.yml", "name: CI\n")
    commit(repo, "the site's checks")
    assert not take(site, repo, issue).go
    assert issue.state == "hand"
    assert "GitHub doesn't let a workflow change those" in issue.says


def test_a_workflow_the_site_already_has_is_changed_by_hand_too(
    site: Path, repo: Path, issue: Issue
) -> None:
    write(repo / "templates/site/.github/workflows/ci.yml", "name: CI\n")
    commit(repo, "the site's checks")
    upgrade.run(site, (upgrade.ALL,), root=repo, ref="HEAD")
    commit(site, "taken by hand")
    git(site, "push", "-q", "origin", "main")
    # The first thing Git lists, and a change to a file and not a new one: ` M .github/...`.
    write(repo / "templates/site/.github/workflows/ci.yml", "name: Checks\n")
    commit(repo, "the site's checks, renamed")
    assert not take(site, repo, issue).go
    assert issue.state == "hand"
    assert "GitHub doesn't let a workflow change those" in issue.says


def test_a_file_both_changed_in_places_apart_goes_by_itself(
    site: Path, repo: Path, issue: Issue
) -> None:
    lines = "one\ntwo\nthree\nfour\nfive\n"
    write(repo / "templates/site/web/package.json", lines)
    upgrade.run(site, (upgrade.ALL,), root=repo, ref=commit(repo, "five lines"))
    write(site / "web/package.json", lines.replace("one", "ours"))
    commit(site, "the site's own")
    git(site, "push", "-q", "origin", "main")
    write(repo / "templates/site/web/package.json", lines.replace("five", "theirs"))
    commit(repo, "the template's")
    found = take(site, repo, issue)
    assert (found.go, issue.state) == (True, "")
    joined = git(site, "show", f"{found.commit}:web/package.json")
    assert joined == "ours\ntwo\nthree\nfour\ntheirs"


def test_a_document_both_changed_stays_the_sites_and_holds_nothing_up(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    write(site / "README.md", "# Our own words\n")
    commit(site, "the site's own")
    git(site, "push", "-q", "origin", "main")
    write(repo / "templates/site/README.md", "# MechFrame's new words\n")
    update()
    found = take(site, repo, issue)
    assert (found.go, issue.state) == (True, "")
    assert git(site, "show", f"{found.commit}:README.md") == "# Our own words"
    said = git(site, "log", "-1", "--format=%B", found.commit)
    assert "**Kept as this site has it,** though MechFrame's copy changed too: README.md." in said


def test_a_document_isnt_what_an_update_taken_by_hand_waits_for(
    site: Path, repo: Path, issue: Issue
) -> None:
    write(site / "README.md", "# Our own words\n")
    write(site / SITE_KERNEL_FILE, "SESSIONS = 'ours'\n")
    commit(site, "the site's own")
    write(repo / "templates/site/README.md", "# MechFrame's new words\n")
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    commit(repo, "both")
    assert not take(site, repo, issue).go
    assert issue.state == "hand"
    assert f"both changed a file, so the two have to be merged by hand: {SITE_KERNEL_FILE}." in (
        issue.says
    )


def test_an_upgrade_that_is_refused_is_taken_by_hand(site: Path, repo: Path, issue: Issue) -> None:
    change(repo, "fixture-pins", requires={"kernel": ">=99.0", "modules": {}})
    commit(repo, "needs a kernel nobody has")
    assert not take(site, repo, issue).go
    assert issue.state == "hand"
    assert ">=99.0" in issue.says


@pytest.mark.parametrize("state", ["checks", "deploy", "unwell"])
def test_what_went_wrong_isnt_tried_again_each_night(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str], state: str
) -> None:
    tip = update()
    issue.note = Note(state, tip, "It went wrong.")
    found = take(site, repo, issue)
    assert (found.go, issue.state) == (False, state)
    assert take(site, repo, issue, approve=tip).go  # but its owner may ask


@pytest.mark.parametrize("state", ["checks", "deploy"])
def test_the_next_update_is_tried_after_one_that_never_went_live(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str], state: str
) -> None:
    issue.note = Note(state, "0" * 40, "It went wrong.")
    update()
    assert take(site, repo, issue).go


def test_after_one_was_put_back_the_next_waits_for_a_yes_however_many_nights(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    issue.note = Note("unwell", "0" * 40, "It was put back.")
    update()
    for number in (3, 4):
        assert not take(site, repo, issue).go
        assert issue.state == "held"
        assert PUT_BACK in issue.says
        git(site, "reset", "-q", "--hard")
        tip = update(number=number)
    assert take(site, repo, issue, approve=tip).go


def test_a_site_that_needs_a_look_takes_nothing(
    site: Path, repo: Path, issue: Issue, update: Callable[..., str]
) -> None:
    issue.note = Note("stuck", "0" * 40, "It needs a look.")
    update()
    assert not take(site, repo, issue).go
    assert issue.state == "stuck"


def test_an_issue_with_nothing_behind_it_any_more_is_closed(
    site: Path, repo: Path, issue: Issue
) -> None:
    issue.note = Note("held", "0" * 40, "It waits.")
    assert not take(site, repo, issue).go
    assert issue.note is None
    assert len(issue.closed) == 1


# --- putting it live --------------------------------------------------------------------------


def test_a_good_one_is_copied_deployed_read_and_goes_to_main(
    taken: Callable[..., Live], origin: Path, issue: Issue
) -> None:
    host, pages = Host(), Pages()
    live = taken(host, pages)
    issue.note = Note("checks", "0" * 40, "The one before.")
    assert live.run()
    assert host.did == ["copy", "router = 2", "tidy"]
    assert pages.read == 1 + WATCH // site_update.EVERY + 1  # before, then for the whole watch
    assert on(origin) == live.commit
    assert issue.note is None
    assert "is live" in issue.closed[0]


def test_nothing_goes_live_when_main_moved_while_the_checks_ran(
    taken: Callable[..., Live], site: Path, origin: Path
) -> None:
    host = Host()
    live = taken(host, Pages())
    git(site, "checkout", "-q", "-b", "else", live.previous)
    write(site / "web/src/site/new.ts", "export {};\n")
    moved = commit(site, "someone's own change")
    git(site, "push", "-q", "origin", "else:main")
    with pytest.raises(Stop, match="main moved"):
        live.run()
    assert host.did == []
    assert on(origin) == moved


@pytest.mark.parametrize("where", [HEALTH, HOME])
def test_a_site_that_isnt_well_already_is_left_alone(
    taken: Callable[..., Live], issue: Issue, where: str
) -> None:
    host = Host()
    assert not taken(host, Pages({where: "answered 503"})).run()
    assert host.did == []
    assert issue.state == "deploy"
    assert "answered 503" in issue.says


def test_without_a_copy_of_the_database_nothing_goes_live(
    taken: Callable[..., Live], origin: Path, issue: Issue
) -> None:
    host = Host(copies=False)
    live = taken(host, Pages())
    assert not live.run()
    assert host.did == []
    assert on(origin) == live.previous
    assert "no copy of the database" in issue.says
    assert "not allowed" in issue.says


def test_one_that_never_starts_leaves_the_version_before_it(
    taken: Callable[..., Live], origin: Path, issue: Issue
) -> None:
    host = Host(False)
    live = taken(host, Pages())
    assert not live.run()
    assert host.did == ["copy", "router = 2"]  # the host never moved the traffic: nothing to undo
    assert on(origin) == live.previous
    assert issue.state == "deploy"


def test_one_that_never_starts_may_have_moved_the_database(
    taken: Callable[..., Live], origin: Path
) -> None:
    """Its migrations run before its health check, so what goes live from main next may meet a
    database that's ahead."""
    live = taken(Host(False), Pages(), migration="revision = '0002'\n")
    assert not live.run()
    assert AHEAD in files(origin)
    named = json.loads(git(origin, "show", f"main:{AHEAD}"))["revisions"]
    assert {"fixture_notes_0001", "0002", "kernel_0001"} <= set(named)


def test_one_that_goes_live_unwell_is_put_back(
    taken: Callable[..., Live], origin: Path, issue: Issue
) -> None:
    host = Host()
    pages = Pages({}, {}, {"/about": "answered 500"}, {"/about": "answered 500"}, {})
    live = taken(host, pages)
    assert not live.run()
    assert host.did == ["copy", "router = 2", "the first"]
    assert host.ahead == [False, False]  # no migration came with it
    assert on(origin) == live.previous
    assert issue.state == "unwell"
    assert "/about answered 500." in issue.says


def test_one_put_back_with_a_migration_in_it_says_the_database_is_ahead(
    taken: Callable[..., Live], origin: Path, issue: Issue
) -> None:
    host = Host()
    bad = {HOME: "answered 500"}
    live = taken(host, Pages({}, bad, bad, {}), migration="revision = '0002'\n")
    assert not live.run()
    assert host.ahead == [False, True]
    assert git(origin, "rev-parse", "main^") == live.previous
    changed = git(origin, "diff", "--name-only", live.previous, "main")
    assert changed == AHEAD  # and nothing else
    assert issue.state == "unwell"


def test_the_update_after_takes_the_file_away(
    taken: Callable[..., Live],
    site: Path,
    repo: Path,
    origin: Path,
    issue: Issue,
    update: Callable[..., str],
) -> None:
    bad = {HOME: "answered 500"}
    assert not taken(Host(), Pages({}, bad, bad, {}), migration="revision = '0002'\n").run()
    git(site, "fetch", "-q", "origin")
    git(site, "checkout", "-q", "-B", "main", "origin/main")
    assert (site / AHEAD).is_file()
    mended = update(number=3)
    found = take(site, repo, issue, approve=mended)
    assert found.go
    assert AHEAD not in files(origin, BRANCH)
    assert "backend/migrations/fixture-notes/0002_more.py" in files(origin, BRANCH)


def test_a_blip_isnt_a_fault(taken: Callable[..., Live]) -> None:
    blip = {HOME: "didn't answer (URLError)"}
    assert taken(Host(), Pages({}, blip, {}, blip, {})).run()


def test_a_page_that_was_already_wrong_isnt_blamed_on_the_update(
    taken: Callable[..., Live],
) -> None:
    wrong = {"/about": "answered 404"}
    assert taken(Host(), Pages(wrong)).run()


@pytest.mark.parametrize("deploys", [(True, False), (True, True)])
def test_one_that_cant_be_put_back_asks_for_someone_now(
    taken: Callable[..., Live], issue: Issue, deploys: tuple[bool, bool]
) -> None:
    """The version before won't start, or starts and the pages still don't answer."""
    live = taken(Host(*deploys), Pages({}, {HOME: "answered 500"}))
    assert not live.run()
    assert issue.state == "stuck"
    assert "needs someone now" in issue.says
    assert f"mechframe-{live.commit[:12]}" in issue.says  # the database's copy, by its name


def test_the_sites_own_main_goes_live_with_no_update_in_it(
    site: Path, origin: Path, issue: Issue
) -> None:
    host = Host()
    head = git(site, "rev-parse", "HEAD")
    live = Live(site, issue, host, Pages(), commit=head, own=True, sleep=lambda _: None)
    assert live.run()
    assert host.did == ["copy", "the first", "tidy"]
    assert (on(origin), issue.note, issue.closed) == (head, None, [])


def test_the_sites_own_main_unwell_is_said_and_left(site: Path, issue: Issue) -> None:
    host = Host()
    head = git(site, "rev-parse", "HEAD")
    pages = Pages({}, {HOME: "answered 500"})
    live = Live(site, issue, host, pages, commit=head, own=True, sleep=lambda _: None)
    with pytest.raises(Stop, match=r"isn't well\. The home page answered 500"):
        live.run()
    assert host.did == ["copy", "the first"]


def test_a_site_thats_down_may_be_put_right_by_its_own_change(site: Path, issue: Issue) -> None:
    """Its password wall included, which is down with it: it's tried again once it's live."""

    class Down(Pages):
        entered = 0

        def enter(self) -> None:
            self.entered += 1
            if self.entered == 1:
                raise WallError("The site's password wall answered 0.")

    head = git(site, "rev-parse", "HEAD")
    host, pages = Host(), Down({})
    assert Live(site, issue, host, pages, commit=head, own=True, sleep=lambda _: None).run()
    assert (host.did, pages.entered) == (["copy", "the first", "tidy"], 2)


def test_its_own_change_that_leaves_it_down_is_said(site: Path, issue: Issue) -> None:
    """Down before too, so nothing new broke, but it isn't well."""
    head = git(site, "rev-parse", "HEAD")
    pages = Pages({HOME: "answered 500"})
    live = Live(site, issue, Host(), pages, commit=head, own=True, sleep=lambda _: None)
    with pytest.raises(Stop, match="The home page answered 500"):
        live.run()


def test_checks_that_fail_are_told(issue: Issue, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-site")
    monkeypatch.setenv("GITHUB_RUN_ID", "12")
    tell(issue, mechframe="a" * 40)
    assert issue.state == "checks"
    assert "https://github.com/someone/their-site/actions/runs/12" in issue.says


def test_a_site_in_a_folder_of_its_repository(
    made: Path, repo: Path, origin: Path, issue: Issue, update: Callable[..., str]
) -> None:
    top = made.parent / "repository"
    top.mkdir()
    made.rename(top / "app")
    site = top / "app"
    git(top, "init", "-q", "-b", "main")
    git(top, "config", "core.autocrlf", "false")
    git(top, "remote", "add", "origin", str(origin))
    commit(top, "the site and more")
    git(top, "push", "-q", "origin", "main")
    write(repo / "templates/site/.github/workflows/ci.yml", "name: CI\n")
    update()
    found = take(site, repo, issue)
    assert found.go  # app/.github isn't where GitHub reads workflows
    host = Host()
    live = Live(site, issue, host, Pages(), commit=found.commit, sleep=lambda _: None)
    assert live.run()
    assert host.did == ["copy", "router = 2", "tidy"]
    assert on(origin) == found.commit


# --- the host ---------------------------------------------------------------------------------


@pytest.fixture
def railway(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Path]:
    """A `railway` on the PATH that writes down what it was asked, and answers with `body`."""

    def make(body: str) -> Path:
        folder, asked = tmp_path / "bin", tmp_path / "asked"
        write(
            folder / "railway", f'#!/bin/sh\necho "$(basename "$PWD"): $*" >> "{asked}"\n{body}\n'
        )
        (folder / "railway").chmod(0o755)
        monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
        return asked

    return make


needs_sh = pytest.mark.skipif(
    os.name == "nt", reason="the stand-in for Railway's CLI is a shell script"
)


@needs_sh
def test_a_copy_is_waited_for_until_the_host_lists_it(railway: Callable[..., Path]) -> None:
    asked = railway(
        'case "$4" in list) if [ "$(grep -c list "$(dirname "$0")/../asked")" -ge 3 ]; '
        """then echo '{"backups": [{"id": "1", "name": "mechframe-abc"}]}'; else echo '[]'; fi;; esac"""
    )
    waited: list[float] = []
    site_update.Railway("web", "postgres", sleep=waited.append).copy("mechframe-abc")
    lines = [each.split(": ", 1)[1] for each in asked.read_text("utf-8").splitlines()]
    assert lines[0] == (
        "postgres pitr backup create --name mechframe-abc --service postgres --json"
    )
    assert lines[1:] == ["postgres pitr backup list --service postgres --json"] * 3
    assert waited == [10, 10]


@needs_sh
@pytest.mark.parametrize(
    ("body", "says"),
    [
        ("echo 'Not allowed' >&2; exit 1", "copy the database: Not allowed$"),
        # Asked for JSON, Railway's CLI says what went wrong in JSON too, where the answer goes.
        (
            """echo '{"code":"X","error":"Not allowed.","hint":"Ask the owner."}'; exit 1""",
            r"copy the database: Not allowed\. Ask the owner\.$",
        ),
        ("""echo '{"error":"Not allowed.","hint":null}'; exit 1""", r"database: Not allowed\.$"),
        ("echo 'Not JSON'; exit 1", "copy the database: Not JSON$"),
        ("exit 3", "copy the database: it stopped with 3 and gave no reason"),
        ("echo '[]'", "never listed one"),
    ],
)
def test_a_copy_that_isnt_made_stops_it(railway: Callable[..., Path], body: str, says: str) -> None:
    railway(body)
    with pytest.raises(Stop, match=says):
        site_update.Railway("web", "postgres", sleep=lambda _: None).copy("mechframe-abc")


@needs_sh
@pytest.mark.parametrize(("code", "up"), [(0, True), (1, False)])
def test_a_deploy_is_of_the_folder_and_says_whether_it_started(
    railway: Callable[..., Path], tmp_path: Path, code: int, up: bool
) -> None:
    asked = railway(f"exit {code}")
    folder = tmp_path / "app"
    folder.mkdir()
    assert site_update.Railway("web", "postgres").up(folder) is up
    assert asked.read_text("utf-8") == "app: up --service web --ci\n"


@needs_sh
def test_a_host_that_never_answers_stops_it(
    railway: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    railway("sleep 5")
    monkeypatch.setattr(site_update, "ANSWER", 0.2)
    with pytest.raises(Stop, match="didn't answer"):
        site_update.Railway("web", "postgres", sleep=lambda _: None).copy("mechframe-abc")


def listed(*names: str) -> str:
    """Copies as Railway's CLI lists them, the first made first, in no order of its own."""
    copies = [
        {"id": f"id-{at}", "name": name, "createdAt": f"2026-12-{at + 1:02d}T09:20:00.{at}Z"}
        for at, name in enumerate(names)
    ]
    return json.dumps(copies[::2] + copies[1::2])


@needs_sh
def test_the_jobs_own_older_copies_go_and_no_other(railway: Callable[..., Path]) -> None:
    mine = [f"mechframe-{number:012x}" for number in range(site_update.KEEP + 2)]
    others = ["Daily", "mechframe-try", "mechframe-0123456789abc", "before mechframe-0123456789ab"]
    answer = listed(mine[0], *others, *mine[1:])
    asked = railway(f"case \"$4\" in list) echo '{answer}';; esac")
    site_update.Railway("web", "postgres").tidy()
    lines = [each.split(": ", 1)[1] for each in asked.read_text("utf-8").splitlines()]
    assert lines == [
        "postgres pitr backup list --service postgres --json",
        "postgres pitr backup delete id-0 id-5 --yes --service postgres --json",
    ]


@needs_sh
@pytest.mark.parametrize(
    "body",
    [
        f"case \"$4\" in list) echo '{listed(*[f'mechframe-{n:012x}' for n in range(site_update.KEEP)])}';; esac",
        "echo '{}'",
        "echo 'not JSON'",
    ],
    ids=["few enough", "another shape", "no JSON"],
)
def test_nothing_goes_while_there_are_few_or_the_list_cant_be_read(
    railway: Callable[..., Path], body: str
) -> None:
    asked = railway(body)
    site_update.Railway("web", "postgres").tidy()
    assert "delete" not in asked.read_text("utf-8")


@needs_sh
def test_a_copy_that_cant_go_stops_nothing(
    railway: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    railway("""echo '{"error":"Not allowed.","hint":null}'; exit 1""")
    site_update.Railway("web", "postgres").tidy()
    assert "older copies of the database are still there" in (said := capsys.readouterr().out)
    assert "wouldn't list the copies of the database: Not allowed." in said


def test_a_copys_name_is_matched_whole() -> None:
    listed = json.dumps([{"node": {"id": "1", "name": "mechframe-abc"}}])
    assert site_update._names(listed, "mechframe-abc")
    assert not site_update._names(listed, "mechframe-ab")
    assert not site_update._names("not JSON", "mechframe-abc")


# --- the command ------------------------------------------------------------------------------


def test_the_command_answers_the_jobs_after_it(
    site: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output, summary = tmp_path / "output", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert site_update.main(["take", "--site", str(site), "--approve=", "--own"]) == 0
    head, ours = git(site, "rev-parse", "HEAD"), git(site_update.ROOT, "rev-parse", "HEAD")
    assert output.read_text("utf-8") == f"go=true\ncommit={head}\nmechframe={ours}\n"
    assert summary.read_text("utf-8") == "What's on main goes to the site's checks.\n"


@pytest.mark.parametrize("url", ["", "http://example.com"])
def test_the_command_wants_the_sites_address(
    site: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    """A password goes to it, so https alone."""
    monkeypatch.setenv("SITE_URL", url)
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-site")
    monkeypatch.setenv("GITHUB_TOKEN", "not-a-token")
    head = git(site, "rev-parse", "HEAD")
    assert site_update.main(["live", "--site", str(site), "--commit", head, "--own"]) == 1
    assert "SITE_URL" in capsys.readouterr().out
