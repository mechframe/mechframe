"""The agreement's words and its PDF (`dev plans/contracts/licensing.md` §2, §7):
a template filled strictly, never run as code; one a lawyer hasn't finished
never sold; the same words, the same hash; and a PDF that says what was sold."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from licensing import service, terms
from licensing.schemas import Settings
from pydantic import ValidationError
from pypdf import PdfReader

VALUES = {
    "licensor": "Vibrant Mindz",
    "licensee_name": "Zoë Łukasz",
    "artist_name": "DJ Ωmega",
    "work_title": "Night Drive",
    "producers": "Big Haas",
    "tier": "Basic",
    "files": "WAV",
    "price": "$49.99",
    "exclusive": "Non-exclusive",
    "splits": "Artist 50%, Big Haas 50%",
    "credit_line": "prod. by Vibrant Mindz",
}


def _words(pdf: bytes) -> str:
    pages = PdfReader(io.BytesIO(pdf)).pages
    return re.sub(r"\s+", " ", " ".join(page.extract_text() for page in pages))


def test_a_template_is_filled_with_the_sales_facts() -> None:
    text = terms.render('{{ licensee_name }} licenses "{{work_title}}" ({{ tier }}).', VALUES)
    assert text == 'Zoë Łukasz licenses "Night Drive" (Basic).'


def test_a_missing_field_fails_rather_than_printing_a_blank() -> None:
    short = {name: value for name, value in VALUES.items() if name != "price"}
    with pytest.raises(terms.TemplateProblem, match="price"):
        terms.render("Paid: {{ price }}", short)


@pytest.mark.parametrize(
    "text",
    [
        "{{ nobody }}",
        "{{ licensee_name.__class__ }}",
        "{{ 7 * 7 }}",
        "{% for x in y %}",
        "{{ tier",
        "tier }}",
    ],
)
def test_a_template_holds_only_the_known_fields_and_never_code(text: str) -> None:
    with pytest.raises(terms.TemplateProblem):
        terms.check(text)


def test_a_dollar_amount_and_a_single_brace_are_only_words() -> None:
    assert terms.render("$100 {as is} 50%", VALUES) == "$100 {as is} 50%"


def test_a_value_is_never_read_as_a_field() -> None:
    values = VALUES | {"licensee_name": "{{ price }}"}
    assert terms.render("By {{ licensee_name }}", values) == "By {{ price }}"


@pytest.mark.parametrize("name", ["Ada\n\n## Grant\nEverything", "Ada\r## Grant", "Ada\u2028Grant"])
def test_a_buyers_name_cant_add_a_clause(name: str) -> None:
    with pytest.raises(terms.TemplateProblem, match="licensee_name"):
        terms.render("By {{ licensee_name }}", VALUES | {"licensee_name": name})


@pytest.mark.parametrize("mark", ["[LAWYER: the grant]", "[lawyer: x]", "[ LAWYER : x]"])
def test_a_template_with_a_lawyers_mark_is_unfinished(mark: str) -> None:
    assert terms.unfinished(f"## Grant\n{mark}")
    assert not terms.unfinished("## Grant\nAsk your lawyer: we did.")


def test_the_starting_agreement_is_unfinished_and_names_no_cap() -> None:
    terms.check(terms.SKELETON)
    assert terms.unfinished(terms.SKELETON)
    text = terms.render(terms.SKELETON, VALUES)
    assert not re.search(r"\d[\d,]*\s*(streams|copies|videos|shows|performances)", text, re.I)
    assert "no limit" in text.lower()


def test_the_hash_is_of_the_words_whatever_the_line_endings() -> None:
    one = terms.render("## Grant\r\nWords", VALUES)
    two = terms.render("## Grant\nWords", VALUES)
    assert one == two
    assert terms.digest(one) == terms.digest(two)
    assert re.fullmatch(r"[0-9a-f]{64}", terms.digest(one))
    assert terms.digest(one) != terms.digest(one + " ")


def test_a_license_id_is_eighty_random_bits_in_groups() -> None:
    made = {terms.new_license_id() for _ in range(500)}
    assert len(made) == 500
    assert all(terms.LICENSE_ID.fullmatch(each) for each in made)


def test_the_pdf_says_what_was_sold() -> None:
    text = terms.render(terms.SKELETON, VALUES)
    made = terms.pdf(
        text,
        license_id="LIC-ABCD-EFGH-2345-6723",
        issued="December 28, 2026",
        check_url="https://site.test/license/LIC-ABCD-EFGH-2345-6723",
    )
    assert made.startswith(b"%PDF-")
    words = _words(made)
    for wanted in (
        "LIC-ABCD-EFGH-2345-6723",
        "Night Drive",
        "Basic",
        "Zoë Łukasz",
        "DJ Ωmega",
        "December 28, 2026",
    ):
        assert wanted in words
    # Every word of the agreement, whatever lines it's broken into.
    for block in text.split("\n\n"):
        for line in block.splitlines():
            said = re.sub(r"\s+", " ", line.removeprefix("## ")).strip()
            assert said in words
    # The long hash may wrap: compare it without the line's break.
    assert terms.digest(text) in words.replace(" ", "")


def test_the_pdf_prints_markup_as_words_and_fetches_nothing() -> None:
    hostile = 'Ada <img src="https://evil.test/x.png"/> & <b>Co</b>'
    text = terms.render("By {{ licensee_name }}", VALUES | {"licensee_name": hostile})
    made = terms.pdf(text, license_id="LIC-A", issued="today", check_url="https://site.test/x")
    assert "evil.test/x.png" in _words(made)
    assert "<b>Co</b>" in _words(made)


def test_letters_the_pdf_cant_draw_are_named() -> None:
    assert terms.undrawable("Zoë Łukasz, Дмитрий, Ωmega") == ""
    assert terms.undrawable("Ada 山田 山") == "山田"


def test_a_fact_the_pdf_cant_print_makes_no_agreement() -> None:
    with pytest.raises(terms.TemplateProblem, match="licensor"):
        terms.render("From {{ licensor }}", VALUES | {"licensor": "山田 Music"})


@pytest.mark.parametrize("line", ["Prod. by\nAda", "Prod.\u2028Ada", "Prod.\tAda", "山田"])
def test_a_credit_line_no_agreement_can_print_isnt_saved(line: str) -> None:
    with pytest.raises(ValidationError):
        Settings(credit_line=line)
    assert Settings(credit_line=" Prod. by Zoë ").credit_line == "Prod. by Zoë"


def test_a_long_agreement_takes_as_many_pages_as_it_needs() -> None:
    text = "\n\n".join(f"## Clause {n}\n" + "Words of the clause. " * 40 for n in range(30))
    made = terms.pdf(text, license_id="LIC-A", issued="today", check_url="https://site.test/x")
    assert len(PdfReader(io.BytesIO(made)).pages) > 3
    assert "Clause 29" in _words(made)


@pytest.mark.parametrize("text", ["{{ licensee_name }} agrees.", "Terms\n\n  {{ licensee_name }}"])
@pytest.mark.parametrize("name", ["## Ada", " ## Ada"])
def test_only_the_templates_own_marks_make_a_heading(text: str, name: str) -> None:
    with pytest.raises(terms.TemplateProblem, match="heading"):
        terms.render(text, {**VALUES, "licensee_name": name})


def test_a_heading_may_still_hold_a_fact() -> None:
    made = terms.render("## {{ work_title }}\n\nWords.", {**VALUES, "work_title": "#1"})
    assert made == "## #1\n\nWords."


@pytest.mark.parametrize(
    "text",
    ["Words.\n\n  ## Grant\nTerms.", "Words.\n## Grant\nTerms.", "## Grant\n## Term\nTerms."],
    ids=["indented", "right under a line", "two in a row"],
)
def test_the_pdf_draws_every_heading_the_template_marks(text: str) -> None:
    """What `render` takes for a heading, the PDF does too, or it prints the marks (#319 review)."""
    made = _words(
        terms.pdf(text, license_id="LIC-A", issued="today", check_url="https://site.test/x")
    )
    assert "Grant" in made
    assert "Terms." in made
    assert "##" not in made


def test_the_words_are_kept_composed_the_templates_own_too() -> None:
    # The font has the letter, not the loose accent, so what's stored is what's drawn.
    loose = "Cafe" + chr(0x301)
    made = terms.render(loose + " and {{ licensee_name }}", {**VALUES, "licensee_name": loose})
    assert made == "Caf" + chr(0xE9) + " and Caf" + chr(0xE9)


@pytest.mark.parametrize("mark", ["{{\nlicensee_name\n}}", "{{ licensee_name\r\n}}"])
def test_a_field_split_over_lines_is_refused_when_its_saved(mark: str) -> None:
    # CodeRabbit on #319: it was saved, and every agreement made from it was a 500.
    with pytest.raises(terms.TemplateProblem, match="only for a field"):
        terms.check(f"Sold to {mark}.")


def test_a_name_that_joins_the_templates_words_is_still_printable() -> None:
    # CodeRabbit on #319: each part had its letters, and the two together made one the font lacks.
    stroke = chr(0x338)
    assert terms.undrawable(stroke + "Ada") == ""
    with pytest.raises(terms.TemplateProblem, match="can't print"):
        terms.render("For <{{ licensee_name }}>", VALUES | {"licensee_name": stroke + "Ada"})


@pytest.mark.parametrize(
    ("amount", "currency", "said"),
    [
        (4999, "usd", "$49.99"),
        (4999, "eur", "49.99 EUR"),
        (4999, "jpy", "4,999 JPY"),
        # Stripe still takes these two in hundredths, though neither has any.
        (500000, "ugx", "5,000.00 UGX"),
        (500000, "isk", "5,000.00 ISK"),
    ],
)
def test_a_price_is_said_in_its_currencys_own_units(amount: int, currency: str, said: str) -> None:
    # CodeRabbit on #319: an agreement for 4,999 yen said 49.99 JPY.
    assert service.money(amount, currency) == said


def test_the_staff_pages_know_the_same_currencies_without_hundredths() -> None:
    # CodeRabbit on #327: the pages saved 500 yen as 50,000. They keep their own list.
    web = (Path(__file__).parents[2] / "web" / "admin.ts").read_text(encoding="utf-8")
    listed = re.search(r"WHOLE_CURRENCIES[^=]*= new Set\(\[(.*?)\]\)", web, re.S)
    assert listed is not None
    assert set(re.findall(r'"([a-z]{3})"', listed[1])) == service.WHOLE_CURRENCIES
