"""The one issue a site keeps about its updates (`tools/site_issue.py`; decision 0131)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from tools.site_issue import LABEL, TITLES, GitHub, Note, read

BOT = {"login": "github-actions[bot]"}


class Repository(GitHub):
    """GitHub's answers, from a list of issues."""

    def __init__(self) -> None:
        super().__init__("someone/their-site", "not-a-token")
        self.issues: list[dict[str, Any]] = []
        self.comments: list[str] = []
        self.wrote = 0

    def _call(self, method: str, path: str, data: Mapping[str, Any] | None = None) -> Any:
        if method == "GET":
            assert f"labels={LABEL}" in path
            return [each for each in self.issues if each["state"] == "open"]
        assert data is not None
        self.wrote += 1
        if path == "/issues":
            assert data["labels"] == [LABEL]
            number = len(self.issues) + 1
            self.issues.append({"number": number, "state": "open", "user": BOT, **data})
        elif path.endswith("/comments"):
            self.comments.append(data["body"])
        else:
            self.issues[int(path.rsplit("/", 1)[1]) - 1].update(data)
        return None


def held(*why: str, commit: str = "a" * 40) -> Note:
    return Note("held", commit, "It waits.", why)


def test_a_note_is_read_back_as_it_was_written() -> None:
    note = Note("held", "a" * 40, "It waits.\n\n- For a --> reason", ("One --> reason", "Two"))
    found = read({"number": 7, "body": note.body})
    assert found is not None
    assert (found.state, found.commit, found.why) == (note.state, note.commit, note.why)
    assert (found.says, found.number, found.body) == (note.says, 7, note.body)


@pytest.mark.parametrize(
    "body",
    [
        None,
        "",
        "Someone's own words",
        "<!-- mechframe-update {} -->",
        "<!-- mechframe-update {x} -->",
    ],
)
def test_an_issue_that_isnt_a_note_reads_as_none(body: str | None) -> None:
    assert read({"number": 1, "body": body}) is None


def test_theres_never_more_than_one() -> None:
    repository = Repository()
    repository.say(held("One"))
    repository.say(held("One", commit="b" * 40))
    assert len(repository.issues) == 1
    assert repository.issues[0]["title"] == TITLES["held"]
    now = repository.open()
    assert now is not None
    assert now.commit == "b" * 40
    assert repository.comments == []  # nothing new to say, so no mail


def test_a_night_with_nothing_new_writes_nothing() -> None:
    repository = Repository()
    repository.say(held("One"))
    wrote = repository.wrote
    repository.say(held("One"))
    assert repository.wrote == wrote


def test_a_new_reason_or_a_new_state_is_mailed() -> None:
    repository = Repository()
    repository.say(held("One"))
    repository.say(held("One", "Two"))
    assert repository.comments == [f"{TITLES['held']}.\n\n- Two"]
    repository.say(Note("checks", "a" * 40, "They failed."))
    assert repository.comments[1:] == [f"{TITLES['checks']}."]
    assert repository.issues[0]["title"] == TITLES["checks"]


def test_its_closed_with_a_word_and_the_next_is_a_new_one() -> None:
    repository = Repository()
    repository.say(held("One"))
    repository.close("It's live.")
    assert repository.comments == ["It's live."]
    assert repository.open() is None
    repository.close("Nothing to close.")
    assert repository.comments == ["It's live."]
    repository.say(held("One"))
    assert len(repository.issues) == 2


def test_someone_elses_issue_is_never_read_or_written() -> None:
    """Anyone who may open an issue could write the hidden line."""
    repository = Repository()
    theirs = {"number": 1, "state": "open", "user": {"login": "someone"}, "body": held("One").body}
    repository.issues.append(dict(theirs))
    assert repository.open() is None
    repository.say(held("Two"))
    assert repository.issues[0] == theirs
    assert len(repository.issues) == 2


def test_every_state_has_a_title() -> None:
    assert set(TITLES) == {"held", "hand", "checks", "deploy", "unwell", "stuck"}
