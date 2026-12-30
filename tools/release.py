"""Moves the branch `released` to what the test site has run well for a day
(`dev plans/contracts/site-updates.md`, part 5; decision 0132).

    python -m tools.release --site https://test.example   # what that site runs, if it's ready
    python -m tools.release --commit 1234abc              # by hand, for an urgent fix

Every site that updates itself takes `released` and not `main`, so a change meets one site
that holds nothing real before it meets any other. `.github/workflows/release.yml` runs this
each night, before the test site takes that day's changes.

The test site's health check says which commit it was made from and how long it has been up
(HEALTH_SHOWS_BUILD). Up for `HOURS` and well is the proof: a process that crashed or was
deployed again since starts counting afresh, and waits a night more.

The branch only ever moves forward, along `main`. A database can't go back, so neither can this.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cli"))

from mechframe import gitref  # noqa: E402 (the CLI's own reading)

BRANCH = "released"
MAIN = "origin/main"
#: How long the test site has to have run it: from its night's update to the next night.
HOURS = 20
HEALTH = "/api/kernel/health"


class Refused(Exception):
    """It can't be released; the message says why. The branch is where it was."""


class NotYet(Exception):
    """Nothing's wrong, and nothing moves tonight; the message says why."""


@dataclass(frozen=True)
class Build:
    commit: str
    hours: float


def _asked(url: str) -> Any:
    """The health check's answer. Raises Refused when the site isn't well."""
    if not url.startswith("https://"):
        raise Refused("The test site's address has to start with https://.")
    request = urllib.request.Request(  # noqa: S310  (https alone, above)
        url.rstrip("/") + HEALTH, headers={"User-Agent": "mechframe-release"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
            return json.loads(answer.read())
    except urllib.error.HTTPError as error:
        raise Refused(
            f"The test site isn't well: its health check answered {error.code}."
        ) from None
    except (OSError, ValueError) as error:
        raise Refused(f"The test site didn't answer ({type(error).__name__}).") from None


def build(answer: Any) -> Build:
    """What the test site runs, from its health check's answer."""
    if not isinstance(answer, dict) or answer.get("status") != "ok":
        raise Refused("The test site isn't well: its health check says so.")
    found = answer.get("build")
    if not isinstance(found, dict) or not isinstance(found.get("commit"), str):
        raise Refused(
            "The test site's health check doesn't say which commit it runs: HEALTH_SHOWS_BUILD "
            "has to be true there."
        )
    return Build(found["commit"], float(found["up_seconds"]) / 3600)


def ready(found: Build) -> str:
    """The commit, once the test site has run it long enough."""
    if found.hours < HOURS:
        raise NotYet(
            f"The test site has run {found.commit[:7]} for {found.hours:.0f} of {HOURS} hours."
        )
    return found.commit


def release(root: Path, named: str) -> str:
    """Moves the branch to `named` on `origin`, and says what it did."""
    commit = gitref.commit_of(root, named)
    main = gitref.commit_of(root, MAIN)
    if commit is None or main is None or not _within(root, commit, main):
        raise Refused(f"{named} isn't a commit on main.")
    was = gitref.commit_of(root, f"origin/{BRANCH}")
    if was == commit:
        raise NotYet(f"{commit[:7]} is released already.")
    if was is not None and not gitref.is_ancestor(root, was, commit):
        raise Refused(f"{commit[:7]} is older than what's released, {was[:7]}: it never goes back.")
    ran = subprocess.run(  # noqa: S603  (Git itself, a fixed command)
        ["git", "-C", str(root), "push", "origin", f"{commit}:refs/heads/{BRANCH}"],  # noqa: S607
        capture_output=True,
        encoding="utf-8",
    )
    if ran.returncode != 0:
        raise Refused(f"GitHub refused the push: {ran.stderr.strip()}")
    return f"Released {commit[:7]}" + (f", after {was[:7]}." if was else ", the first.")


def _within(root: Path, commit: str, main: str) -> bool:
    return commit == main or gitref.is_ancestor(root, commit, main)


def main(argv: Sequence[str] | None = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.release", description=__doc__)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--site", metavar="URL", help="release what this test site has run for a day")
    what.add_argument("--commit", help="release this commit of main now")
    args = parser.parse_args(argv)
    try:
        print(release(root, args.commit or ready(build(_asked(args.site)))))
    except NotYet as why:
        print(why)
    except Refused as why:
        print(why, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
