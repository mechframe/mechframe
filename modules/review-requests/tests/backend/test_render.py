"""The email and its way out (`dev plans/contracts/review-requests.md` §3), and
what the settings refuse."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any
from urllib.parse import quote

import pytest
from pydantic import ValidationError
from review_requests import render, service
from review_requests.schemas import OWN_ROUTE, Settings

from kernel import crypto

GOOGLE = "https://g.page/r/CabcDEF/review"


def _settings(**given: Any) -> Settings:
    return Settings(
        **{
            "google_link": GOOGLE,
            "postal_address": "P.O. Box 12\nBoston, MA 02101",
            **given,
        }
    )


def _parts(cfg: Settings, **given: Any) -> render.Parts:
    values: dict[str, Any] = {
        "site_name": "Bright & Co",
        "name": "Dana <Whitfield>",
        "about": "Kitchen repaint",
        "done_on": date(2027, 3, 4),
        **given,
    }
    return render.parts(cfg, **values)


def test_the_words_the_buttons_and_the_footer() -> None:
    cfg = _settings(other_link="https://www.facebook.com/bright/reviews")
    mail = _parts(cfg)
    text = render.text(mail, "https://site.test/stop")
    assert text.startswith("Hi Dana <Whitfield>,\n\nThank you for choosing Bright & Co.")
    assert f"Review us on Google: {GOOGLE}\n" in text
    assert "Review us on facebook.com: https://www.facebook.com/bright/reviews" in text
    assert "About: Kitchen repaint, March 4, 2027" in text
    assert text.endswith(
        "You're getting this because Bright & Co did some work for you. "
        "This is the last email you'll get about it.\n"
        "Bright & Co, P.O. Box 12, Boston, MA 02101\n"
        "Stop these emails: https://site.test/stop\n"
    )
    html = render.html(mail, "https://site.test/stop")
    assert "Hi Dana &lt;Whitfield&gt;," in html
    assert "<Whitfield>" not in html
    assert f'href="{GOOGLE}"' in html
    assert 'href="https://site.test/stop"' in html
    # Nothing is fetched when it's opened: no picture, script or stylesheet of ours or anyone's.
    assert not any(tag in html for tag in ("<img", "<script", "<link", "url("))


def test_everybody_s_is_the_same_but_for_who_they_are_and_what_was_done() -> None:
    cfg = _settings()
    one = _parts(cfg, name="A", about="Fence")
    two = _parts(cfg, name="B", about="Trim")
    assert one.places == two.places
    assert one.footer == two.footer
    assert one.subject == two.subject
    assert [each.replace("Hi A", "Hi B") for each in one.paragraphs] == list(two.paragraphs)


def test_the_last_line_says_whether_there_s_a_reminder() -> None:
    cfg = _settings(remind=True)
    assert "We'll send one reminder at most." in _parts(cfg).footer[0]
    again = _parts(cfg, reminder=True)
    assert "This is the last email you'll get about it." in again.footer[0]
    assert again.subject == "Reminder: How did it go?"
    assert "A quick reminder" in " ".join(again.paragraphs)


def test_nothing_about_the_work_is_left_out_and_a_named_place_keeps_its_name() -> None:
    cfg = _settings(google_link="", other_link="https://example.com/r", other_name="Angi")
    mail = _parts(cfg, about="")
    assert mail.about == ""
    assert "About:" not in render.text(mail, "x")
    assert "font-size:14px" not in render.html(mail, "x")
    assert [each.name for each in mail.places] == ["Angi"]
    assert service.missing(_settings(google_link="", postal_address=""))[:2] == [
        "link",
        "postal_address",
    ]


def test_a_stop_token_is_the_site_s_own_and_no_other() -> None:
    who = uuid.uuid4()
    token = render.token(who)
    assert render.read_token(token) == who
    # As it is in a link: nothing in it needs escaping there.
    assert quote(token, safe="") == token
    other = render.token(uuid.uuid4())
    for wrong in (
        "",
        "x",
        token[:-1],
        token.upper(),
        f"{token[:70]}{other[70:]}",
        f"{token} ",
        # Sealed by this site, for something else.
        crypto.seal(who.hex),
        crypto.seal(f"review-stop;{who.hex}"),
    ):
        assert render.read_token(wrong) is None
    assert render.headers("https://site.test", token) == {
        "List-Unsubscribe": f"<https://site.test/api/review-requests/webhooks/stop?token={token}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


@pytest.mark.parametrize(
    ("field", "value", "words"),
    [
        ("google_link", "g.page/r/x/review", "Paste the whole link"),
        ("google_link", "http://g.page/r/x", "Paste the whole link"),
        ("google_link", "https://user@g.page/r", "Paste the whole link"),
        ("google_link", "https://localhost/r", "Paste the whole link"),
        ("google_link", "https://g.page/a b", "Paste the whole link"),
        ("google_link", "https://[x", "Paste the whole link"),
        ("other_link", "https://www.yelp.com/biz/bright", "Yelp asks businesses not to ask"),
        ("other_link", "https://m.yelp.co.uk/biz/bright", "Yelp asks businesses not to ask"),
        ("other_name", "Two\nlines", "One line"),
        ("subject", "  ", "Write a subject"),
        ("subject", "Hi ${friend}", "Only ${name} and ${site_name}"),
        ("subject", "Only $5", "Write $$ for a dollar sign"),
        ("message", "\n", "Write a few words"),
        ("message", "A bell\x07", "no control characters"),
        ("wait_days", 61, "less than or equal"),
        ("remind_days", 2, "greater than or equal"),
        ("per_day", 0, "greater than or equal"),
    ],
)
def test_what_the_settings_refuse(field: str, value: Any, words: str) -> None:
    with pytest.raises(ValidationError) as refused:
        Settings(**{field: value})
    assert words in str(refused.value)


def test_what_the_settings_tidy() -> None:
    cfg = Settings(
        google_link=f"  {GOOGLE} ",
        subject=" Thanks, ${name} ",
        message="Hi ${name},\r\n\r\nFrom $$5 \r\n",
        postal_address=" 1 Main St \n\n Boston ",
    )
    assert cfg.google_link == GOOGLE
    assert cfg.message == "Hi ${name},\n\nFrom $$5"
    assert cfg.postal_address == "1 Main St\nBoston"
    mail = _parts(cfg, name="Dana")
    assert mail.subject == "Thanks, Dana"
    assert mail.paragraphs == ("Hi Dana,", "From $5")
    # Off on every new site, and the Settings form can't turn it on.
    assert Settings().on is False
    assert set(OWN_ROUTE) == {"on"}
