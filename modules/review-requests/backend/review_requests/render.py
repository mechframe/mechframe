"""The email (`dev plans/contracts/review-requests.md` §3): the owner's words,
a button for each place, what it's about, and a footer with the postal address
and the way out.

Everybody's is the same but for their name, what was done for them and their
own Stop link. The HTML is one narrow column with its styles inline and its
colours as values, since a mail app reads no stylesheet and no CSS variable.
Nothing in it is loaded from anywhere, and no link is rewritten to count clicks.
"""

from __future__ import annotations

import html as html_escape
import re
import string
import uuid
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from kernel import crypto
from review_requests.schemas import Settings

STOP_PAGE = "/review-requests/stop"
#: Where a mail app's one click posts: under `webhooks/`, as the kernel lets
#: another site's writes through only there.
STOP_API = "/api/review-requests/webhooks/stop"
ONE_CLICK = "List-Unsubscribe=One-Click"
TEST_MARK = "[Test] "

INK = "#1f2328"
MUTED = "#5b616b"
LINE = "#e4e4e7"
PAPER = "#ffffff"
PAGE = "#f4f4f5"
BUTTON = "#1d4ed8"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

REMINDER = (
    "Hi ${name},\n\n"
    "A quick reminder, in case our last email got buried. If you have a minute, would you leave "
    "us a review? A sentence or two is plenty, good or bad.\n\n"
    "If you already have, thank you. There's nothing more to do."
)


@dataclass(frozen=True)
class Place:
    name: str
    url: str


@dataclass(frozen=True)
class Parts:
    """One email's words, before the way out is added."""

    subject: str
    paragraphs: tuple[str, ...]
    about: str
    places: tuple[Place, ...]
    footer: tuple[str, ...]


def places(cfg: Settings) -> tuple[Place, ...]:
    """Where a review can be written: Google first, then the other place."""
    found = []
    if cfg.google_link:
        found.append(Place("Google", cfg.google_link))
    if cfg.other_link:
        host = (urlsplit(cfg.other_link).hostname or "").removeprefix("www.")
        found.append(Place(cfg.other_name or host, cfg.other_link))
    return tuple(found)


def us_day(day: date) -> str:
    """July 4, 2026."""
    return f"{day:%B} {day.day}, {day.year}"


def parts(
    cfg: Settings, *, site_name: str, name: str, about: str, done_on: date, reminder: bool = False
) -> Parts:
    values = {"name": name, "site_name": site_name}
    message = string.Template(REMINDER if reminder else cfg.message).safe_substitute(values)
    subject = " ".join(string.Template(cfg.subject).safe_substitute(values).split())
    last = (
        "This is the last email you'll get about it."
        if reminder or not cfg.remind
        else "We'll send one reminder at most."
    )
    return Parts(
        subject=(f"Reminder: {subject}" if reminder else subject)[:255],
        paragraphs=tuple(p.strip() for p in re.split(r"\n\s*\n", message) if p.strip()),
        about=f"About: {about}, {us_day(done_on)}" if about else "",
        places=places(cfg),
        footer=(
            f"You're getting this because {site_name} did some work for you. {last}",
            ", ".join(
                part for part in (site_name, *cfg.postal_address.split("\n")) if part.strip()
            ),
        ),
    )


# --- the way out -----------------------------------------------------------------------------

#: What's sealed in one, before the request's id: nothing else the site seals reads as one.
_STOP = "review-stop:"
#: A sealed `_STOP` and an id: letters a link needs no escaping for, and no padding.
_TOKEN = re.compile(r"[A-Za-z0-9_-]{140}")


def token(request_id: uuid.UUID) -> str:
    """What a request's Stop link carries: which one, sealed by the site. Nothing
    is kept for it, and it works for as long as its key is in ENCRYPTION_KEYS."""
    return crypto.seal(f"{_STOP}{request_id.hex}")


def read_token(value: str) -> uuid.UUID | None:
    """The request a link names, or None for one this site didn't seal."""
    if _TOKEN.fullmatch(value) is None:
        return None
    try:
        found = crypto.open(value)
    except crypto.SealError:
        return None
    return uuid.UUID(hex=found.removeprefix(_STOP)) if found.startswith(_STOP) else None


def headers(site_url: str, value: str) -> dict[str, str]:
    """RFC 8058's one-click pair, which only work together."""
    return {
        "List-Unsubscribe": f"<{site_url}{STOP_API}?token={value}>",
        "List-Unsubscribe-Post": ONE_CLICK,
    }


def stop_page(site_url: str, value: str) -> str:
    return f"{site_url}{STOP_PAGE}?token={value}"


# --- the two parts ---------------------------------------------------------------------------


def text(mail: Parts, stop: str) -> str:
    lines = [*mail.paragraphs, *(f"Review us on {each.name}: {each.url}" for each in mail.places)]
    if mail.about:
        lines.append(mail.about)
    lines.append("-" * 40)
    lines.append("\n".join([*mail.footer, f"Stop these emails: {stop}"]))
    return "\n\n".join(lines) + "\n"


def _e(value: str) -> str:
    return html_escape.escape(value, quote=True)


def html(mail: Parts, stop: str) -> str:
    words = "".join(
        f'<p style="margin:0 0 16px;">{_e(each).replace(chr(10), "<br>")}</p>'
        for each in mail.paragraphs
    )
    buttons = "".join(
        f'<p style="margin:0 0 12px;"><a href="{_e(each.url)}" style="display:inline-block;'
        f"padding:12px 20px;border-radius:6px;background-color:{BUTTON};color:{PAPER};"
        f'font-weight:600;text-decoration:none;">Review us on {_e(each.name)}</a></p>'
        for each in mail.places
    )
    about = (
        f'<p style="margin:16px 0 0;font-size:14px;color:{MUTED};">{_e(mail.about)}</p>'
        if mail.about
        else ""
    )
    footer = "".join(f'<p style="margin:0 0 8px;">{_e(each)}</p>' for each in mail.footer)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        f"<title>{_e(mail.subject)}</title></head>"
        f'<body style="margin:0;padding:0;background-color:{PAGE};">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        f'style="background-color:{PAGE};"><tr><td align="center" style="padding:24px 12px;">'
        '<table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" '
        f'style="width:100%;max-width:560px;background-color:{PAPER};border-radius:8px;">'
        f'<tr><td style="padding:28px 32px 20px;font-family:{FONT};font-size:16px;'
        f'line-height:1.6;color:{INK};">{words}{buttons}{about}</td></tr>'
        f'<tr><td style="padding:16px 32px 24px;font-family:{FONT};font-size:13px;'
        f'line-height:1.5;color:{MUTED};border-top:1px solid {LINE};">{footer}'
        f'<p style="margin:0;"><a href="{_e(stop)}" style="color:{MUTED};'
        'text-decoration:underline;">Stop these emails</a></p></td></tr>'
        "</table></td></tr></table></body></html>"
    )
