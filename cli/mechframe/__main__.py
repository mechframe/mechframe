"""`python -m mechframe <command>` (K5 contract §2; cli/README.md).

Built: `new` (with `--recipe`, a recipe's modules too), `add`, `remove`, `twin`
(a second theme, so visitors choose light or dark, decision 0148), `create-owner`, `seed`, `catalog`, `check`, and `upgrade` for the kernel, a
module or everything at once (decisions 0053 and 0129; `--dry-run` says what
it would do, so there's no `diff`), and `mcp`, the server an AI tool uses them all
through (decision 0145): the one that needs no checkout.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from mechframe import (
    __version__,
    catalog,
    check,
    download,
    modules,
    new,
    owner,
    seed,
    twin,
    upgrade,
)
from mechframe.source import ROOT


def _root(command: argparse.ArgumentParser) -> None:
    # The checkout to use. Always this one but in the CLI's own tests.
    command.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)


def _plan(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--dry-run", action="store_true", help="say what it would do, and write nothing"
    )
    command.add_argument("--json", action="store_true", help="answer in JSON, for a program")


def _refused(refusal: Exception, as_json: bool) -> int:
    if as_json:
        print(json.dumps({"refused": str(refusal)}, indent=2))
    print(refusal, file=sys.stderr)
    return 2


def _say(as_json: bool, data: dict[str, Any], lines: list[str]) -> None:
    print(json.dumps(data, indent=2) if as_json else "\n".join(lines))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mechframe",
        description="Make MechFrame sites from this checkout and check them against it.",
    )
    parser.add_argument("--version", action="version", version=f"mechframe {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    started = commands.add_parser("new", help="make a site in an empty folder")
    started.add_argument("dir", type=Path, help="the site's folder: empty, or not there yet")
    started.add_argument("--name", help="the site's name (default: the folder's)")
    started.add_argument("--recipe", help="add a recipe's modules too (recipes/<id>.json)")
    started.add_argument(
        "--theme",
        help=f"its theme (default: the recipe's, else {new.DEFAULT_THEME})",
    )
    started.add_argument(
        "--twin",
        help="a second theme, dark for a light one or light for a dark one, so its visitors "
        "choose (`mechframe twin` does the same later)",
    )
    _plan(started)
    _root(started)

    adding = commands.add_parser("add", help="add a module to a site, and any it needs")
    adding.add_argument("id", help="the module's id")
    adding.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    _plan(adding)
    _root(adding)

    owning = commands.add_parser(
        "create-owner", help="make the site's owner: prints a one-time link to set its password"
    )
    owning.add_argument("email", help="the owner's email address")
    owning.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    _root(owning)

    seeding = commands.add_parser(
        "seed", help="load the site's seed data: only with MECHFRAME_ALLOW_SEED=1, never live"
    )
    seeding.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    _root(seeding)

    removing = commands.add_parser("remove", help="remove a module from a site, keeping its tables")
    removing.add_argument("id", help="the module's id")
    removing.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    _plan(removing)
    _root(removing)

    twinned = commands.add_parser(
        "twin", help="give a site a second theme, so its visitors choose light or dark"
    )
    twinned.add_argument(
        "theme",
        help="the second theme: dark for a site whose theme is light, or light for a dark one; "
        f"`{twin.NONE}` goes back to the one",
    )
    twinned.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    _plan(twinned)
    _root(twinned)

    made = commands.add_parser("catalog", help="write catalog.json from every built module")
    made.add_argument("--check", action="store_true", help="only say whether it's current")
    _root(made)

    upgrading = commands.add_parser(
        "upgrade", help="take the kernel's changes, the modules' or both from a Git ref"
    )
    upgrading.add_argument(
        "what",
        nargs="+",
        help="kernel, a module's id (or several), or all: the kernel and every module it has",
    )
    upgrading.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    upgrading.add_argument(
        "--from",
        dest="ref",
        default="main",
        help="the branch, tag or commit to take (default: main)",
    )
    upgrading.add_argument(
        "--base", help="the commit the site was made from, for a lock that doesn't record one"
    )
    upgrading.add_argument(
        "--merged",
        action="append",
        default=[],
        metavar="PATH",
        help="a file both sides changed that you've merged by hand (once for each)",
    )
    upgrading.add_argument(
        "--dry-run", action="store_true", help="say what it would do, and write nothing"
    )
    upgrading.add_argument(
        "--json",
        action="store_true",
        help="answer in JSON: what it brings, what it touches, and why it should wait",
    )
    _root(upgrading)

    checked = commands.add_parser(
        "check", help="what a site edited, what is behind, and which advisories are open"
    )
    checked.add_argument("--site", type=Path, default=Path(), help="the site (default: here)")
    checked.add_argument("--json", action="store_true", help="answer in JSON")
    _root(checked)

    serving = commands.add_parser(
        "mcp", help="the MCP server an AI tool builds sites through; it downloads MechFrame itself"
    )
    serving.add_argument(
        "--folder",
        type=Path,
        default=Path(),
        help="the one folder it may work in: the site's, or the one a site goes in (default: here)",
    )
    serving.add_argument(
        "--follow", metavar="BRANCH", help="MechFrame's branch to take (default: released, or main)"
    )
    serving.add_argument(
        "--checkout", type=Path, help="use this clone of MechFrame as it is, and download nothing"
    )
    return parser


def _serve(args: argparse.Namespace) -> int:
    # Its library isn't one the other commands, or a site, need (requirements-mcp.in).
    try:
        from mechframe import server
    except ModuleNotFoundError as missing:
        if missing.name is None or missing.name.split(".")[0] not in ("mcp", "pydantic"):
            raise
        print(
            "`mechframe mcp` needs the MCP library: install mechframe[mcp], or "
            "requirements-mcp.txt in a checkout.",
            file=sys.stderr,
        )
        return 2
    source: download.Source
    if args.checkout is not None:
        source = download.Checkout(args.checkout)
    else:
        source = download.Download(follow=args.follow)
    server.serve(args.folder, source)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "mcp":
        return _serve(args)
    root: Path = args.root
    if not (root / "kernel" / "kernel.json").is_file():
        print(
            f"There's no MechFrame in {root}: this command works from a checkout of it. Run it "
            "from a clone, or use `python -m mechframe mcp`, which downloads one.",
            file=sys.stderr,
        )
        return 2
    if args.command == "new":
        site = args.dir.resolve()
        try:
            name = site.name if args.name is None else args.name
            made = new.new(
                site,
                name=name,
                theme=args.theme,
                second=args.twin,
                recipe=args.recipe,
                root=args.root,
                dry_run=args.dry_run,
            )
        except (new.Refused, modules.Refused) as refusal:
            return _refused(refusal, args.json)
        _say(args.json, new.as_json(made), new.next_steps(made))
        return 0
    if args.command in ("create-owner", "seed"):
        try:
            if args.command == "seed":
                return seed.seed(args.site.resolve(), root=args.root)
            return owner.create_owner(args.site.resolve(), args.email, root=args.root)
        except owner.Refused as refusal:
            print(refusal, file=sys.stderr)
            return 2
    if args.command in ("add", "remove"):
        site = args.site.resolve()
        try:
            if args.command == "add":
                added = modules.add(site, args.id, root=args.root, dry_run=args.dry_run)
                _say(args.json, modules.added_json(added), modules.added_lines(added))
            else:
                gone = modules.remove(site, args.id, root=args.root, dry_run=args.dry_run)
                _say(args.json, modules.removed_json(gone), modules.removed_lines(gone))
        except modules.Refused as refusal:
            return _refused(refusal, args.json)
        return 0
    if args.command == "twin":
        try:
            turned = twin.turn(
                args.site.resolve(), args.theme, root=args.root, dry_run=args.dry_run
            )
        except twin.Refused as refusal:
            return _refused(refusal, args.json)
        _say(args.json, twin.as_json(turned), twin.lines(turned))
        return 0
    if args.command == "upgrade":
        try:
            outcome = upgrade.run(
                args.site.resolve(),
                args.what,
                root=args.root,
                ref=args.ref,
                base=args.base,
                merged=args.merged,
                dry_run=args.dry_run,
            )
        except upgrade.Refused as refusal:
            if args.json:
                print(json.dumps(upgrade.refusal_json(refusal), indent=2))
            print(refusal, file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(upgrade.as_json(outcome), indent=2))
        else:
            print("\n".join(upgrade.lines(outcome)))
        return outcome.exit_code
    if args.command == "catalog":
        if args.check:
            if catalog.stale(args.root):
                print(f"{catalog.NAME} is stale: run `python -m mechframe catalog`.")
                return 1
            print(f"{catalog.NAME} is current.")
            return 0
        path = catalog.write(args.root)
        print(f"Wrote {path.name}.")
        return 0

    report = check.check(args.site.resolve(), root=args.root)
    if args.json:
        print(json.dumps(report.as_json(), indent=2))
    else:
        print("\n".join(report.lines()))
    return report.exit_code()


if __name__ == "__main__":
    sys.exit(main())
