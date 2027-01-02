"""backups' settings and answers (`dev plans/contracts/backups.md` §2,
decision 0127). No answer holds a key, an address or a file's name: whoever
sees the page learns whether the copies work, and nothing of what's in them."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kernel import Answer, Id, When

State = Literal["running", "done", "failed"]
TestState = Literal["running", "passed", "failed", "unable"]
Kept = Literal["daily", "weekly", "monthly", "recent"]


class Settings(BaseModel):
    """What stays, and how big a copy the weekly test takes on."""

    model_config = ConfigDict(extra="forbid")

    daily: int = Field(default=7, ge=1, le=60)
    weekly: int = Field(default=4, ge=0, le=52)
    monthly: int = Field(default=3, ge=0, le=60)
    #: Days a file's copy stays once the site replaced or deleted the file.
    files_days: int = Field(default=30, ge=1, le=365)
    #: The largest database a test restores, in MB of disk.
    test_max_mb: int = Field(default=2048, ge=1, le=1_000_000)


class CopyView(Answer):
    id: Id
    started_at: When
    finished_at: When | None
    state: State
    #: Why it failed.
    reason: str | None
    #: The size of the database's copy.
    bytes: int | None
    tested_at: When | None
    test_state: TestState | None
    test_reason: str | None
    #: When every file the site had was in the store too.
    files_at: When | None
    #: Why some of them aren't.
    files_reason: str | None
    #: What it's kept as. Empty for one that failed, or goes on the next clearing.
    kept: list[Kept]


class Copies(Answer):
    items: list[CopyView]
    next_cursor: str | None


class Status(Answer):
    """The line at the top of the page, and what it's made from."""

    state: Literal["working", "failing", "not_tested", "not_set_up"]
    #: Failing: since when, and why in plain words.
    since: When | None
    why: str | None
    #: The newest copy that worked, and the newest test that said yes or no.
    last_copy: CopyView | None
    last_test: CopyView | None
    #: One is being made, or tested, now.
    copying: bool
    testing: bool
    #: The site's files that have a copy, and their size.
    files: int
    files_bytes: int
    #: The next copy, by the clock.
    next_at: When
    #: The variables still to set, by name, and what's wrong with the ones that are.
    missing: list[str]
    problems: list[str]
    #: A test copy of a live site (decision 0168), which makes no backups.
    test_copy: bool
    #: The copies sit at the storage address the site's own files are at.
    same_address: bool


class Begun(Answer):
    """A copy being made or tested."""

    id: Id
