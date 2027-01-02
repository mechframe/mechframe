"""`mechframe upgrade <id>...` and `upgrade all` (`dev plans/contracts/site-updates.md`;
decision 0129): a site's modules, alone or with the kernel, taken from a Git ref by the
kernel's table (`test_upgrade.py`), and only where what the site ends up with holds together.

Each test makes a throwaway Git checkout, a site with `fixture-notes` and `fixture-pins`
(which requires it) from its first commit, then a second commit to upgrade to."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from dotenv import dotenv_values

from mechframe import check, lock, modules, registries, settings
from mechframe.__main__ import main

from .conftest import tree, write
from .test_upgrade import KERNEL_FILE, PATCHES, SITE_KERNEL_FILE, commit, git

ROUTER = "modules/fixture-notes/backend/fixture_notes/router.py"
SITE_ROUTER = "backend/modules/fixture_notes/router.py"
Upgrade = Callable[..., int]


@pytest.fixture
def repo(site_maker: Path) -> Path:
    git(site_maker, "init", "-q", "-b", "main")
    git(site_maker, "config", "core.autocrlf", "false")
    commit(site_maker, "first")
    return site_maker


@pytest.fixture
def site(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    folder = tmp_path / "made"
    assert main(["new", str(folder), "--root", str(repo)]) == 0
    for module_id in ("fixture-notes", "fixture-pins"):
        assert main(["add", module_id, "--site", str(folder), "--root", str(repo)]) == 0
    capsys.readouterr()
    return folder


@pytest.fixture
def upgrade(repo: Path, site: Path) -> Upgrade:
    def run(*what: str) -> int:
        return main(["upgrade", *what, "--site", str(site), "--root", str(repo)])

    return run


def change(root: Path, module_id: str, **fields: Any) -> None:
    """A module's manifest in the checkout, changed."""
    path = root / "modules" / module_id / "module.json"
    data = json.loads(path.read_text("utf-8"))
    data.update(fields)
    write(path, json.dumps(data, indent=2) + "\n")


def entry(site: Path, repo: Path, module_id: str = "fixture-notes") -> dict[str, Any]:
    found: dict[str, Any] = lock.read(site, root=repo)["modules"][module_id]
    return found


def clean(site: Path, repo: Path) -> None:
    report = check.check(site, root=repo)
    assert report.exit_code() == 0, report.lines()
    assert (report.edited, report.missing, report.added, report.behind) == ([], [], [], [])


def refused(site: Path, capsys: pytest.CaptureFixture[str], run: Callable[[], int]) -> str:
    """The run's refusal, having written nothing."""
    before = tree(site)
    assert run() == 2
    assert tree(site) == before
    return capsys.readouterr().err


# --- one module ----------------------------------------------------------------------------


def test_a_module_takes_its_new_copy_with_what_needs_it_left_in(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    """`remove` refuses fixture-notes while fixture-pins needs it; an upgrade needn't remove it."""
    added = entry(site, repo)["added"]
    write(repo / ROUTER, "router = 2\n")
    write(repo / "modules/fixture-notes/migrations/0002_more.py", "revision = '0002'\n")
    (repo / "modules/fixture-notes/CHANGELOG.md").unlink()
    change(repo, "fixture-notes", version="0.1.1")
    commit(repo, "second")
    assert upgrade("fixture-notes") == 0
    assert (site / SITE_ROUTER).read_text("utf-8") == "router = 2\n"
    assert (site / "backend/migrations/fixture-notes/0002_more.py").is_file()
    assert not (site / "backend/modules/fixture_notes/CHANGELOG.md").exists()
    now = entry(site, repo)
    assert (now["version"], now["added"]) == ("0.1.1", added)
    assert "backend/migrations/fixture-notes/0002_more.py" in now["files"]
    clean(site, repo)
    out = capsys.readouterr().out
    assert "fixture-notes 0.1.0 to 0.1.1" in out
    assert "-m app.migrations upgrade" in out


def test_a_module_alone_leaves_the_kernel_and_the_others(
    repo: Path, site: Path, upgrade: Upgrade
) -> None:
    pins = "modules/fixture-pins/backend/fixture_pins/router.py"
    before = lock.read(site, root=repo)
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    write(repo / ROUTER, "router = 2\n")
    write(repo / pins, "router = 2\n")
    commit(repo, "second")
    assert upgrade("fixture-notes") == 0
    after = lock.read(site, root=repo)
    assert (site / SITE_KERNEL_FILE).read_text("utf-8") == "SESSIONS = 1\n"
    assert after["kernel"] == before["kernel"]
    assert after["modules"]["fixture-pins"] == before["modules"]["fixture-pins"]
    assert after["modules"]["fixture-notes"] != before["modules"]["fixture-notes"]


def test_a_file_only_the_site_changed_stays_the_sites(
    repo: Path, site: Path, upgrade: Upgrade
) -> None:
    write(site / SITE_ROUTER, "router = 'ours'\n")
    write(repo / "modules/fixture-notes/MODULE.md", "# Notes, again\n")
    commit(repo, "second")
    assert upgrade("fixture-notes") == 0
    assert (site / SITE_ROUTER).read_text("utf-8") == "router = 'ours'\n"
    assert check.check(site, root=repo).edited == [SITE_ROUTER]


def test_a_file_both_changed_stops_it_with_the_modules_own_change_as_a_diff(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    was = (site / SITE_ROUTER).read_text("utf-8")
    write(site / SITE_ROUTER, "router = 'ours'\n")
    write(repo / ROUTER, "router = 2\n")
    write(repo / "modules/fixture-notes/MODULE.md", "# Notes, again\n")
    commit(repo, "second")
    before = tree(site)
    assert upgrade("fixture-notes") == 1
    after = tree(site)
    assert {path: data for path, data in after.items() if not path.startswith(PATCHES)} == before
    patch = after[f"{PATCHES}/{SITE_ROUTER}.patch"].decode("utf-8")
    assert "+router = 2" in patch
    assert all(f"-{line}" in patch.splitlines() for line in was.splitlines() if line)
    assert "ours" not in patch
    readme = after[f"{PATCHES}/README.txt"].decode("utf-8")
    assert "mechframe upgrade fixture-notes --site" in readme
    assert f"--merged {SITE_ROUTER}" in readme
    write(site / SITE_ROUTER, "router = 'ours, and 2'\n")
    assert upgrade("fixture-notes", "--merged", SITE_ROUTER) == 0
    assert (site / SITE_ROUTER).read_text("utf-8") == "router = 'ours, and 2'\n"
    assert not (site / ".mechframe").exists()


def test_a_conflicts_diff_says_so_when_the_sites_copy_was_never_committed(
    repo: Path, site: Path, upgrade: Upgrade
) -> None:
    """`add` copies the working tree, so a site may hold a file no commit has."""
    data = lock.read(site, root=repo)
    data["modules"]["fixture-notes"]["files"][SITE_ROUTER] = "sha256:" + "0" * 64
    lock.write(site, data, root=repo)
    write(repo / ROUTER, "router = 2\n")
    commit(repo, "second")
    assert upgrade("fixture-notes") == 1
    assert "isn't in this file's history" in (site / PATCHES / f"{SITE_ROUTER}.patch").read_text(
        "utf-8"
    )


def test_a_modules_new_setting_goes_into_both_files_and_is_printed(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    path = repo / "modules/fixture-notes/module.json"
    env = json.loads(path.read_text("utf-8"))["env"]
    env.append({"name": "FIXTURE_NOTES_TOKEN", "required": True, "description": "Opens the feed"})
    change(repo, "fixture-notes", env=env, version="0.1.1")
    commit(repo, "second")
    assert upgrade("fixture-notes", "--dry-run") == 0
    assert "FIXTURE_NOTES_TOKEN (required): Opens the feed" in capsys.readouterr().out
    assert "FIXTURE_NOTES_TOKEN" not in dotenv_values(site / settings.ENV)
    assert upgrade("fixture-notes") == 0
    assert "FIXTURE_NOTES_TOKEN (required): Opens the feed" in capsys.readouterr().out
    names = set(dotenv_values(site / settings.ENV))
    assert {"FIXTURE_NOTES_TOKEN", "FIXTURE_NOTES_FEED_URL", "FIXTURE_PINS_LIMIT"} <= names
    assert names <= settings.listed((site / settings.RAILWAY).read_text("utf-8"))


def test_the_settings_files_stay_as_they_are_when_no_setting_changed(
    repo: Path, site: Path, upgrade: Upgrade
) -> None:
    env = site / settings.ENV
    write(
        env, env.read_text("utf-8").replace("FIXTURE_NOTES_PAGE_SIZE=", "FIXTURE_NOTES_PAGE_SIZE=5")
    )
    before = env.read_bytes(), (site / settings.RAILWAY).read_bytes()
    write(repo / ROUTER, "router = 2\n")
    commit(repo, "second")
    assert upgrade("fixture-notes") == 0
    assert (env.read_bytes(), (site / settings.RAILWAY).read_bytes()) == before


def test_a_web_binding_new_in_a_module_is_registered(
    repo: Path, site: Path, upgrade: Upgrade
) -> None:
    binding = repo / "modules/fixture-pins/web/module.web.ts"
    text = binding.read_text("utf-8")
    binding.unlink()
    commit(repo, "without")
    assert upgrade("fixture-pins") == 0
    assert "fixturePinsModule" not in (site / registries.WEB).read_text("utf-8")
    write(binding, text)
    commit(repo, "with")
    assert upgrade("fixture-pins") == 0
    assert "fixturePinsModule" in (site / registries.WEB).read_text("utf-8")


# --- everything at once --------------------------------------------------------------------


def test_all_takes_the_kernel_the_template_and_every_module_in_one_run(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    write(repo / ROUTER, "router = 2\n")
    write(
        repo / "templates/site/web/index.html", '<html lang="en" data-theme="__THEME__"></html>\n'
    )
    change(repo, "fixture-notes", version="0.1.1")
    change(repo, "fixture-pins", version="0.2.0")
    tip = commit(repo, "second")
    assert upgrade("all") == 0
    assert (site / SITE_KERNEL_FILE).read_text("utf-8") == "SESSIONS = 2\n"
    assert (site / SITE_ROUTER).read_text("utf-8") == "router = 2\n"
    assert 'lang="en"' in (site / "web/index.html").read_text("utf-8")
    data = lock.read(site, root=repo)
    assert data["kernel"]["commit"] == tip
    versions = {each: held["version"] for each, held in data["modules"].items()}
    assert versions == {"fixture-notes": "0.1.1", "fixture-pins": "0.2.0"}
    clean(site, repo)
    out = capsys.readouterr().out
    assert "fixture-notes 0.1.0 to 0.1.1, fixture-pins 0.1.0 to 0.2.0" in out
    assert upgrade("all") == 0
    assert "nothing to write" in capsys.readouterr().out


def test_a_module_and_the_kernel_build_it_needs_land_together(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    path = repo / "kernel/kernel.json"
    kernel = json.loads(path.read_text("utf-8"))
    kernel["version"] = "0.2.0"
    write(path, json.dumps(kernel, indent=2) + "\n")
    needs = {"kernel": "^0.2", "modules": {}}
    change(repo, "fixture-notes", version="0.1.1", requires=needs)
    change(
        repo, "fixture-pins", requires={"kernel": "^0.2", "modules": {"fixture-notes": "^0.1.1"}}
    )
    commit(repo, "second")
    said = refused(site, capsys, lambda: upgrade("fixture-notes"))
    assert "fixture-notes 0.1.1 needs the kernel ^0.2" in said
    assert "mechframe upgrade all" in said
    assert upgrade("all") == 0
    clean(site, repo)


@pytest.mark.parametrize("extra", [(), ("--dry-run",)])
def test_new_pins_without_every_module_name_the_modules_left_behind(
    repo: Path,
    site: Path,
    upgrade: Upgrade,
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
) -> None:
    """Pillow 13.1.0 broke media's old copy (#387): the pins come with the kernel, so the kernel
    alone would have left a site unable to take a WebP, and said nothing."""
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    commit(repo, "the kernel alone")
    assert upgrade("kernel", *extra) == 0
    assert "left as they are" not in capsys.readouterr().out
    write(repo / "requirements.txt", "# requirements.txt, pinned again\n")
    commit(repo, "the pins")
    assert upgrade("kernel", "fixture-pins", "--json", "--dry-run") == 0
    assert json.loads(capsys.readouterr().out)["left"] == ["fixture-notes"]
    assert upgrade("kernel", *extra) == 0
    out = capsys.readouterr().out
    assert "left as they are: fixture-notes, fixture-pins." in out
    assert "mechframe upgrade all" in out
    assert upgrade("all", *extra) == 0
    assert "left as they are" not in capsys.readouterr().out


def test_one_conflict_anywhere_stops_all_of_it(repo: Path, site: Path, upgrade: Upgrade) -> None:
    write(site / SITE_ROUTER, "router = 'ours'\n")
    write(repo / ROUTER, "router = 2\n")
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    commit(repo, "second")
    assert upgrade("all") == 1
    assert (site / SITE_KERNEL_FILE).read_text("utf-8") == "SESSIONS = 1\n"
    assert "mechframe upgrade all --site" in (site / PATCHES / "README.txt").read_text("utf-8")


def test_all_leaves_a_module_the_ref_doesnt_have(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "rm", "-rq", "modules/fixture-pins")
    write(repo / ROUTER, "router = 2\n")
    commit(repo, "second")
    kept = entry(site, repo, "fixture-pins")
    assert upgrade("all") == 0
    assert entry(site, repo, "fixture-pins") == kept
    assert (site / "backend/modules/fixture_pins/router.py").is_file()
    assert "Left as they are" in capsys.readouterr().out
    assert "no module fixture-pins" in refused(site, capsys, lambda: upgrade("fixture-pins"))


def test_a_failure_half_way_puts_every_file_back(
    repo: Path, site: Path, upgrade: Upgrade, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(repo / KERNEL_FILE, "SESSIONS = 2\n")
    write(repo / ROUTER, "router = 2\n")
    commit(repo, "second")
    before = tree(site)

    def failing(*_: object) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(modules, "write_registries", failing)
    with pytest.raises(OSError, match="the disk is full"):
        upgrade("all")
    assert tree(site) == before


# --- refused, with nothing written -----------------------------------------------------------


def test_a_version_another_module_doesnt_take_is_refused(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    change(repo, "fixture-notes", version="1.0.0")
    commit(repo, "second")
    said = refused(site, capsys, lambda: upgrade("fixture-notes"))
    assert "fixture-pins 0.1.0 needs fixture-notes ^0.1, not 1.0.0" in said


def test_a_module_that_now_needs_one_the_site_lacks_is_refused(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    change(repo, "fixture-notes", requires={"kernel": "^0.1", "modules": {"demo-shop": "^0.1"}})
    commit(repo, "second")
    said = refused(site, capsys, lambda: upgrade("all"))
    assert "`mechframe add demo-shop` first" in said


def test_a_setting_another_module_reads_is_refused(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    env = [{"name": "FIXTURE_PINS_LIMIT", "required": False, "description": "The same name"}]
    change(repo, "fixture-notes", env=env)
    commit(repo, "second")
    said = refused(site, capsys, lambda: upgrade("fixture-notes"))
    assert "fixture-notes reads FIXTURE_PINS_LIMIT" in said


def test_a_module_that_now_conflicts_with_one_there_is_refused(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    change(repo, "fixture-notes", conflicts=["fixture-pins"])
    commit(repo, "second")
    said = refused(site, capsys, lambda: upgrade("all"))
    assert "fixture-notes and fixture-pins can't be in one site" in said


def test_an_upgrade_never_goes_back(
    repo: Path, site: Path, upgrade: Upgrade, capsys: pytest.CaptureFixture[str]
) -> None:
    """The database can't follow: a migration the older copy lacks has already run."""
    first = git(repo, "rev-parse", "HEAD")
    write(repo / "modules/fixture-notes/migrations/0002_more.py", "revision = '0002'\n")
    change(repo, "fixture-notes", version="0.1.1")
    commit(repo, "second")
    assert upgrade("all") == 0
    capsys.readouterr()
    assert "never goes back" in refused(site, capsys, lambda: upgrade("all", "--from", first))
    said = refused(site, capsys, lambda: upgrade("fixture-notes", "--from", first))
    assert "never goes back" in said


@pytest.mark.parametrize(
    ("what", "says"),
    [
        (("demo-shop",), "demo-shop isn't in the site"),
        (("demo-shop", "nothing-here"), "demo-shop, nothing-here aren't in the site"),
        (("all", "fixture-notes"), "name it alone"),
        (("fixture-notes", "--base", "main"), "--base names the kernel's base"),
    ],
)
def test_what_it_cant_take_is_refused(
    site: Path,
    upgrade: Upgrade,
    capsys: pytest.CaptureFixture[str],
    what: tuple[str, ...],
    says: str,
) -> None:
    assert says in refused(site, capsys, lambda: upgrade(*what))
