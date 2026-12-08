"""A message's words (`dev plans/contracts/community.md` §2, The words).

Stored as typed: plain text, 1 to 2,000 characters, a mention as
`<@account id>`. Made HTML per read, as comments' are: escaped, paragraphs at
blank lines, line breaks kept, links linked with `rel="ugc nofollow noopener"`,
and a mention drawn as `@` and the account's name now, marked with the account
(`data-account`, so the page opens its card: DM2); then cleaned by nh3 to those
tags all the same. `plain` gives the words for a notice, an excerpt or a
reference, mentions as names.
"""

from __future__ import annotations

import html as html_lib
import re
import uuid
from collections.abc import Mapping

import nh3

#: At most this many people are mentioned in one message.
MAX_MENTIONS = 10
#: A mention as stored: `<@` an account's id `>`.
MENTION = re.compile(r"<@([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})>")
#: An http(s) link, up to a space or a character that can't end one (comments' own).
LINK = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]}]", re.IGNORECASE)
#: A mention (lowercase, as stored) or a link (any case), whichever comes first.
_TOKEN = re.compile(f"(?P<mention>{MENTION.pattern})|(?P<link>(?i:{LINK.pattern}))")
#: The name a mention of an account that's gone shows.
GONE = "someone"

Names = Mapping[uuid.UUID, str]


def mentions(body: str) -> list[uuid.UUID]:
    """The accounts `body` mentions, each once, in the order first mentioned."""
    return list(dict.fromkeys(uuid.UUID(found) for found in MENTION.findall(body)))


def links_in(body: str) -> int:
    return len(LINK.findall(body))


def _name(names: Names, ident: str) -> str:
    return names.get(uuid.UUID(ident), GONE)


def _mention(names: Names, ident: str) -> str:
    """A mention as `@` and the name now, marked with its account while it's there."""
    account = uuid.UUID(ident)
    if account not in names:
        return f'<span class="mention">@{GONE}</span>'
    return (
        f'<span class="mention" data-account="{account}">@{html_lib.escape(names[account])}</span>'
    )


def _paragraph(text: str, names: Names) -> str:
    out: list[str] = []
    at = 0
    for found in _TOKEN.finditer(text):
        out.append(html_lib.escape(text[at : found.start()]))
        if found.group("mention"):
            out.append(_mention(names, found.group(2)))
        else:
            href = html_lib.escape(found.group("link"), quote=True)
            out.append(f'<a href="{href}" rel="ugc nofollow noopener">{href}</a>')
        at = found.end()
    out.append(html_lib.escape(text[at:]))
    return "<br>".join("".join(out).split("\n"))


def html_of(body: str, names: Names) -> str:
    """The words as HTML, mentions named from `names` and marked with their
    account (an account left out is gone), cleaned by nh3."""
    paragraphs = [each.strip("\n") for each in re.split(r"\n\s*\n", body) if each.strip()]
    made = "".join(f"<p>{_paragraph(each, names)}</p>" for each in paragraphs)
    return nh3.clean(
        made,
        tags={"p", "br", "a", "span"},
        attributes={"a": {"href", "rel"}, "span": {"data-account"}},
        allowed_classes={"span": {"mention"}},
        url_schemes={"http", "https"},
        link_rel=None,
    )


def plain(body: str, names: Names) -> str:
    """The words as text, each mention `@` and a name."""
    return MENTION.sub(lambda found: "@" + _name(names, found.group(1)), body)
