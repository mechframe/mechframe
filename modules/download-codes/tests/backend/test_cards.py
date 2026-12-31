"""The sheet of cards, read back: how many pages, what each card says, and a name the font
can't draw all of."""

from __future__ import annotations

import io
import uuid

import pypdf
import pytest
from download_codes import cards, codes, service

from .conftest import Desk

WHERE = "https://a-rather-long-name-for-a-band.example/code"


def _pages(made: bytes) -> list[str]:
    return [page.extract_text() for page in pypdf.PdfReader(io.BytesIO(made)).pages]


def test_ten_a_page_each_with_its_code_and_where_to_type_it() -> None:
    values = [codes.make() for _ in range(13)]
    first, second = _pages(cards.sheet("Night Drive, the CD", WHERE, values))
    assert [value for value in values if value in first] == values[:10]
    assert [value for value in values if value in second] == values[10:]
    assert first.count("Night Drive, the CD") == 10
    assert first.count(WHERE.removeprefix("https://")) == 10


def test_a_long_name_ends_in_three_lines_and_what_cant_be_drawn_is_left_out() -> None:
    [page] = _pages(cards.sheet("Noche café 🎧 " + "very " * 30, WHERE, [codes.make()]))
    assert "Noche café" in page
    assert "🎧" not in page
    assert "…" in page
    assert _pages(cards.sheet("🎧", WHERE, [codes.make()]))


@pytest.mark.db
async def test_a_shared_code_fills_a_sheet_and_too_many_is_the_shops_job(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = await desk.make(shared=True, count=1000)
    _, site, values = await desk.run(service.printed, uuid.UUID(shared["id"]), by=desk.staff)
    assert values == [shared["code"]] * 10
    assert shared["link"] == f"{site}/code#{shared['code']}"
    assert shared["prints"] is True

    monkeypatch.setattr(cards, "MOST", 2)
    many = await desk.make(count=3)
    assert (many["prints"], many["code"], many["link"]) == (False, None, None)
    refused = await desk.refused(service.printed, uuid.UUID(many["id"]), by=desk.staff)
    assert refused == "download-codes.too_many"
