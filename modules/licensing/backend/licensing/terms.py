"""The agreement: its template filled, hashed and made a PDF
(`dev plans/contracts/licensing.md` §2, decision 0118).

A template is words with `{{ field }}` where a sale's own facts go. Staff edit
it, so it's filled by name and never run: no template language, no
expressions. A field nobody knows, a missing one, or a stray `{{` fails here
(`TemplateProblem`) rather than printing a blank, or a brace, into a contract.
The fields are filled in one pass, so a buyer's name is never read as a field,
and a value holds no line break, so it can't add a clause.

Only a lawyer writes the terms: what's left for them is marked `[LAWYER: ...]`,
and a template holding a mark is `unfinished`, never sold. `SKELETON` is the
one the module starts with.

The words are what the buyer accepts: `digest` is their SHA-256, the same at
checkout and on the license sold. The license's id and its day aren't known
until it's paid, so they're on the PDF around the words, not in them.
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
import secrets
import unicodedata
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

#: What a template may name, and what each is, for the admin's list of them.
FIELDS: dict[str, str] = {
    "licensor": "Who sells the license: the seller's name on Payments",
    "licensee_name": "The buyer's legal name",
    "artist_name": "The name the buyer performs as",
    "work_title": "The beat's title",
    "producers": "The people the beat's shares name",
    "tier": "The license's name, such as Premium",
    "files": "The files it comes with, such as WAV and stems",
    "price": "What the buyer pays, such as $99.99",
    "exclusive": "Exclusive or Non-exclusive",
    "splits": "Who has which share of the writing",
    "credit_line": "How the beat is credited",
}
#: On one line, so filling it never joins two.
FIELD = re.compile(r"\{\{[^\S\r\n]*([a-z_]+)[^\S\r\n]*\}\}")
#: A mark for the lawyer, however it's spaced or cased.
MARK = re.compile(r"\[\s*LAWYER\s*:", re.IGNORECASE)
LICENSE_ID = re.compile(r"LIC(-[A-Z2-7]{4}){4}")

SKELETON = """## Parties
This agreement is between {{ licensor }} ("Licensor") and {{ licensee_name }}, performing as {{ artist_name }} ("Licensee").

## Work
"{{ work_title }}", produced by {{ producers }}.

## License
{{ tier }}, {{ exclusive }}. Files: {{ files }}. Price: {{ price }}.
[LAWYER: the grant for this license, and what an exclusive one does to the licenses sold before it, which stand.]

## Use
This license sets no limit on streams, copies sold, music videos or performances.
Film, television, advertising and games need a license of their own: ask through the request form.
[LAWYER: confirm these two lines, and word the restrictions: resale of the beat, samples, Content ID.]

## Term
[LAWYER: the term. The licenses are sold with no end date.]

## Credit
The Licensee credits the work as "{{ credit_line }}".

## Ownership and publishing
Writing shares: {{ splits }}.
[LAWYER: who owns the master and the composition, and how the shares are registered.]

## Refunds and ending
[LAWYER: a refund in full ends this license. Word that, and any other way it ends.]

## Law
[LAWYER: the governing law and where disputes are heard.]
"""

#: What a template starts a heading's line with.
HEADING = "## "

_FONTS = Path(__file__).parent / "fonts"
_REGULAR, _BOLD = "Licensing-Inter", "Licensing-Inter-SemiBold"
_INK, _MUTED = HexColor("#111111"), HexColor("#555555")


class TemplateProblem(ValueError):
    """What's wrong with a template, or a value for it, in words staff can act on."""


def _lines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def check(text: str) -> None:
    """Refuses a template with a field nobody knows, or braces that aren't a field."""
    for name in FIELD.findall(text):
        if name not in FIELDS:
            raise TemplateProblem(f"There's no field called {name}.")
    rest = FIELD.sub("", text)
    for mark in ("{{", "}}", "{%", "%}"):
        if mark in rest:
            raise TemplateProblem(f"{mark} is only for a field, such as {{{{ licensee_name }}}}.")


def unfinished(text: str) -> bool:
    """Whether a lawyer still has words to write in it."""
    return MARK.search(text) is not None


def one_line(value: str) -> bool:
    """Whether `value` stays on one line: no break, tab or control character."""
    return not any(unicodedata.category(each) in ("Cc", "Zl", "Zp") for each in value)


def render(text: str, values: Mapping[str, str]) -> str:
    """The template's words with the sale's facts in them."""
    check(text)

    def fill(found: re.Match[str]) -> str:
        name = found[1]
        value = values.get(name, "").strip()
        if not value:
            raise TemplateProblem(f"The agreement needs {name}, and there's none.")
        if not one_line(value):
            raise TemplateProblem(f"{name} has to stay on one line.")
        if missing := undrawable(value):
            raise TemplateProblem(f"{name} has characters the PDF can't print: {missing}")
        return value

    template = _lines(text)
    made = FIELD.sub(fill, template)
    # Every value is one line, so the two have the same lines.
    for before, after in zip(template.split("\n"), made.split("\n"), strict=True):
        if _heading(after) and not _heading(before):
            raise TemplateProblem("A field's words would read as a heading.")
    whole = unicodedata.normalize("NFC", made)
    # A value's first mark can join the template's letter before it into another.
    if missing := undrawable(whole):
        raise TemplateProblem(f"The agreement has characters the PDF can't print: {missing}")
    return whole


def _heading(line: str) -> bool:
    return line.lstrip().startswith(HEADING)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_license_id() -> str:
    """80 random bits, readable in groups of four: not to be guessed or counted."""
    raw = base64.b32encode(secrets.token_bytes(10)).decode("ascii")
    return "LIC-" + "-".join(raw[start : start + 4] for start in range(0, 16, 4))


# --- the PDF --------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _fonts() -> TTFont:
    """The two weights registered once a process; answers the regular one."""
    regular = TTFont(_REGULAR, str(_FONTS / "Inter-Regular.ttf"))
    pdfmetrics.registerFont(regular)
    pdfmetrics.registerFont(TTFont(_BOLD, str(_FONTS / "Inter-SemiBold.ttf")))
    return regular


def undrawable(text: str) -> str:
    """The characters of `text` the PDF's font has no shape for, each once: a
    contract never prints a box where a name should be."""
    drawn = _fonts().face.charToGlyph
    missing: dict[str, None] = {}
    for each in unicodedata.normalize("NFC", text):
        if not each.isspace() and ord(each) not in drawn:
            missing[each] = None
    return "".join(missing)


def _style(
    name: str,
    *,
    font: str = _REGULAR,
    size: float = 10,
    leading: float = 15,
    color: Color = _INK,
    before: float = 0,
    after: float = 8,
) -> ParagraphStyle:
    return ParagraphStyle(
        name,
        fontName=font,
        fontSize=size,
        leading=leading,
        textColor=color,
        spaceBefore=before,
        spaceAfter=after,
    )


def pdf(text: str, *, license_id: str, issued: str, check_url: str) -> bytes:
    """The words as sold, with the license's id, its day, where to check it and
    the words' hash. Everything is escaped: ReportLab reads markup in a
    paragraph, and a name must never be markup."""
    _fonts()
    title = _style("title", font=_BOLD, size=18, leading=24, after=10)
    heading = _style("heading", font=_BOLD, size=12, leading=16, before=8, after=4)
    body = _style("body")
    small = _style("small", size=8.5, leading=13, color=_MUTED, after=2)
    story: list[Any] = [
        Paragraph("License agreement", title),
        Paragraph(f"License {escape(license_id)}, issued {escape(issued)}", small),
        Paragraph(f"Check it at {escape(check_url)}", small),
        Spacer(1, 12),
    ]
    # A paragraph runs until an empty line or the next heading, as `_heading` knows one.
    words: list[str] = []
    for line in [*text.strip().split("\n"), ""]:
        if words and (_heading(line) or not line.strip()):
            story.append(Paragraph("<br/>".join(words), body))
            words = []
        if _heading(line):
            story.append(Paragraph(escape(line.lstrip().removeprefix(HEADING)), heading))
        elif line.strip():
            words.append(escape(line))
    story += [
        Spacer(1, 12),
        Paragraph(f"SHA-256 of these words: {digest(text)}", small),
    ]

    def foot(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont(_REGULAR, 8)
        canvas.setFillColor(_MUTED)
        canvas.drawString(inch, 0.6 * inch, license_id)
        canvas.drawRightString(LETTER[0] - inch, 0.6 * inch, f"Page {document.page}")
        canvas.restoreState()

    made = io.BytesIO()
    SimpleDocTemplate(
        made,
        pagesize=LETTER,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=inch,
        bottomMargin=inch,
        title=f"License agreement {license_id}",
        author="",
    ).build(story, onFirstPage=foot, onLaterPages=foot)
    return made.getvalue()
