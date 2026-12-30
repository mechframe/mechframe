"""A site's own update from MechFrame, a step at a time (`dev plans/contracts/site-updates.md`,
part 4; SPEC.md sections 10 and 12; decision 0131).

    python -m tools.site_update take --site ../site               # tonight's update, if it may go
    python -m tools.site_update take --site ../site --approve C   # the one its owner said yes to
    python -m tools.site_update live --site ../site --commit S    # what passed the checks, live
    python -m tools.site_update tell --mechframe C                # it didn't pass them

A site's `.github/workflows/update.yml` runs these from a clone of MechFrame. They're here
and not in the site so a fault in them is mended once, for every site.

**take** runs `mechframe upgrade all` and commits what it wrote to the branch `mechframe/update`,
never to the site's `main`. A document both the site and MechFrame changed stays the site's
(decision 0133). It goes no further when there's nothing a visitor would get, when a file has to
be merged by hand, or when the update is held (`mechframe.updates`): then the
site's one issue says why, and what its owner does to say yes. A yes names the commit it's for.

**live** is given only what passed every check the site has. In order: the site's `main` hasn't
moved; its pages answer; its database is copied; it's deployed, where a migration or a health
check that fails leaves the version before it serving; and its pages are read for `WATCH`
seconds. Well, the commit goes to `main`. If pages that answered before don't now, the version
before is deployed again. That version meets a database that's ahead of it, so
`backend/migrations/ahead.json` names the migrations it may find there (`kernel.migrate`).

`--own` puts what's on `main` live, with no update in it: a site's own change, asked for by hand.
Nothing goes back then, since nothing says which version was there before.

Only `live` holds the host's token, and it runs none of the site's code: the host builds that.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))

from mechframe import gitref, updates  # noqa: E402 (the CLI's own reading)
from tools import site_pages  # noqa: E402
from tools.release import HOURS  # noqa: E402
from tools.site_issue import GitHub, Issues, Note  # noqa: E402

if TYPE_CHECKING:
    from mechframe.upgrade import Outcome

BRANCH = "mechframe/update"
MAIN = "main"
AHEAD = f"{updates.MIGRATIONS}ahead.json"
LOCK = "mechframe.lock.json"
WORKFLOWS = ".github/workflows/"
#: How long a site's pages are read once it's live, and how often.
WATCH, EVERY = 300, 30
#: A page that fails this many looks in a row is down, and not a blip.
TWICE = 2
#: How long the host has to list a copy it was asked for.
COPY = 600
#: How long the host's CLI has to answer about the database.
ANSWER = 120
#: How many of its own copies a site keeps: the host never lets one go by itself.
KEEP = 5
#: The name of a copy this made, and of no other: a person's, the host's nightly ones.
COPY_NAME = re.compile(r"mechframe-[0-9a-f]{12}")
#: Why an update waits after one that went wrong, until its owner says yes to one.
PUT_BACK = "The update before this one was put back after it went live."
#: The branch of MechFrame a test site takes from, and no other site: nothing there is real.
NEWEST = "main"
#: What a test site runs with nobody asked, so an owner is asked once, on their own site.
TRIED = frozenset({"design", "money"})
BOT = ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")


class Stop(Exception):
    """It can't go on; the message says why, in a site owner's words."""


def git(folder: Path, *args: str) -> str:
    """A Git command's output in `folder`, but for the line's end. The start is kept: a status
    line opens with a space. Raises Stop with what Git said."""
    ran = subprocess.run(  # noqa: S603  (Git itself, on the site's own repository)
        ["git", "-C", str(folder), *args],  # noqa: S607
        capture_output=True,
        encoding="utf-8",
    )
    if ran.returncode != 0:
        raise Stop(f"git {args[0]} failed: {ran.stderr.strip() or ran.stdout.strip()}")
    return ran.stdout.rstrip()


def _commit(folder: Path, message: str) -> str:
    name, mail = BOT
    git(folder, "add", "-A")
    git(folder, "-c", f"user.name={name}", "-c", f"user.email={mail}", "commit", "-qm", message)
    return git(folder, "rev-parse", "HEAD")


def _top(site: Path) -> Path:
    return Path(git(site, "rev-parse", "--show-toplevel"))


def _inside(site: Path) -> str:
    """Where the site is in its repository: empty at its top, else `app/`."""
    return git(site, "rev-parse", "--show-prefix")


@contextmanager
def _at(site: Path, commit: str) -> Iterator[Path]:
    """The site's folder as it is at `commit`, in a worktree of its own."""
    inside = _inside(site)
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder) / "site"
        git(site, "worktree", "add", "-q", "--detach", str(tree), commit)
        try:
            yield tree / inside
        finally:
            git(site, "worktree", "remove", "--force", str(tree))


# --- taking it ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Taken:
    """What `take` came to. `go` is whether the site's checks should run."""

    go: bool
    says: str
    commit: str = ""
    mechframe: str = ""


def _changed(site: Path) -> list[str]:
    """What the update wrote, by its path in the repository, but for what no visitor and no
    check would meet: the lock and the documents."""
    listed = git(site, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
    paths = [each[3:] for each in listed.split("\0") if each]
    return [each for each in paths if not each.endswith((".md", LOCK))]


def revisions(site: Path) -> set[str]:
    """Every migration in the site's folder."""
    found = set()
    for path in sorted((site / updates.MIGRATIONS).rglob("*.py")):
        step = updates.migration(path.relative_to(site).as_posix(), path.read_bytes())
        if step is not None:
            found.add(step.revision)
    return found


def _ahead(site: Path) -> set[str]:
    path = site / AHEAD
    return set(json.loads(path.read_text("utf-8"))["revisions"]) if path.is_file() else set()


def _bullets(lines: Sequence[str]) -> str:
    return "\n".join(f"- {each}" for each in lines)


def _run_link() -> str:
    run = os.environ.get("GITHUB_RUN_ID")
    if not run:
        return ""
    return f"{_repository_link()}/actions/runs/{run}"


def _repository_link() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    return f"{server}/{os.environ.get('GITHUB_REPOSITORY', '')}"


def _how_to_say_yes(commit: str) -> str:
    page = f"{_repository_link()}/actions/workflows/update.yml"
    return (
        f"**To say yes,** open [the update's page]({page}), press *Run workflow*, and paste this "
        f"into *approve*:\n\n```\n{commit}\n```\n\nIt runs the site's checks, copies the database, "
        "puts the update live and reads the site's pages after. Until then the site stays as it is."
    )


def _having_its_day(site: Path) -> bool:
    """Whether a test site took its last update too lately to take another by the clock.
    GitHub starts a schedule hours late, so two could land in one day, and `released` moves
    only to what the test site has run for HOURS."""
    took = git(site, "log", "-1", "--format=%ct", "--", LOCK)
    return bool(took) and time.time() - int(took) < HOURS * 3600


def take(
    site: Path, root: Path, issues: Issues, *, approve: str = "", tries: bool = False
) -> Taken:
    """Bring the site to `root`'s commit, or to `approve`, on a branch of its own. One that
    `tries` is a test site: a change to the design or money goes on it with nobody asked."""
    from mechframe import upgrade  # it needs jsonschema, and `live` has nothing installed

    tip = gitref.commit_of(root, "HEAD")
    if tip is None:
        raise Stop(f"{root} isn't a clone of MechFrame.")
    if approve:
        named = gitref.commit_of(root, approve)
        if named is None or not (named == tip or gitref.is_ancestor(root, named, tip)):
            raise Stop(f"{approve} isn't a commit of MechFrame's that this site follows.")
        tip = named
    note = issues.open()
    if note is not None and not approve:
        if note.state == "stuck":
            return Taken(False, "The site needs a look first: its issue says why.")
        if note.commit == tip and note.state in ("checks", "deploy", "unwell"):
            return Taken(
                False, "This update was tried already: the site's issue says what happened."
            )

    papers: list[str] = []
    try:
        outcome = upgrade.run(site, (upgrade.ALL,), root=root, ref=tip)
        # A document both changed is no reason to leave a site behind: it keeps its own.
        papers = [each.path for each in outcome.conflicts if each.path.endswith(".md")]
        if papers:
            outcome = upgrade.run(site, (upgrade.ALL,), root=root, ref=tip, merged=papers)
    except upgrade.Ahead as ahead:
        return Taken(False, str(ahead))
    except upgrade.Refused as refused:
        return _by_hand(issues, tip, "", [str(refused)])

    kept = (
        "\n\n**Kept as this site has it,** though MechFrame's copy changed too: "
        f"{updates.listed(papers)}."
        if papers
        else ""
    )
    what = _what(outcome) + kept
    changed = _changed(site)
    if not outcome.conflicts and not changed:
        if note is not None:
            issues.close("MechFrame has nothing new for this site any more.")
        return Taken(False, "MechFrame has nothing new for this site.")

    held = outcome.held
    by_hand = [each.says for each in held if each.why in ("conflict", "migration")]
    if any(each.startswith(WORKFLOWS) for each in changed):
        by_hand.append(
            "It changes the site's own GitHub checks, and GitHub doesn't let a workflow change those."
        )
    if by_hand:
        return _by_hand(issues, tip, what, by_hand)
    if not approve:
        goes = [
            updates.touched(each)
            for each in outcome.updates
            if tries and each.touches and TRIED.issuperset(each.touches)
        ]
        why = [each.says for each in held if each not in goes]
        if note is not None and (note.state == "unwell" or PUT_BACK in note.why):
            why.append(PUT_BACK)
        if why:
            issues.say(
                Note(
                    "held",
                    tip,
                    "MechFrame has an update for this site. It's waiting for your yes, and the "
                    f"site is running as it was.\n\n**Why it waits**\n\n{_bullets(why)}\n\n"
                    f"{_what(outcome, said=why)}{kept}\n\n{_how_to_say_yes(tip)}",
                    tuple(why),
                )
            )
            return Taken(False, "It waits for the site's owner: its issue says why.")

    # Back on a version that knows them all, the site no longer has to be told.
    if (site / AHEAD).is_file() and _ahead(site) <= revisions(site):
        (site / AHEAD).unlink()
    commit = _commit(_top(site), f"chore: MechFrame {tip[:7]}\n\n{what}")
    git(site, "push", "-q", "--force", "origin", f"{commit}:refs/heads/{BRANCH}")
    return Taken(True, f"MechFrame {tip[:7]} goes to the site's checks.", commit, tip)


def _what(outcome: Outcome, *, said: Sequence[str] = ()) -> str:
    """What the update brings, for the site's owner, but for what's `said` as a reason it
    waits: that isn't said a second time."""
    was, now = outcome.from_version, outcome.to_version
    parts = [f"the kernel {was} to {now}" if was != now else f"small changes to the kernel ({now})"]
    parts += [
        f"{each.id} {each.was} to {each.now}" for each in outcome.modules if each.was != each.now
    ]
    says = [each.says for each in outcome.updates if updates.touched(each).says not in said]
    entries = f"\n\n{_bullets(says)}" if says else ""
    return f"**What's in it:** {updates.listed(parts)}.{entries}"


def _by_hand(issues: Issues, tip: str, what: str, why: Sequence[str]) -> Taken:
    issues.say(
        Note(
            "hand",
            tip,
            "MechFrame has an update for this site that can't be taken by itself, so whoever "
            "looks after the site's code has to take it (`mechframe upgrade all`). The site is "
            f"running as it was.\n\n**Why**\n\n{_bullets(why)}\n\n{what}",
            tuple(why),
        )
    )
    return Taken(False, "It has to be taken by hand: the site's issue says why.")


# --- putting it live ----------------------------------------------------------------------------


class Host(Protocol):
    def copy(self, name: str) -> None: ...
    def tidy(self) -> None: ...
    def up(self, folder: Path) -> bool: ...


class Reader(Protocol):
    def enter(self) -> None: ...
    def look(self) -> dict[str, str]: ...


class Railway:
    """Railway through its own CLI, which reads the project's token from RAILWAY_TOKEN."""

    def __init__(
        self, service: str, database: str, *, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self.service, self.database, self._sleep = service, database, sleep

    def _backups(self, *args: str) -> str:
        command = ["railway", "postgres", "pitr", "backup", *args]
        try:
            ran = subprocess.run(  # noqa: S603  (Railway's own CLI, a fixed command)
                [*command, "--service", self.database, "--json"],
                capture_output=True,
                encoding="utf-8",
                timeout=ANSWER,
            )
        except subprocess.TimeoutExpired:
            raise Stop("The host didn't answer when it was asked about the database.") from None
        if ran.returncode != 0:
            asked = {"list": "list the copies of", "delete": "delete a copy of"}.get(
                args[0], "copy"
            )
            raise Stop(f"The host wouldn't {asked} the database: {_refusal(ran)}")
        return ran.stdout

    def copy(self, name: str) -> None:
        """Copies the database, and waits until the host lists the copy."""
        self._backups("create", "--name", name)
        for _ in range(COPY // 10):
            if _names(self._backups("list"), name):
                return
            self._sleep(10)
        raise Stop("The host was asked for a copy of the database and never listed one.")

    def tidy(self) -> None:
        """Lets go of the copies made here but for the newest KEEP. The site is live and well
        by now, so one that can't go is said and stops nothing."""
        try:
            older = _older(self._backups("list"))
            if older:
                self._backups("delete", *older, "--yes")
        except Stop as stopped:
            print(f"The older copies of the database are still there. {stopped}")

    def up(self, folder: Path) -> bool:
        """Deploys `folder` and waits. False when it failed to build, migrate or answer its
        health check, which leaves the version before it serving."""
        ran = subprocess.run(  # noqa: S603  (Railway's own CLI, a fixed command)
            ["railway", "up", "--service", self.service, "--ci"], cwd=folder  # noqa: S607
        )
        return ran.returncode == 0


def _refusal(ran: subprocess.CompletedProcess[str]) -> str:
    """Why Railway's CLI stopped. Asked for JSON, it says so in JSON where its answer
    would be, and leaves stderr empty."""
    said = ran.stdout.strip()
    try:
        answer = json.loads(said)
    except ValueError:
        answer = None
    if isinstance(answer, dict) and answer.get("error"):
        said = " ".join(str(answer[key]) for key in ("error", "hint") if answer.get(key))
    whole = "\n".join(each for each in (said, ran.stderr.strip()) if each)
    return whole[-500:] or f"it stopped with {ran.returncode} and gave no reason."


def _names(listed: str, name: str) -> bool:
    """Whether any object in `listed`, JSON of whatever shape, has `name` as its name."""

    def within(value: Any) -> bool:
        if isinstance(value, dict):
            return value.get("name") == name or any(within(each) for each in value.values())
        return isinstance(value, list) and any(within(each) for each in value)

    try:
        return within(json.loads(listed))
    except ValueError:
        return False


def _older(listed: str) -> list[str]:
    """The ids of the copies made here past the newest KEEP, the oldest first."""
    try:
        copies = json.loads(listed)
    except ValueError:
        return []
    if not isinstance(copies, list):
        return []
    made = sorted(
        (str(each["createdAt"]), str(each["id"]))
        for each in copies
        if isinstance(each, dict)
        and {"id", "createdAt"} <= each.keys()
        and COPY_NAME.fullmatch(str(each.get("name")))
    )
    return [ident for _, ident in made[:-KEEP]]


class Live:
    """One deploy: the site at `commit`, over the version that's there."""

    def __init__(
        self,
        site: Path,
        issues: Issues,
        host: Host,
        pages: Reader,
        *,
        commit: str,
        mechframe: str = "",
        own: bool = False,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.site, self.issues, self.host, self.pages = site, issues, host, pages
        self.commit, self.mechframe, self.own, self.sleep = commit, mechframe, own, sleep
        #: the site's main, which the update's commit is made on
        self.previous = commit if own else git(site, "rev-parse", f"{commit}^")

    def _say(self, state: str, says: str, why: Sequence[str] = ()) -> None:
        link = _run_link()
        reasons = f"\n\n{_bullets(why)}" if why else ""
        shown = f"\n\n[What the run did]({link})" if link else ""
        self.issues.say(Note(state, self.mechframe, f"{says}{reasons}{shown}", tuple(why)))

    def _failed(self, says: str, why: Sequence[str] = ()) -> bool:
        """It never served: the version before it still does."""
        if self.own:
            raise Stop(" ".join([says, *why]))
        self._say(
            "deploy",
            f"{says} The site is running as it was. The next update from MechFrame is tried by "
            "itself.",
            why,
        )
        return False

    def _main(self) -> str:
        git(self.site, "fetch", "-q", "origin", MAIN)
        return git(self.site, "rev-parse", "FETCH_HEAD")

    def _push(self, commit: str) -> bool:
        try:
            git(self.site, "push", "-q", "origin", f"{commit}:refs/heads/{MAIN}")
        except Stop as refused:
            print(refused)
            return False
        return True

    def run(self) -> bool:
        """Whether it's live and well."""
        if self._main() != self.previous:
            raise Stop(
                "The site's main moved while its checks ran, so nothing went live. Run it again."
            )
        first = (site_pages.HEALTH, site_pages.HOME)
        if self.own:
            # A site's own change may be what puts it right, so it may be down now.
            entered, before = self._look_first()
            before = {**before, **dict.fromkeys(first, "")}
        else:
            self.pages.enter()
            entered, before = True, self.pages.look()
        ill = {path: before[path] for path in first if before[path]}
        if ill:
            return self._failed(
                "The site wasn't well before the update, so it wasn't taken.",
                list(site_pages.said(ill)),
            )
        try:
            self.host.copy(f"mechframe-{self.commit[:12]}")
        except Stop as stopped:
            return self._failed(
                "There was no copy of the database, so nothing went live.", [str(stopped)]
            )
        with _at(self.site, self.commit) as folder:
            news = revisions(folder)
            up = self.host.up(folder)
        if not up:
            # Its migrations may have run before it failed.
            self._remember(news)
            return self._failed("The host couldn't start it, so it never went live.")
        if not entered:
            self.pages.enter()
        wrong = self._watch(before)
        if not wrong:
            return self._well()
        if self.own:
            raise Stop(" ".join(["It's live, and it isn't well.", *site_pages.said(wrong)]))
        return self._back(before, wrong, news)

    def _look_first(self) -> tuple[bool, dict[str, str]]:
        """Whether the site let this in, and what's wrong with it now."""
        try:
            self.pages.enter()
        except site_pages.WallError:
            return False, {}
        return True, self.pages.look()

    def _watch(self, before: dict[str, str]) -> dict[str, str]:
        """The pages that stopped answering, or none after WATCH seconds."""
        failed: dict[str, int] = {}
        for at in range(WATCH // EVERY + 1):
            if at:
                self.sleep(EVERY)
            wrong = site_pages.broke(before, self.pages.look())
            failed = {path: failed.get(path, 0) + 1 for path in wrong}
            down = {path: why for path, why in wrong.items() if failed[path] >= TWICE}
            if down:
                return down
        return {}

    def _well(self) -> bool:
        if self.own:
            self.host.tidy()
            return True
        if not self._push(self.commit):
            self._say(
                "stuck",
                "The update is live and well, but the site's `main` moved meanwhile, so it doesn't "
                f"have it. Merge the branch `{BRANCH}` into `main` before anything else goes live, "
                "then close this issue: the nightly updates wait until it's closed.",
            )
            return False
        self.issues.close(f"MechFrame {self.mechframe[:7]} is live, and the site's pages answer.")
        self.host.tidy()
        return True

    def _remember(self, news: set[str]) -> str:
        """The version before, with a file that names the migrations the database may be ahead
        by, on the site's main too: whatever goes live from there next meets the same database."""
        with _at(self.site, self.previous) as folder:
            known = _ahead(folder)
            if news <= revisions(folder) | known:
                return self.previous
            named = {"mechframe": self.mechframe, "revisions": sorted(news | known)}
            path = folder / AHEAD
            path.write_text(json.dumps(named, indent=2) + "\n", "utf-8", newline="\n")
            commit = _commit(
                _top(folder),
                f"chore: the database may be ahead, by MechFrame {self.mechframe[:7]}\n\n"
                "The update was put back, and its migrations stay (decision 0131).",
            )
        self._push(commit)
        return commit

    def _back(self, before: dict[str, str], wrong: dict[str, str], news: set[str]) -> bool:
        why = list(site_pages.said(wrong))
        commit = self._remember(news)
        with _at(self.site, commit) as folder:
            well = self.host.up(folder)
        if not well or self._watch(before):
            self._say(
                "stuck",
                "An update from MechFrame went live, pages stopped answering, and putting the "
                "version before it back didn't work. **The site needs someone now.** Nothing in "
                "the database was lost: there's a copy from just before the update, named "
                f"`mechframe-{self.commit[:12]}`. Close this issue once the site is well: the "
                "nightly updates wait until it's closed.\n\n**What stopped answering**",
                why,
            )
            return False
        self._say(
            "unwell",
            "An update from MechFrame went live, pages stopped answering, and the version before "
            "it was put back. The site is running as it was, with everything people did in "
            "between. The next update waits for your yes.\n\n**What stopped answering**",
            why,
        )
        return False


def tell(issues: Issues, *, mechframe: str) -> None:
    """The site's own checks failed on the update, so nothing went live."""
    link = _run_link()
    shown = f" [Which one, and why]({link})." if link else ""
    issues.say(
        Note(
            "checks",
            mechframe,
            f"MechFrame has an update that this site's own checks fail on.{shown} Nothing went "
            "live, and the site is running as it was. The next update from MechFrame is tried by "
            "itself.",
        )
    )


# --- the command --------------------------------------------------------------------------------


def _answer(**values: str) -> None:
    """The step's outputs, for the jobs after it."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as output:
            output.writelines(f"{name}={value}\n" for name, value in values.items())


def _summary(says: str) -> None:
    print(says)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as summary:
            summary.write(says + "\n")


def _pages() -> site_pages.Pages:
    url = os.environ.get("SITE_URL", "")
    if not url.startswith("https://"):
        raise Stop(
            "The repository's variable SITE_URL has to be the site's address, https and all."
        )
    return site_pages.Pages(
        url, wall=os.environ.get("WALL_PATH", ""), password=os.environ.get("WALL_PASSWORD", "")
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m tools.site_update", description="A site's own update from MechFrame"
    )
    verbs = parser.add_subparsers(dest="verb", required=True)
    for name in ("take", "live", "tell"):
        verb = verbs.add_parser(name)
        if name != "tell":
            verb.add_argument("--site", type=Path, required=True, metavar="DIR")
            verb.add_argument("--own", action="store_true", help="what's on main, with no update")
        if name == "take":
            verb.add_argument("--approve", default="", metavar="COMMIT")
        else:
            verb.add_argument("--mechframe", default="", metavar="COMMIT")
        if name == "live":
            verb.add_argument("--commit", required=True)
    args = parser.parse_args(argv)
    try:
        if args.verb == "tell":
            tell(GitHub.here(), mechframe=args.mechframe)
            return 0
        site: Path = args.site.resolve()
        if args.verb == "take":
            tries = os.environ.get("FOLLOWS") == NEWEST
            if args.own:
                # Checked against the MechFrame this runs from, as an update is.
                taken = Taken(
                    True,
                    "What's on main goes to the site's checks.",
                    commit=git(site, "rev-parse", "HEAD"),
                    mechframe=git(ROOT, "rev-parse", "HEAD"),
                )
            elif (
                tries
                and os.environ.get("GITHUB_EVENT_NAME") == "schedule"
                and _having_its_day(site)
            ):
                taken = Taken(False, "The test site runs each version a day before the next.")
            else:
                approve = args.approve.strip()
                taken = take(site, ROOT, GitHub.here(), approve=approve, tries=tries)
            _summary(taken.says)
            _answer(go=str(taken.go).lower(), commit=taken.commit, mechframe=taken.mechframe)
            return 0
        host = Railway(
            os.environ.get("RAILWAY_SERVICE") or "web",
            os.environ.get("RAILWAY_DATABASE") or "postgres",
        )
        live = Live(
            site,
            GitHub.here(),
            host,
            _pages(),
            commit=args.commit,
            mechframe=args.mechframe,
            own=args.own,
        )
        well = live.run()
        _summary(
            "It's live, and the site's pages answer." if well else "The site's issue says why."
        )
        return 0 if well else 1
    except (Stop, site_pages.WallError) as stopped:
        _summary(str(stopped))
        return 1


if __name__ == "__main__":
    sys.exit(main())
