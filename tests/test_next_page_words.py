"""A list whose next page can't be read says so, and keeps the rows it has.

A query's `error` is set by a failed next page as well as by a failed first one.
Lists that drew their whole-list note for either took every row away when "Load
more" failed, and blamed the list; two said nothing at all. TanStack Query says
which it was (`isFetchNextPageError`), so whatever asks for the next page reads it.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASKS = re.compile(r"\b(\w+)\.fetchNextPage\(")


def test_whatever_asks_for_the_next_page_says_when_it_does_not_come() -> None:
    webs = [ROOT / "kernel" / "web" / "src", *sorted((ROOT / "modules").glob("*/web"))]
    files = [file for web in webs for file in sorted(web.rglob("*.tsx"))]
    asking = {
        (file.relative_to(ROOT).as_posix(), query)
        for file in files
        if ".test." not in file.name
        for query in ASKS.findall(file.read_text(encoding="utf-8"))
    }
    assert len(asking) > 30, "the lists aren't where this test looks"

    silent = sorted(
        f"{name}: {query}"
        for name, query in asking
        if f"{query}.isFetchNextPageError" not in (ROOT / name).read_text(encoding="utf-8")
    )
    assert silent == []
