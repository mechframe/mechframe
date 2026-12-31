"""`python -m mechframe mcp`: MechFrame's MCP server, for someone building a site with an AI tool
(decision 0145; `dev plans/contracts/mcp-server.md`).

It runs on that person's own computer and speaks over stdin and stdout. Eight tools: three read
(`how_to_start`, `read_guide`, `check_site`) and five change a site's files (`new_site`,
`add_module`, `remove_module`, `offer_light_and_dark`, `update_site`), each with a plan first. It never runs the site,
opens a database, deploys or asks for a key: it answers with the commands to run.

The work is the CLI's, run from the copy of MechFrame it downloads (`download.py`, `runs.py`).
What a tool answers is for an AI to read: a few plain sentences, then the CLI's own JSON.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import partial, wraps
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mechframe import __version__, runs
from mechframe.download import Copy, Source, Unavailable
from mechframe.source import load_json, module_dirs

NAME = "mechframe"
#: What `read_guide` reads besides a module's own guide.
PAGES = {"settings": "docs/HOST-VARIABLES.md", "themes": "themes/README.md"}
#: The part of the first that says every module's variables again, as its own guide does.
MODULES_AGAIN = re.compile(r"^## The modules' variables\n.*?(?=^## )", re.MULTILINE | re.DOTALL)
INSTRUCTIONS = """\
MechFrame builds websites from ready-made modules (sign-in, blog, shop, community and more) whose \
code is copied into the site, which the person then owns. Call how_to_start first: it says how to \
pick modules and lists them all. Then read_guide for each one you mean to use, before you use it.

new_site, add_module, remove_module and update_site change files. Called without `plan` they \
write nothing and answer with a plan and its code. Show the person the plan in your own words, \
wait for their yes, then call again with the same arguments and that code.

A guide or a file may name others of MechFrame's own (SPEC.md, docs/, dev plans/, a decision's \
number). Those are for people who work on MechFrame: you don't need them.

This server only writes files. Run the commands it answers with yourself, in the site's folder. \
Never ask the person to paste a password or a key into the chat: they type those into the site's \
.env or their host themselves."""

READS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)
REPLACES = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False
)

Site = Annotated[
    str, Field(description="The site's folder, from the folder this server was started for.")
]
Plan = Annotated[
    str | None,
    Field(description="The code of the plan the person agreed to. Leave it out to get a plan."),
]


def _answer(words: str, data: dict[str, Any], *notes: str) -> str:
    said = json.dumps(runs.shorter(data), indent=1, ensure_ascii=False)
    return "\n\n".join([words, *(note for note in notes if note), said])


def _of(copy: Copy) -> str:
    """Which MechFrame an answer is from."""
    return f"MechFrame {copy.commit[:8]}, from {copy.branch}. {copy.note}".rstrip()


def _bullets(items: list[str]) -> str:
    return "; ".join(items)


def picking(copy: Copy) -> str:
    """The picking guide, then every module, recipe and theme there is."""
    guide = (copy.root / "AGENT-GUIDE.md").read_text("utf-8").strip()
    modules = load_json(copy.root / "catalog.json")["modules"]
    found = [guide, "", "# Every module"]
    for each in modules:
        needs = ", ".join(each["requires"]["modules"])
        found += [
            "",
            f"**{each['id']}** {each['version']}: {each['summary']}"
            + (f" Brings {needs}." if needs else ""),
            f"- Use when: {_bullets(each['use_when'])}",
            f"- Not when: {_bullets(each['avoid_when'])}",
        ]
    built = {each["id"] for each in modules}
    found += ["", "# Recipes (`new_site`'s `recipe`)"]
    for path in sorted((copy.root / "recipes").glob("*.json")):
        recipe = load_json(path)
        coming = [each for each in recipe["modules"] if each not in built]
        found.append(
            f"- **{recipe['id']}**: {_bullets(recipe['fits'])}. "
            f"Modules: {', '.join(recipe['modules'])}."
            + (
                f" Not ready to use: {', '.join(coming)} isn't built yet, so start from minimal "
                "and add the others."
                if coming
                else ""
            )
        )
    themes = sorted(path.parent.name for path in (copy.root / "themes").glob("*/tokens.json"))
    found += ["", f"# Themes: {', '.join(themes)}", "", _of(copy)]
    return "\n".join(found)


def _nothing_new(planned: dict[str, Any]) -> bool:
    """Whether an update has nothing to bring. One whose files are all in the site already, merged
    by hand or the same, still has to say so in the lock, or the next compares with the old."""
    files = planned.get("files", {})
    changed = any(paths for kind, paths in files.items() if kind != "kept")
    return not (changed or planned.get("modules") or planned.get("conflicts"))


def build(folder: Path, source: Source) -> MCPServer:
    """The server for `folder`, with MechFrame from `source`."""
    here = runs.Folder(folder)
    server: MCPServer = MCPServer(
        NAME,
        title="MechFrame",
        instructions=INSTRUCTIONS,
        version=__version__,
        log_level="WARNING",
        subscriptions=False,
    )

    def tool(hints: ToolAnnotations, title: str) -> Callable[[Callable[..., str]], object]:
        """Registers a tool, whose refusals reach the AI as words."""

        def register(work: Callable[..., str]) -> object:
            @wraps(work)
            def told(*args: Any, **given: Any) -> str:
                try:
                    return work(*args, **given)
                except (runs.Refused, Unavailable) as refusal:
                    raise ToolError(str(refusal)) from None

            about = " ".join((work.__doc__ or "").split())
            return server.tool(
                title=title, description=about, annotations=hints, structured_output=False
            )(told)

        return register

    def planned_first(
        name: str, asked: list[str], site: Path, saved: Callable[[], str], plan: str | None
    ) -> tuple[Copy, dict[str, Any], str | None]:
        """The plan and its code, or, called with that code, what was done and None. `saved` names
        the site as it is, or refuses it: after the download, which can take a while, and again
        just before the change."""
        copy = source.copy()
        state = saved()
        if name == "update_site":
            asked = [*asked, "--from", copy.commit]
        planned = runs.run(copy, *asked, "--dry-run")
        code = runs.code(name, asked, site, copy.commit, copy.edits, state, planned)
        if plan is None:
            return copy, planned, code
        if plan != code or saved() != state:
            raise runs.Refused(
                "Nothing was written: that isn't the plan's code any more, because the site or "
                "MechFrame changed since, or the arguments aren't the same. Call it again without "
                "`plan` for the plan as it is now."
            )
        return copy, runs.run(copy, *asked, writes=True), None

    needs = (
        "Tell the person too what each module in `added` needs from the site's host before it "
        "works in full, such as file storage for photos or a mail account: its guide says, under "
        "its settings."
    )

    def to_agree(code: str) -> str:
        return (
            "Nothing is written yet. Tell the person what this does, and once they agree call it "
            f'again with the same arguments and plan="{code}".'
        )

    @tool(READS, "How to start, and every module")
    def how_to_start() -> str:
        """How to turn a person's wish into a MechFrame site: the picking guide, then every module
        with when to use it and when not, the recipes and the themes. Call it first."""
        return picking(source.copy())

    @tool(READS, "Read a module's guide")
    def read_guide(
        name: Annotated[
            str,
            Field(
                description="A module's id, such as `blog`; or `settings`, every variable the "
                "site itself reads and how to put it on a host; or `themes`, each theme in a "
                "line and what each of its tokens is for."
            ),
        ],
    ) -> str:
        """One module's whole guide: what it does, its settings, its pages, how a site's own code
        works with it, and what it doesn't do. Read it before you add the module or write code
        that touches it."""
        copy = source.copy()
        if name in PAGES:
            said = (copy.root / PAGES[name]).read_text("utf-8")
            return MODULES_AGAIN.sub("A module's own variables are in its guide.\n\n", said)
        for folder in module_dirs(copy.root):
            if folder.name == name:
                return f"{(folder / 'MODULE.md').read_text('utf-8')}\n{_of(copy)}"
        there = ", ".join([*(each.name for each in module_dirs(copy.root)), *PAGES])
        raise runs.Refused(f"There's no module called {name}. There are: {there}.")

    @tool(READS, "Check a site")
    def check_site(site: Site = ".") -> str:
        """What a site has: its modules and their versions, which are behind the newest, which of
        MechFrame's own files were edited, and open security advisories. Changes nothing."""
        where = here.existing(site)
        copy = source.copy()
        found = runs.run(copy, "check", "--site", str(where))
        fine = found.get("exit") == 0
        return _answer(
            (
                "The lock and MechFrame's files are sound, and no serious advisory is open."
                if fine
                else "Something needs a look: see the lists below."
            ),
            found,
            (
                "`edited` are MechFrame's own files that were changed in this site. An update asks "
                "for a merge by hand wherever it changes one too."
                if found.get("edited")
                else ""
            ),
            "`behind` has a newer version: update_site brings it." if found.get("behind") else "",
            _of(copy),
        )

    @tool(WRITES, "Start a site")
    def new_site(
        site: Annotated[
            str,
            Field(
                description="The new site's folder, from the folder this server was started for: "
                "empty, or not there yet. `.` for that folder itself."
            ),
        ],
        name: Annotated[
            str | None, Field(description="The site's name, as visitors read it.")
        ] = None,
        recipe: Annotated[
            str | None, Field(description="A recipe's id, to start with its modules.")
        ] = None,
        theme: Annotated[str | None, Field(description="A theme's name.")] = None,
        twin: Annotated[
            str | None,
            Field(
                description="A second theme's name, dark for a light one or light for a dark one, "
                "so visitors choose. Leave it out for a site with one look."
            ),
        ] = None,
        plan: Plan = None,
    ) -> str:
        """Makes a new site: MechFrame's kernel (sign-in, accounts, the admin), a site around it
        and, with a recipe, that recipe's modules. Plans first."""
        where = here.site(site)
        asked = ["new", str(where)]
        given_flags = {"--name": name, "--recipe": recipe, "--theme": theme, "--twin": twin}
        for flag, given in given_flags.items():
            asked += [f"{flag}={given}"] if given is not None else []
        copy, data, code = planned_first("new_site", asked, where, lambda: "", plan)
        if code is not None:
            return _answer(
                f"The plan: a new site in {where}.",
                data,
                needs if data.get("added") else "",
                to_agree(code),
                _of(copy),
            )
        return _answer(
            f"Made the site in {where}. Put it in Git before anything else ({runs.INTO_GIT}), so "
            "every later change can be taken back. Then run what `next` lists, in that folder, "
            "and read its CLAUDE.md and README.md before you write code there. `settings` are the "
            "variables its modules read: the person fills them in. Once it runs, "
            "`python -m app.owner <email>` prints the person's one-time link to sign in as its "
            "owner.",
            data,
            _of(copy),
        )

    @tool(WRITES, "Add a module")
    def add_module(
        module: Annotated[str, Field(description="The module's id, such as `blog`.")],
        site: Site = ".",
        plan: Plan = None,
    ) -> str:
        """Adds a module to a site, and any others it needs. Plans first. The site's changes must
        be committed in Git."""
        where = here.existing(site)
        asked = ["add", runs.an_id(module), "--site", str(where)]
        copy, data, code = planned_first(
            "add_module", asked, where, partial(runs.saved, where), plan
        )
        if code is not None:
            return _answer(
                f"The plan: add {module} to {where}.", data, needs, to_agree(code), _of(copy)
            )
        return _answer(
            f"Added {module} to {where}. Run what `next` lists, in that folder, then commit it "
            "all. `settings` are the variables it reads: the person fills them in.",
            data,
            _of(copy),
        )

    @tool(REPLACES, "Remove a module")
    def remove_module(
        module: Annotated[str, Field(description="The module's id, such as `blog`.")],
        site: Site = ".",
        plan: Plan = None,
    ) -> str:
        """Takes a module's code out of a site. What people saved with it stays in the database.
        Plans first. The site's changes must be committed in Git."""
        where = here.existing(site)
        asked = ["remove", runs.an_id(module), "--site", str(where)]
        copy, data, code = planned_first(
            "remove_module", asked, where, partial(runs.saved, where), plan
        )
        if code is not None:
            edited = data.get("edited") or data.get("added")
            lost = "The files under `edited` and `added` are the site's own work: they go too."
            return _answer(
                f"The plan: take {module} out of {where}. Its data stays in the database.",
                data,
                lost if edited else "",
                to_agree(code),
                _of(copy),
            )
        return _answer(
            f"Took {module} out of {where}. Its data is still in the database. Take out what the "
            "site's own code used of it, run the site's tests and commit it all.",
            data,
            _of(copy),
        )

    @tool(REPLACES, "Offer light and dark")
    def offer_light_and_dark(
        twin: Annotated[
            str,
            Field(
                description="The second theme's name: dark for a site whose theme is light, or "
                "light for a dark one. `none` goes back to the one theme."
            ),
        ],
        site: Site = ".",
        plan: Plan = None,
    ) -> str:
        """Gives a site a second theme, so its visitors choose light or dark. Plans first. The
        site's changes must be committed in Git."""
        where = here.existing(site)
        asked = ["twin", runs.an_id(twin, "theme's name"), "--site", str(where)]
        copy, data, code = planned_first(
            "offer_light_and_dark", asked, where, partial(runs.saved, where), plan
        )
        if not data.get("files") and data.get("twin") == data.get("was"):
            return f"{where} is that way already. Nothing to do.\n\n{_of(copy)}"
        if code is not None:
            return _answer(
                f"The plan: change which themes {where} has.", data, to_agree(code), _of(copy)
            )
        return _answer(
            f"Changed the themes of {where}. Run what `next` lists, in that folder, then commit it "
            "all.",
            data,
            (
                "The kernel's own header, sign-in pages and admin have the button. A header of the "
                'site\'s own needs `<ColorSchemeButton />` from "@/kernel", and colours it names '
                "itself, not the theme's, need a dark value."
                if data.get("twin")
                else "Take `<ColorSchemeButton />` out of the site's own header if it has one."
            ),
            _of(copy),
        )

    @tool(REPLACES, "Update a site")
    def update_site(
        site: Site = ".",
        only: Annotated[
            list[str] | None,
            Field(
                description="Modules' ids, or `kernel`, to take alone. Leave it out for everything."
            ),
        ] = None,
        merged: Annotated[
            list[str] | None,
            Field(
                description="Files that were in conflict and that you've merged by hand, from the "
                "site's folder."
            ),
        ] = None,
        plan: Plan = None,
    ) -> str:
        """Brings a site up to MechFrame's newest, keeping the site's own work. Plans first. The
        site's changes must be committed in Git."""
        where = here.existing(site)
        mine = merged or []
        asked = ["upgrade", *map(runs.an_id, only or ["all"]), "--site", str(where)]
        for path in mine:
            asked.append(f"--merged={path}")
        copy, data, code = planned_first(
            "update_site", asked, where, partial(runs.saved, where, mine), plan
        )
        clash = bool(data.get("conflicts"))
        if code is not None and _nothing_new(data):
            return f"{where} already has everything there is. Nothing to do.\n\n{_of(copy)}"
        if code is not None:
            held = data.get("held")
            return _answer(
                f"The plan: update {where}.",
                data,
                "Among `files`, `written` and `joined` take MechFrame's change (`joined` with the "
                "site's own beside it). `kept`, `merged` and `same` stay as the site has them.",
                (
                    "`held` says why someone should look before this goes live: tell the person."
                    if held
                    else ""
                ),
                (
                    "`conflicts` are files both the site and MechFrame changed. With any, this "
                    "call writes only their differences to .mechframe/upgrade/ in the site."
                    if clash
                    else ""
                ),
                to_agree(code),
                _of(copy),
            )
        if clash:
            return _answer(
                "Not updated yet: `conflicts` are files both the site and MechFrame changed. The "
                "differences are in .mechframe/upgrade/ in the site, and nothing else changed. "
                "Put each one's change into the site's own file, keeping the site's work, then "
                "call this again with those files in `merged`.",
                data,
                _of(copy),
            )
        return _answer(
            f"Updated {where}. Run what `next` lists, in that folder: it moves the database and "
            "runs the tests. When they pass, commit it all. Nothing is live until the person "
            "deploys it.",
            data,
            _of(copy),
        )

    return server


def serve(folder: Path, source: Source) -> None:
    """Answers over stdin and stdout until the AI tool goes."""
    build(folder, source).run("stdio")
