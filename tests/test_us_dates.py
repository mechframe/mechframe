"""A date a person reads is in US order, "December 14, 2026" (SPEC.md section 8;
decision 0107): no code writes one with the day first, or as `2026-12-14` for
the words of a `<time>`. ESLint holds the web's formatters; this reads the rest,
the server's and any date written out in a string."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
    "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec"
)
DAY_FIRST = re.compile(
    # "21 October 2024", written out.
    rf"\b[0-3]?\d (?:{MONTHS}) (?:19|20)\d\d\b"
    # f"{at.day} {at:%B}", and "%d %B".
    r"|\.day\} \{\w[\w.]*:%[Bb]|%-?d %[Bb]"
    # A `<time>` whose words are its ISO day.
    r"|server_copy\.time\([^\n]*%Y-%m-%d"
)
CODE = ("kernel/backend", "kernel/web/src", "modules", "templates/site", "harness")
SKIPPED = {"node_modules", "dist", "tests", "__pycache__"}


def day_first(code: str) -> list[str]:
    """The dates `code` writes with the day first, or as numbers."""
    return [found.group() for found in DAY_FIRST.finditer(code)]


def test_the_guard_sees_each_way_of_writing_one_and_passes_us_order() -> None:
    assert day_first('"in force since 21 October 2024"') == ["21 October 2024"]
    assert day_first('f"{at.day} {at:%B %Y}"')
    assert day_first('when.strftime("%d %b")')
    assert day_first('server_copy.time(at, f"{at:%Y-%m-%d}")')
    assert not day_first('"since October 21, 2024"; f"{day:%B} {day.day}, {day.year}"')
    assert not day_first('filename = f"your-data-{at:%Y-%m-%d}.zip"')


def test_every_date_a_person_reads_is_in_us_order() -> None:
    read = [
        path
        for part in CODE
        for path in (ROOT / part).rglob("*")
        if path.suffix in {".py", ".ts", ".tsx"}
        and not SKIPPED & set(path.relative_to(ROOT).parts)
        and ".test." not in path.name
    ]
    assert len(read) > 300  # the folders are where this looks for them
    found = {
        path.relative_to(ROOT).as_posix(): dates
        for path in read
        if (dates := day_first(path.read_text(encoding="utf-8")))
    }
    assert not found
