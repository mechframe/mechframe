"""The copy of MechFrame `mechframe mcp` keeps (decision 0145): whole, one commit each, asked for
once an hour, and still there when GitHub isn't. GitHub is a local repository here."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from mechframe import download, gitref
from mechframe.download import Checkout, Download, Unavailable

from .conftest import write
from .test_upgrade import commit, git


@pytest.fixture
def github(tmp_path: Path) -> Path:
    """A stand-in for MechFrame on GitHub, with one commit on `main`."""
    root = tmp_path / "github"
    write(root / "kernel" / "kernel.json", "{}\n")
    write(root / "README.md", "one\n")
    git(root.parent, "init", "-q", "-b", "main", str(root))
    commit(root, "one")
    return root


def kept(tmp_path: Path, github: Path | str, **options: str) -> Download:
    return Download(tmp_path / "cache", source=str(github), **options)


def an_hour_later(source: Download) -> None:
    """As if GitHub was last asked more than an hour ago."""
    said = json.loads(source.asked.read_text("utf-8"))
    source.asked.write_text(json.dumps({**said, "when": said["when"] - 3700}), encoding="utf-8")


def test_the_first_call_downloads_it_whole_with_its_history(tmp_path: Path, github: Path) -> None:
    first = git(github, "rev-parse", "HEAD")
    write(github / "README.md", "two\n")
    head = commit(github, "two")
    copy = kept(tmp_path, github).copy()
    assert (copy.commit, copy.branch, copy.note) == (head, "main", "")
    assert (copy.root / "README.md").read_bytes() == b"two\n"
    # What an upgrade asks of it.
    assert gitref.is_repository(copy.root)
    assert gitref.commit_of(copy.root, first) == first
    assert gitref.is_ancestor(copy.root, first, head)
    assert git(copy.root, "status", "--porcelain") == ""


def test_released_is_taken_before_main_from_the_day_it_is_there(
    tmp_path: Path, github: Path
) -> None:
    source = kept(tmp_path, github)
    assert source.copy().branch == "main"
    first = git(github, "rev-parse", "HEAD")
    git(github, "branch", "released")
    write(github / "README.md", "two\n")
    commit(github, "two")
    an_hour_later(source)
    copy = source.copy()
    assert (copy.branch, copy.commit) == ("released", first)
    # Someone who asks for `main` gets it.
    assert kept(tmp_path, github, follow="main").copy().branch == "main"


def test_it_asks_once_an_hour_and_leaves_the_older_copy_as_it_is(
    tmp_path: Path, github: Path
) -> None:
    source = kept(tmp_path, github)
    old = source.copy()
    write(github / "README.md", "two\n")
    head = commit(github, "two")
    assert source.copy() == old
    assert kept(tmp_path, github).copy() == old  # another server on this computer too
    an_hour_later(source)
    new = source.copy()
    assert new.commit == head
    assert new.root != old.root
    assert (old.root / "README.md").read_bytes() == b"one\n"


def test_without_github_the_copy_there_is_is_used_and_says_so(tmp_path: Path, github: Path) -> None:
    source = kept(tmp_path, github)
    old = source.copy()
    github.rename(tmp_path / "gone")
    an_hour_later(source)
    copy = source.copy()
    assert copy.commit == old.commit
    assert "couldn't be asked for a newer MechFrame" in copy.note
    # It isn't asked again at every call.
    (tmp_path / "gone").rename(github)
    assert source.copy().note == copy.note


def test_without_github_or_a_copy_it_says_why(tmp_path: Path) -> None:
    with pytest.raises(Unavailable, match="couldn't be downloaded"):
        kept(tmp_path, tmp_path / "nowhere").copy()


def test_a_branch_git_answers_well_for_but_didnt_take_is_no_download(
    tmp_path: Path, github: Path
) -> None:
    """Git fetches from a shallow clone with a warning, exit 0 and no branch (the first trial)."""
    write(github / "README.md", "two\n")
    commit(github, "two")
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", github.as_uri(), str(shallow))
    source = kept(tmp_path, shallow)
    with pytest.raises(Unavailable, match="Git took no commit for main"):
        source.copy()
    assert not source.asked.exists()


def test_a_branch_that_was_rewritten_is_refused(tmp_path: Path, github: Path) -> None:
    write(github / "README.md", "two\n")
    commit(github, "two")
    source = kept(tmp_path, github)
    old = source.copy()
    git(github, "reset", "-q", "--hard", "HEAD~1")
    write(github / "README.md", "another two\n")
    commit(github, "another two")
    an_hour_later(source)
    copy = source.copy()
    assert copy.commit == old.commit
    assert copy.note


def test_a_download_cut_off_half_way_is_never_used(tmp_path: Path, github: Path) -> None:
    head = git(github, "rev-parse", "HEAD")
    half = tmp_path / "cache" / "at" / f"{head[:12]}.{os.getpid()}"
    write(half / "README.md", "half\n")
    copy = kept(tmp_path, github).copy()
    assert (copy.root / "README.md").read_bytes() == b"one\n"
    assert not half.exists()


def test_files_unused_for_a_month_go_and_the_ones_in_use_stay(tmp_path: Path, github: Path) -> None:
    source = kept(tmp_path, github)
    old = source.copy()
    long_ago = time.time() - download.KEEP - 60
    os.utime(old.root.with_name(f"{old.root.name}.used"), (long_ago, long_ago))
    write(github / "README.md", "two\n")
    commit(github, "two")
    an_hour_later(source)
    new = source.copy()
    assert not old.root.exists()
    assert sorted(path.name for path in new.root.parent.iterdir()) == [
        new.root.name,
        f"{new.root.name}.used",
    ]


def test_git_asks_no_one_for_a_password(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """And it answers for the folder it's given, whatever the server was started under."""
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "another"))
    git_dir = tmp_path / "here"
    monkeypatch.delenv("GIT_DIR")
    git(tmp_path, "init", "-q", str(git_dir))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "another"))
    found = download.git("rev-parse", "--show-toplevel", cwd=git_dir).strip()
    assert Path(found).resolve() == git_dir.resolve()
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "1")
    asked = "alias.prompt=!echo $GIT_TERMINAL_PROMPT"
    assert download.git("-c", asked, "prompt", cwd=git_dir).strip() == "0"


def test_without_git_it_says_where_to_get_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(download.shutil, "which", lambda name: None)
    with pytest.raises(Unavailable, match=r"https://git-scm\.com"):
        download.git("status")


@pytest.mark.parametrize(
    ("platform", "variables", "ends"),
    [
        ("win32", {"LOCALAPPDATA": "local"}, "local/mechframe"),
        ("darwin", {}, "Library/Caches/mechframe"),
        ("linux", {"XDG_CACHE_HOME": "cache"}, "cache/mechframe"),
        ("linux", {}, ".cache/mechframe"),
    ],
)
def test_it_is_kept_where_each_system_keeps_such_things(
    monkeypatch: pytest.MonkeyPatch, platform: str, variables: dict[str, str], ends: str
) -> None:
    for name in ("LOCALAPPDATA", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(download.sys, "platform", platform)
    assert download.home().as_posix().endswith(ends)


def test_a_clone_of_your_own_is_used_as_it_is(tmp_path: Path, github: Path) -> None:
    copy = Checkout(github).copy()
    assert (copy.root, copy.commit) == (github.resolve(), git(github, "rev-parse", "HEAD"))
    with pytest.raises(Unavailable, match="isn't a clone of MechFrame"):
        Checkout(tmp_path).copy()
    write(tmp_path / "zip" / "kernel" / "kernel.json", "{}\n")
    with pytest.raises(Unavailable, match="isn't a Git clone"):
        Checkout(tmp_path / "zip").copy()
