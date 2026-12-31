"""The sheet of cards: a PDF for a home printer, ten business cards to a US Letter page, each
3.5 by 2 inches where perforated business-card paper has them (two across, five down). A card
is what the code is for, the code, where to type it, and a QR code that holds the link.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from functools import cache
from pathlib import Path
from typing import Any, Final

from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

#: The most cards in one file: fifty sheets, a few seconds' work.
MOST: Final = 500
A_SHEET: Final = 10

_ACROSS, _DOWN = 2, 5
_WIDE, _HIGH = 3.5 * inch, 2 * inch
_LEFT = (LETTER[0] - _ACROSS * _WIDE) / 2
_BOTTOM = (LETTER[1] - _DOWN * _HIGH) / 2
_PAD = 0.2 * inch
_QR = 1.15 * inch
_INK, _SOFT, _CUT = HexColor("#111111"), HexColor("#555555"), HexColor("#bbbbbb")
_WORDS = "DownloadCodes-Inter-SemiBold"
#: One of the fonts every PDF reader has, each letter as wide as the next.
_CODE = "Courier-Bold"


@cache
def _drawn() -> frozenset[int]:
    """The characters the words' font has, registered once a process."""
    font = TTFont(_WORDS, str(Path(__file__).parent / "fonts" / "Inter-SemiBold.ttf"))
    pdfmetrics.registerFont(font)
    return frozenset(font.face.charToGlyph)


def _fit(words: str, font: str, size: float, wide: float) -> float:
    """`size`, or as much smaller as it takes for the words to fit on one line."""
    width = pdfmetrics.stringWidth(words, font, size)
    return size if width <= wide else size * wide / width


def _qr(canvas: Canvas, value: str, left: float, bottom: float, size: float) -> None:
    code = QRCode(None, QRErrorCorrectLevel.M)
    code.addData(value)
    code.make()
    grid: list[list[bool]] = code.modules
    cell = size / len(grid)
    path = canvas.beginPath()
    for row, line in enumerate(grid):
        start = 0
        while start < len(line):
            end = start
            while end < len(line) and line[end]:
                end += 1
            if end > start:
                path.rect(
                    left + start * cell,
                    bottom + size - (row + 1) * cell,
                    (end - start) * cell,
                    cell,
                )
            start = end + 1
    canvas.setFillColor(_INK)
    canvas.drawPath(path, stroke=0, fill=1)


def _card(canvas: Canvas, left: float, bottom: float, name: str, where: str, value: str) -> None:
    words = left + _PAD + _QR + 0.18 * inch
    wide = left + _WIDE - 0.15 * inch - words
    top = bottom + (_HIGH + _QR) / 2
    _qr(canvas, f"{where}#{value}", left + _PAD, top - _QR, _QR)

    lines = simpleSplit(name, _WORDS, 10.5, wide)
    if len(lines) > 3:
        lines = [*lines[:2], f"{lines[2][:-1].rstrip()}…"]
    canvas.setFont(_WORDS, 10.5)
    for at, line in enumerate(lines):
        canvas.drawString(words, top - 9 - at * 13, line)

    address = where.partition("://")[2]
    canvas.setFillColor(_SOFT)
    canvas.setFont(_WORDS, 7)
    canvas.drawString(words, top - _QR + 31, "Scan it, or type this in at")
    canvas.setFont(_WORDS, _fit(address, _WORDS, 7, wide))
    canvas.drawString(words, top - _QR + 21, address)
    canvas.setFillColor(_INK)
    canvas.setFont(_CODE, _fit(value, _CODE, 15, wide))
    canvas.drawString(words, top - _QR + 2, value)


def _corners(canvas: Canvas) -> None:
    """A small cross where the cards meet, for scissors: perforated paper needs none."""
    canvas.setStrokeColor(_CUT)
    canvas.setLineWidth(0.4)
    for column in range(_ACROSS + 1):
        for row in range(_DOWN + 1):
            x, y = _LEFT + column * _WIDE, _BOTTOM + row * _HIGH
            canvas.line(x - 4, y, x + 4, y)
            canvas.line(x, y - 4, x, y + 4)


def sheet(name: str, where: str, values: Sequence[str]) -> bytes:
    """The cards for these codes; `where` is the page they're typed on, whole."""
    drawn = _drawn()
    # A letter the font hasn't is left out: a box on a card helps nobody.
    said = "".join(each for each in name if each.isspace() or ord(each) in drawn).strip()
    made = io.BytesIO()
    canvas: Any = Canvas(made, pagesize=LETTER, pageCompression=1)
    canvas.setTitle(said or "Download codes")
    for start in range(0, len(values), A_SHEET):
        _corners(canvas)
        for at, value in enumerate(values[start : start + A_SHEET]):
            row, column = divmod(at, _ACROSS)
            left = _LEFT + column * _WIDE
            _card(canvas, left, _BOTTOM + (_DOWN - 1 - row) * _HIGH, said, where, value)
        canvas.showPage()
    canvas.save()
    return made.getvalue()
