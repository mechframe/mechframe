"""The command that makes a test copy (`dev plans/contracts/test-copy.md` §3), run where the
live site's code and variables are:

    python -m test_copy make --into <DATABASE_URL> --owner you@example.com

In a site, `backend` and `backend/modules` are on PYTHONPATH, as its Dockerfile sets.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence

from backups import public as backups

from kernel import Database
from kernel.config import get_config
from test_copy import making


def left_to_do(made: making.Made, owner: str) -> list[str]:
    """What's left for the person who made it, each a sentence or two."""
    steps = [
        "Give it a service of its own, running the code you want to try. DATABASE_URL is the "
        "database you gave, SITE_URL its own address, and SECRET_KEY and ENCRYPTION_KEYS new "
        "ones: the live site's stay on the live site.",
        f"There, run: python -m app.owner {owner}. It prints the link to set your password "
        "with. You're the only real person in it.",
        "It can show the live site's pictures and files: give it the live site's STORAGE_ "
        "variables, with a key that only reads if your store makes one. It never changes those "
        "buckets, so an upload there is refused unless it has buckets of its own.",
        "Keys saved in the live site's admin didn't come along. Its Marketplace takes a Stripe "
        "test key, and no other.",
        "Keep its address to yourself: search engines are told to stay out, and its words are "
        "the live site's. Delete its database when you're done.",
    ]
    if made.unsaid:
        steps.append(
            "These tables came along empty, since no module here says what's in them: "
            f"{', '.join(made.unsaid)}."
        )
    if made.people.left:
        found = ", ".join(
            f"{where} ({rows:,} {'row' if rows == 1 else 'rows'})"
            for where, rows in sorted(made.people.left.items())
        )
        steps.append(
            "The site's own words still hold a real person's email address, as they do on the "
            f"live site: {found}. Look before you show the copy to anyone."
        )
    return steps


async def _make(
    site: Callable[[], backups.Site], *, into: str, owner: str, max_mb: int
) -> making.Made:
    database = Database(get_config().database_url, pool_size=2, max_overflow=0)
    try:
        return await making.make(
            site(), database, into=into, owner=owner, max_mb=max_mb, say=lambda words: print(words)
        )
    finally:
        await database.dispose()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m test_copy",
        description="A private copy of this site to try an update on, its people made up.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("make", help="make a copy in an empty database")
    make.add_argument("--into", required=True, metavar="DATABASE_URL", help="an empty database")
    make.add_argument("--owner", required=True, metavar="EMAIL", help="yours, to sign in with")
    make.add_argument(
        "--max-mb",
        type=int,
        default=making.MAX_MB,
        metavar="MB",
        help="the largest live database to take on: its server needs that much room again",
    )
    return parser


def main(argv: Sequence[str], *, site: Callable[[], backups.Site] = backups.this_site) -> int:
    asked = _parser().parse_args(argv)
    owner = asked.owner.strip()
    try:
        made = asyncio.run(_make(site, into=asked.into, owner=owner, max_mb=asked.max_mb))
    except making.Refused as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2
    people = made.people.accounts
    print(
        f"\nDone: a test copy of {made.of}, {made.rows:,} rows, with "
        f"{people:,} {'account' if people == 1 else 'accounts'} and nobody real but you. Next:\n"
    )
    for number, line in enumerate(left_to_do(made, owner), 1):
        print(f"{number}. {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
