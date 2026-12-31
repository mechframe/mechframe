"""`mechframe mcp` as an AI tool uses it (decision 0145; `dev plans/contracts/mcp-server.md`):
through the protocol, on a small MechFrame downloaded from a repository of its own."""

from __future__ import annotations

import re
import shutil
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp", reason="requirements-mcp.txt isn't installed")

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from mechframe import catalog, lock, runs, server, source
from mechframe.__main__ import main
from mechframe.download import Checkout, Copy, Download

from .conftest import REPO, set_updates, tree, write
from .test_upgrade import commit, git

READING = {"how_to_start", "read_guide", "check_site"}
WRITING = {"new_site", "add_module", "remove_module", "offer_light_and_dark", "update_site"}


@pytest.fixture
def github(site_maker: Path) -> Path:
    """The small MechFrame with this CLI in it, as GitHub has the real one."""
    shutil.copytree(
        REPO / "cli" / "mechframe",
        site_maker / "cli" / "mechframe",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    write(site_maker / ".gitignore", "__pycache__/\n")
    write(site_maker / "AGENT-GUIDE.md", "# Building a site\n")
    write(
        site_maker / "docs" / "HOST-VARIABLES.md",
        "# Every variable\n\n## The modules' variables\n\n### `demo-shop`\n\n## Every secret\n",
    )
    write(site_maker / "themes" / "README.md", "# Themes\n")
    write(
        site_maker / "templates" / "site" / ".gitignore",
        ".mechframe/\n.env\n.venv/\nnode_modules/\n",
    )
    catalog.write(site_maker)
    git(site_maker, "init", "-q", "-b", "main")
    commit(site_maker, "first")
    return site_maker


@pytest.fixture
def work(tmp_path: Path) -> Path:
    """The folder the server is started for."""
    folder = tmp_path / "work"
    folder.mkdir()
    return folder.resolve()


Ask = Callable[..., Awaitable[str]]


class Refusal(Exception):
    """A tool's answer marked as an error."""


@pytest.fixture
def downloaded(tmp_path: Path, github: Path) -> Download:
    return Download(tmp_path / "cache", source=str(github))


@pytest.fixture
def ask(work: Path, downloaded: Download) -> Ask:
    """Calls one tool as a client does. Raises Refusal with the words of a refusal."""

    async def call(tool: str, **given: Any) -> str:
        async with Client(server.build(work, downloaded)) as client:
            answer = await client.call_tool(tool, given)
        said = "\n".join(getattr(each, "text", "") for each in answer.content)
        if answer.is_error:
            raise Refusal(said)
        return said

    return call


def code_in(plan: str) -> str:
    found = re.search(r'plan="([0-9a-f]{12})"', plan)
    assert found, plan
    return found[1]


async def done(ask: Ask, tool: str, **given: Any) -> str:
    """The plan, then the same call with its code."""
    return await ask(tool, **given, plan=code_in(await ask(tool, **given)))


def in_git(site: Path) -> str:
    if not (site / ".git").is_dir():
        git(site, "init", "-q", "-b", "main")
        git(site, "config", "core.autocrlf", "false")
    return commit(site, "Saved")


@pytest.fixture
async def site(ask: Ask, work: Path) -> Path:
    """A site made through the server, with every change committed."""
    await done(ask, "new_site", site="shop", name="The Shop")
    in_git(work / "shop")
    return work / "shop"


# --- the tools themselves -------------------------------------------------------------------


async def test_there_are_eight_tools_and_each_says_whether_it_writes(
    work: Path, downloaded: Download
) -> None:
    async with Client(server.build(work, downloaded)) as client:
        tools = {each.name: each for each in (await client.list_tools()).tools}
        assert "plan" in (client.instructions or "")
    assert set(tools) == READING | WRITING
    for name, each in tools.items():
        assert each.annotations is not None
        assert each.annotations.read_only_hint is (name in READING), name
        assert ("plan" in each.input_schema["properties"]) is (name in WRITING), name
        assert each.description
        assert "  " not in each.description, name


async def test_how_to_start_has_the_guide_every_module_and_every_recipe(ask: Ask) -> None:
    said = await ask("how_to_start")
    assert said.startswith("# Building a site")
    for module in ("demo-shop", "fixture-notes", "fixture-pins"):
        assert f"**{module}**" in said
    assert "Brings fixture-notes." in said
    assert "**fixture-notebook**" in said
    assert "machined-light, vibrant-mindz" in said
    assert "fixture-notebook" in said.split("# Recipes")[1]
    assert "planned-thing" not in said


def test_the_real_guide_fits_in_one_answer() -> None:
    """About 7,000 tokens on 2026-12-30. Claude Code warns at 10,000, and an AI reads this first."""
    said = server.picking(Copy(REPO, "0" * 40, "main"))
    assert len(said) < 34_000
    for module in source.module_dirs():
        assert f"**{module.name}**" in said
    # A recipe whose modules aren't all built says so, since `new_site` refuses it.
    assert ("print-on-demand isn't built yet" in said) is not (
        REPO / "modules" / "print-on-demand"
    ).is_dir()


async def test_read_guide_reads_one_guide_and_nothing_else(ask: Ask) -> None:
    assert (await ask("read_guide", name="demo-shop")).startswith("# demo-shop")
    settings = await ask("read_guide", name="settings")
    assert "Every variable" in settings
    assert "Every secret" in settings
    assert "demo-shop" not in settings  # that one's own guide has them
    assert "Themes" in await ask("read_guide", name="themes")
    for name in ("nothing", "../kernel", "planned-thing-2", ""):
        with pytest.raises(Refusal, match="There's no module called"):
            await ask("read_guide", name=name)


# --- a plan first ---------------------------------------------------------------------------


async def test_a_new_site_is_planned_then_made(ask: Ask, work: Path) -> None:
    given = {"site": "shop", "name": "The Shop", "recipe": "fixture-notebook"}
    plan = await ask("new_site", **given)
    assert "Nothing is written yet" in plan
    assert "needs from the site's host" in plan
    assert '"fixture-pins"' in plan
    assert tree(work) == {}
    said = await ask("new_site", **given, plan=code_in(plan))
    assert "git init -b main" in said
    assert "app.owner" in said
    for needed in ("DATABASE_URL", "SITE_URL=http://localhost:8000", "TEST_DATABASE_URL"):
        assert needed in said
    made = lock.read(work / "shop")
    assert sorted(made["modules"]) == ["fixture-notes", "fixture-pins"]
    assert "The Shop" in (work / "shop" / "README.md").read_text("utf-8")


async def test_the_folder_itself_can_be_the_site(ask: Ask, work: Path) -> None:
    write(work / ".mcp.json", "{}\n")
    await done(ask, "new_site", site=".", name="The Shop")
    assert (work / lock.NAME).is_file()
    assert (work / ".mcp.json").is_file()


async def test_a_plan_is_only_good_for_what_it_said(ask: Ask, work: Path) -> None:
    code = code_in(await ask("new_site", site="shop", name="The Shop"))
    for given in (
        {"site": "shop", "name": "Another"},
        {"site": "shop2", "name": "The Shop"},
        {"site": "shop", "name": "The Shop", "recipe": "fixture-notebook"},
    ):
        with pytest.raises(Refusal, match="isn't the plan's code any more"):
            await ask("new_site", **given, plan=code)
    with pytest.raises(Refusal, match="isn't the plan's code any more"):
        await ask("new_site", site="shop", name="The Shop", plan="yes")
    assert tree(work) == {}


async def test_a_plan_is_no_good_once_the_site_or_mechframe_moved(
    ask: Ask, site: Path, github: Path, downloaded: Download
) -> None:
    code = code_in(await ask("add_module", module="demo-shop", site="shop"))
    write(site / "web" / "src" / "site" / "mine.ts", "export {};\n")
    in_git(site)
    with pytest.raises(Refusal, match="isn't the plan's code any more"):
        await ask("add_module", module="demo-shop", site="shop", plan=code)

    code = code_in(await ask("add_module", module="demo-shop", site="shop"))
    write(github / "README.md", "Newer\n")
    commit(github, "second")
    downloaded.asked.unlink()  # as an hour later
    before = tree(site)
    with pytest.raises(Refusal, match="isn't the plan's code any more"):
        await ask("add_module", module="demo-shop", site="shop", plan=code)
    assert tree(site) == before


# --- a site's life --------------------------------------------------------------------------


async def test_add_brings_what_the_module_needs_then_remove_takes_it_out(
    ask: Ask, site: Path
) -> None:
    before = tree(site)
    plan = await ask("add_module", module="fixture-pins", site="shop")
    assert tree(site) == before
    assert plan.index('"id": "fixture-notes"') < plan.rindex('"id": "fixture-pins"')
    said = await ask("add_module", module="fixture-pins", site="shop", plan=code_in(plan))
    assert "app.migrations upgrade fixture-notes@head" in said
    assert sorted(lock.read(site)["modules"]) == ["fixture-notes", "fixture-pins"]

    write(site / "backend" / "modules" / "fixture_pins" / "mine.py", "MINE = 1\n")
    in_git(site)
    with pytest.raises(Refusal, match="fixture-pins"):
        await ask("remove_module", module="fixture-notes", site="shop")
    plan = await ask("remove_module", module="fixture-pins", site="shop")
    assert "the site's own work: they go too" in plan
    assert "mine.py" in plan
    await ask("remove_module", module="fixture-pins", site="shop", plan=code_in(plan))
    assert sorted(lock.read(site)["modules"]) == ["fixture-notes"]


async def test_a_second_theme_is_planned_then_offered_then_taken_out(ask: Ask, site: Path) -> None:
    before = tree(site)
    plan = await ask("offer_light_and_dark", twin="machined-dark", site="shop")
    assert "web/src/theme/twin.css" in plan
    assert "ColorSchemeButton" not in plan
    assert tree(site) == before
    said = await ask("offer_light_and_dark", twin="machined-dark", site="shop", plan=code_in(plan))
    assert "ColorSchemeButton" in said
    assert 'data-theme-dark="machined-dark"' in (site / "web" / "index.html").read_text("utf-8")
    assert lock.read(site)["twin"] == "machined-dark"
    in_git(site)
    assert "Nothing to do" in await ask("offer_light_and_dark", twin="machined-dark", site="shop")
    await done(ask, "offer_light_and_dark", twin="none", site="shop")
    assert lock.read(site).get("twin") is None
    with pytest.raises(Refusal, match="isn't a theme's name"):
        await ask("offer_light_and_dark", twin="--root=/", site="shop")


async def test_a_new_site_can_start_with_both_themes(ask: Ask, work: Path) -> None:
    await done(ask, "new_site", site="both", name="Both", twin="machined-dark")
    assert lock.read(work / "both")["twin"] == "machined-dark"


async def test_an_update_brings_the_newest(
    ask: Ask, site: Path, github: Path, downloaded: Download
) -> None:
    assert "Nothing to do" in await ask("update_site", site="shop")
    write(github / "kernel" / "backend" / "kernel" / "auth" / "sessions.py", "SESSIONS = 2\n")
    says = "Sign-in looks new."
    set_updates(
        github,
        {"id": "2026-12-31-new-look", "module": "kernel", "touches": ["design"], "says": says},
    )
    commit(github, "second")
    downloaded.asked.unlink()
    plan = await ask("update_site", site="shop")
    assert "backend/kernel/auth/sessions.py" in plan
    assert "tell the person" in plan.split("Nothing is written yet")[0]
    assert says in plan
    said = await ask("update_site", site="shop", plan=code_in(plan))
    assert "Nothing is live until" in said
    assert "pytest" in said
    assert "npm --prefix" not in said  # nothing of the web app's changed
    held = site / "backend" / "kernel" / "auth" / "sessions.py"
    assert held.read_text("utf-8") == "SESSIONS = 2\n"


async def test_an_update_in_conflict_is_merged_by_hand_then_taken(
    ask: Ask, site: Path, github: Path, downloaded: Download
) -> None:
    relative = "backend/kernel/auth/sessions.py"
    write(site / relative, "SESSIONS = 1\nMINE = 1\n")
    in_git(site)
    write(github / "kernel" / "backend" / "kernel" / "auth" / "sessions.py", "SESSIONS = 2\n")
    write(github / "kernel" / "web" / "index.ts", "export const two = 2;\n")
    commit(github, "second")
    downloaded.asked.unlink()

    plan = await ask("update_site", site="shop")
    assert "writes only their differences" in plan
    said = await ask("update_site", site="shop", plan=code_in(plan))
    assert "Not updated yet" in said
    assert list((site / ".mechframe" / "upgrade").iterdir())
    assert git(site, "status", "--porcelain") == ""

    write(site / relative, "SESSIONS = 2\nMINE = 1\n")
    with pytest.raises(Refusal, match=r"aren't committed: backend/kernel/auth/sessions\.py"):
        await ask("update_site", site="shop")
    said = await done(ask, "update_site", site="shop", merged=[relative])
    assert "Updated" in said
    assert "npm --prefix web run build" in said
    assert (site / relative).read_text("utf-8") == "SESSIONS = 2\nMINE = 1\n"
    assert "two = 2" in (site / "web" / "src" / "kernel" / "index.ts").read_text("utf-8")


@pytest.mark.parametrize("mine", ["SESSIONS = 2\nMINE = 1\n", "SESSIONS = 2\n"])
async def test_an_update_of_merged_files_alone_is_still_taken(
    ask: Ask, site: Path, github: Path, downloaded: Download, mine: str
) -> None:
    """Nothing's left to write but the lock, which must move on: the next update compares with
    what it says (PR 351's review)."""
    relative = "backend/kernel/auth/sessions.py"
    write(site / relative, "SESSIONS = 1\nMINE = 1\n")
    in_git(site)
    write(github / "kernel" / "backend" / "kernel" / "auth" / "sessions.py", "SESSIONS = 2\n")
    newest = commit(github, "second")
    downloaded.asked.unlink()
    await done(ask, "update_site", site="shop")

    write(site / relative, mine)
    said = await done(ask, "update_site", site="shop", merged=[relative])
    assert "Updated" in said
    assert lock.read(site)["kernel"]["commit"] == newest
    assert not (site / ".mechframe" / "upgrade").exists()
    assert (site / relative).read_text("utf-8") == mine
    in_git(site)
    assert "Nothing to do" in await ask("update_site", site="shop")


async def test_check_says_what_was_edited_and_changes_nothing(ask: Ask, site: Path) -> None:
    before = tree(site)
    assert "files are sound" in await ask("check_site", site="shop")
    assert tree(site) == before
    write(site / "backend" / "kernel" / "auth" / "sessions.py", "SESSIONS = 9\n")
    said = await ask("check_site", site="shop")
    assert "asks for a merge by hand" in said
    assert "backend/kernel/auth/sessions.py" in said
    (site / lock.NAME).write_text("{}\n", encoding="utf-8")
    assert "Something needs a look" in await ask("check_site", site="shop")


# --- what it won't do -----------------------------------------------------------------------


async def test_it_writes_in_its_own_folder_only(ask: Ask, work: Path, tmp_path: Path) -> None:
    for outside in ("..", "../other", str(tmp_path / "other"), "a/../../other"):
        for tool in ("new_site", "check_site", "update_site"):
            with pytest.raises(Refusal, match="the only folder this server may use"):
                await ask(tool, site=outside)
    assert not (tmp_path / "other").exists()


@pytest.mark.parametrize("folder", [Path.home(), Path(Path.home().anchor)])
def test_it_wont_work_in_a_whole_home_or_disk(folder: Path) -> None:
    with pytest.raises(runs.Refused, match="too much to let it write in"):
        runs.Folder(folder).site("shop")


async def test_a_link_out_of_the_folder_is_followed_and_refused(
    ask: Ask, site: Path, work: Path, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    try:
        (work / "door").symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("this Windows account can't make a link")
    with pytest.raises(Refusal, match="the only folder this server may use"):
        await ask("new_site", site="door")
    inside = site / "backend" / "modules"
    inside.mkdir(exist_ok=True)
    (inside / "demo_shop").symlink_to(elsewhere, target_is_directory=True)
    in_git(site)
    with pytest.raises(Refusal, match="a link to somewhere outside the site"):
        await ask("add_module", module="demo-shop", site="shop")
    assert list(elsewhere.iterdir()) == []


async def test_a_link_to_a_folder_nobody_looks_through_is_refused(
    ask: Ask, site: Path, tmp_path: Path
) -> None:
    """Its own links could lead anywhere: node_modules isn't searched (PR 351's review)."""
    outside = tmp_path / "outside.py"
    outside.write_text("MINE = 1\n", encoding="utf-8")
    packages = site / "node_modules" / "app"
    packages.parent.mkdir()
    shutil.move(site / "backend" / "app", packages)
    (packages / "modules.py").unlink()
    try:
        (packages / "modules.py").symlink_to(outside)
        (site / "backend" / "app").symlink_to(packages, target_is_directory=True)
    except OSError:
        pytest.skip("this Windows account can't make a link")
    in_git(site)
    with pytest.raises(Refusal, match="backend/app is a link"):
        await ask("add_module", module="demo-shop", site="shop")
    assert outside.read_text("utf-8") == "MINE = 1\n"


async def test_work_begun_while_mechframe_downloads_is_seen(
    work: Path, site: Path, downloaded: Download
) -> None:
    """The site is looked at after the download, and again just before the change (PR 351's
    review)."""
    mine = site / "backend" / "app" / "mine.py"

    class Slow:
        def copy(self) -> Copy:
            write(mine, "MINE = 1\n")
            return downloaded.copy()

    async with Client(server.build(work, Slow())) as client:
        answer = await client.call_tool("add_module", {"module": "demo-shop", "site": "shop"})
    assert answer.is_error
    assert "mine.py" in getattr(answer.content[0], "text", "")


async def test_work_begun_during_the_last_check_is_seen(
    ask: Ask, site: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = code_in(await ask("add_module", module="demo-shop", site="shop"))
    first = runs.run

    def and_someone_types(copy: Copy, *asked: str, **given: Any) -> dict[str, Any]:
        said = first(copy, *asked, **given)
        write(site / "backend" / "app" / "mine.py", "MINE = 1\n")
        return said

    monkeypatch.setattr(runs, "run", and_someone_types)
    with pytest.raises(Refusal, match=r"mine\.py"):
        await ask("add_module", module="demo-shop", site="shop", plan=code)
    assert "demo-shop" not in lock.read(site)["modules"]


async def test_a_merged_file_changed_after_the_plan_asks_for_a_new_one(
    ask: Ask, site: Path, github: Path, downloaded: Download
) -> None:
    relative = "backend/kernel/auth/sessions.py"
    write(site / relative, "SESSIONS = 1\nMINE = 1\n")
    in_git(site)
    write(github / "kernel" / "backend" / "kernel" / "auth" / "sessions.py", "SESSIONS = 2\n")
    commit(github, "second")
    downloaded.asked.unlink()
    write(site / relative, "SESSIONS = 2\nMINE = 1\n")
    code = code_in(await ask("update_site", site="shop", merged=[relative]))
    write(site / relative, "SESSIONS = 999\n")
    with pytest.raises(Refusal, match="isn't the plan's code any more"):
        await ask("update_site", site="shop", merged=[relative], plan=code)
    # Nor does a name that leads out of the site say anything of what's there.
    with pytest.raises(Refusal, match="not a file this upgrade compares"):
        await ask("update_site", site="shop", merged=[relative, "../../outside.py"])


@pytest.mark.parametrize(
    ("path", "options"),
    [
        ("templates/site/backend/app/main.py", {}),
        ("templates/site/.env.local", {}),
        ("templates/site/.mechframe/notes.txt", {}),
        ("themes/private/tokens.css", {"theme": "private"}),
    ],
)
async def test_a_clone_edited_after_the_plan_asks_for_a_new_one(
    work: Path, github: Path, path: str, options: dict[str, str]
) -> None:
    """`--checkout` uses a clone's changes that aren't committed, so its commit alone doesn't name
    what's copied, and a file Git ignores is copied like any other (PR 351's review)."""
    edited = github / path
    write(github / ".gitignore", ".env.*\n.mechframe/\n__pycache__/\nthemes/private/\n")
    write(edited, "EDITED = 1\n")
    async with Client(server.build(work, Checkout(github))) as client:

        async def ask(**given: str) -> tuple[bool, str]:
            answer = await client.call_tool("new_site", {"site": "shop", **options, **given})
            return bool(answer.is_error), getattr(answer.content[0], "text", "")

        code = code_in((await ask())[1])
        # Python leaves this behind by itself, and no copy takes it.
        write(github / "templates" / "site" / "backend" / "__pycache__" / "main.pyc", "1")
        assert code == code_in((await ask())[1])
        write(edited, "EDITED = 2\n")
        refused, said = await ask(plan=code)
        assert refused
        assert "isn't the plan's code any more" in said
        assert not (await ask(plan=code_in((await ask())[1])))[0]


def test_a_command_that_writes_is_never_stopped_half_way(
    work: Path, downloaded: Download, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Killed, it couldn't put back what it had written (PR 351's review)."""
    copy = downloaded.copy()
    monkeypatch.setattr(runs, "ENOUGH", 0.001)
    with pytest.raises(runs.Refused, match="took more than"):
        runs.run(copy, "new", str(work / "shop"), "--dry-run")
    assert runs.run(copy, "new", str(work / "shop"), writes=True)["wrote"] is True


async def test_a_site_with_work_not_committed_is_left_alone(ask: Ask, site: Path) -> None:
    write(site / "web" / "src" / "site" / "ne w.ts", "export {};\n")
    before = tree(site)
    for tool, given in (
        ("add_module", {"module": "demo-shop"}),
        ("remove_module", {"module": "demo-shop"}),
        ("update_site", {}),
    ):
        with pytest.raises(Refusal, match=r"aren't committed: web/src/site/ne w\.ts\. Commit"):
            await ask(tool, site="shop", **given)
    assert tree(site) == before


async def test_a_site_not_in_git_is_left_alone(ask: Ask, work: Path) -> None:
    await done(ask, "new_site", site="shop")
    with pytest.raises(Refusal, match="isn't in Git yet"):
        await ask("add_module", module="demo-shop", site="shop")


async def test_a_site_in_a_bigger_repository_answers_for_itself_alone(ask: Ask, work: Path) -> None:
    git(work, "init", "-q", "-b", "main")
    await done(ask, "new_site", site="shop")
    commit(work, "Saved")
    write(work / "notes.txt", "not the site's\n")
    await done(ask, "add_module", module="demo-shop", site="shop")
    with pytest.raises(Refusal, match="aren't committed: "):
        await ask("remove_module", module="demo-shop", site="shop")


async def test_a_folder_that_isnt_a_site_is_named(ask: Ask, work: Path) -> None:
    with pytest.raises(Refusal, match="isn't a MechFrame site"):
        await ask("check_site")


async def test_an_option_of_the_cli_is_never_a_modules_id(ask: Ask, site: Path) -> None:
    for tool, given in (
        ("add_module", {"module": "--root=/"}),
        ("remove_module", {"module": "-h"}),
        ("update_site", {"only": ["kernel", "--base=HEAD"]}),
    ):
        with pytest.raises(Refusal, match="isn't a module's id"):
            await ask(tool, site="shop", **given)
    with pytest.raises(Refusal, match="--json"):
        await ask("new_site", site="other", recipe="--json")


async def test_an_older_mechframe_is_named(ask: Ask, github: Path, downloaded: Download) -> None:
    write(
        github / "cli" / "mechframe" / "__main__.py",
        "import argparse\nargparse.ArgumentParser().parse_args()\n",
    )
    commit(github, "older")
    with pytest.raises(Refusal, match="is older than this server"):
        await ask("new_site", site="shop")


# --- as a program ---------------------------------------------------------------------------


async def test_it_runs_as_a_program_over_stdin_and_stdout(work: Path, github: Path) -> None:
    """What an AI tool starts, and that nothing but the protocol reaches stdout."""
    asked = ["-P", "-m", "mechframe", "mcp", "--folder", str(work), "--checkout", str(github)]
    started = StdioServerParameters(
        command=sys.executable, args=asked, env={"PYTHONPATH": str(REPO / "cli")}
    )
    async with Client(started) as client:
        assert {each.name for each in (await client.list_tools()).tools} == READING | WRITING
        answer = await client.call_tool("new_site", {"site": "shop"})
        assert not answer.is_error, answer.content
        plan = getattr(answer.content[0], "text", "")
        answer = await client.call_tool("new_site", {"site": "shop", "plan": code_in(plan)})
        assert not answer.is_error, answer.content
    assert (work / "shop" / lock.NAME).is_file()


def test_the_other_commands_say_they_need_a_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["catalog", "--root", str(tmp_path)]) == 2
    assert "python -m mechframe mcp" in capsys.readouterr().err


def test_without_its_library_it_says_what_to_install(
    work: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delitem(sys.modules, "mechframe.server")
    monkeypatch.delattr("mechframe.server")
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.setitem(sys.modules, "mcp.server", None)
    assert main(["mcp", "--folder", str(work)]) == 2
    assert "mechframe[mcp]" in capsys.readouterr().err


def test_a_checkout_of_your_own_can_be_used(github: Path) -> None:
    assert Checkout(github).copy().branch == "your own clone"


def test_an_answer_keeps_its_long_lists_short() -> None:
    paths = [f"file{n}" for n in range(40)]
    assert runs.shorter({"files": {"written": paths}, "ids": [{"id": 1}]}, 3) == {
        "files": {"written": ["file0", "file1", "file2", "... and 37 more"]},
        "ids": [{"id": 1}],
    }
