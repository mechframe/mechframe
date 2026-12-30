"""The one GitHub issue a site keeps about its updates from MechFrame
(`dev plans/contracts/site-updates.md`, part 4; decision 0131).

An update that waits for the site's owner, or that went wrong, is said in an issue in the
site's own repository, in plain words, with what to do about it. There's never more than one
open: each night's run writes over it, and leaves a comment when something new is said, since
GitHub mails its owner about a comment and not about an edit. It's closed once an update goes
live. A hidden line in it is the run's memory: what state it was left in, and for which commit.

An issue and not a pull request: merging one wouldn't put a site live, and the token a
workflow is given can't open one unless the repository's settings are changed.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

LABEL = "mechframe-update"
_MARK = re.compile(r"<!-- mechframe-update (\{.*\}) -->")

#: The states an issue is left in, and its title.
TITLES = {
    "held": "A MechFrame update is waiting for you",
    "hand": "A MechFrame update has to be taken by hand",
    "checks": "A MechFrame update didn't pass this site's checks",
    "deploy": "A MechFrame update didn't go live",
    "unwell": "A MechFrame update was put back",
    "stuck": "This site needs a look now",
}


@dataclass(frozen=True)
class Note:
    """What the issue says. `commit` is MechFrame's, the one the update came from."""

    state: str
    commit: str
    says: str
    #: the reasons, for telling whether anything new is said
    why: tuple[str, ...] = ()
    number: int | None = None

    @property
    def title(self) -> str:
        return TITLES[self.state]

    @property
    def body(self) -> str:
        mark = {"state": self.state, "commit": self.commit, "why": list(self.why)}
        # A reason may hold `--`, and `-->` would end the comment.
        held = json.dumps(mark).replace("-->", "--\\u003e")
        return f"{self.says.rstrip()}\n\n<!-- mechframe-update {held} -->\n"


def read(issue: Mapping[str, Any]) -> Note | None:
    """The note in an issue as GitHub's API gives it; None when it isn't one of these."""
    body = issue.get("body") or ""
    found = _MARK.search(body)
    if found is None:
        return None
    try:
        mark = json.loads(found.group(1))
        return Note(
            state=mark["state"],
            commit=mark["commit"],
            says=body[: found.start()].rstrip(),
            why=tuple(mark["why"]),
            number=issue["number"],
        )
    except (ValueError, KeyError, TypeError):
        return None  # Someone edited it: it's written afresh.


class Issues(Protocol):
    def open(self) -> Note | None: ...
    def say(self, note: Note) -> None: ...
    def close(self, says: str) -> None: ...


class GitHub:
    """The issue in `repository`, through GitHub's REST API with the workflow's own token."""

    def __init__(self, repository: str, token: str, api: str = "https://api.github.com") -> None:
        self._base = f"{api}/repos/{repository}"
        self._token = token

    @classmethod
    def here(cls) -> GitHub:
        """The repository whose workflow this is."""
        return cls(
            os.environ["GITHUB_REPOSITORY"],
            os.environ["GITHUB_TOKEN"],
            os.environ.get("GITHUB_API_URL", "https://api.github.com"),
        )

    def _call(self, method: str, path: str, data: Mapping[str, Any] | None = None) -> Any:
        request = urllib.request.Request(  # noqa: S310  (GitHub's own address)
            self._base + path,
            data=None if data is None else json.dumps(data).encode(),
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
            return json.loads(answer.read() or b"null")

    def _found(self) -> list[tuple[int, Note | None]]:
        issues: Sequence[Mapping[str, Any]] = self._call(
            "GET", f"/issues?labels={LABEL}&state=open&per_page=100"
        )
        # The workflow's own alone: anyone who may open an issue could write the hidden line.
        return [
            (each["number"], read(each))
            for each in issues
            if "pull_request" not in each and each["user"]["login"] == "github-actions[bot]"
        ]

    def open(self) -> Note | None:
        """The note that's open now."""
        return next((note for _, note in self._found() if note is not None), None)

    def say(self, note: Note) -> None:
        """Writes `note` over the open one, or opens it."""
        found = self._found()
        if not found:
            data = {"title": note.title, "body": note.body, "labels": [LABEL]}
            self._call("POST", "/issues", data)
            return
        number, was = found[0]
        if was is not None and (was.title, was.body) == (note.title, note.body):
            return
        self._call("PATCH", f"/issues/{number}", {"title": note.title, "body": note.body})
        news = [each for each in note.why if was is None or each not in was.why]
        if was is None or was.state != note.state or news:
            lines = "\n".join(f"- {each}" for each in news or note.why)
            said = f"{note.title}.\n\n{lines}".rstrip()
            self._call("POST", f"/issues/{number}/comments", {"body": said})

    def close(self, says: str) -> None:
        """Closes what's open, saying why. Nothing when nothing is."""
        for number, _ in self._found():
            self._call("POST", f"/issues/{number}/comments", {"body": says})
            self._call(
                "PATCH", f"/issues/{number}", {"state": "closed", "state_reason": "completed"}
            )
