"""What's wrong, in words, for the page and the emails alike, and what puts it right.
Dates as Americans write them: whoever reads them is the site's own staff."""

from __future__ import annotations

from datetime import datetime
from typing import Final, Protocol
from urllib.parse import unquote, urlsplit

#: What a person does about each.
_FIX: Final = {
    "down": "Look at the host's own dashboard first: the site may have stopped, or the host may be having trouble.",
    "no_site": "Look at the domain's DNS, and whether the domain was renewed.",
    "certificate": "The host renews certificates by itself. Look at its page for the domain, where it says why this one wasn't.",
    "slow": "Look at the host's dashboard: the site may be short of memory, or its database busy.",
    "breaks": "The site's own log on the host says why. If it began just after an update, go back to the version before.",
    "gone": "If the page moved, change what's watched here. If it didn't, put it back.",
    "loops": "An address sends visitors on to another that sends them back. Look at the redirects, on the site and at the host.",
    "blank": "The page opens with nothing on it. If it began just after an update, go back to the version before.",
    "turned_away": "The site asks for a sign-in, or its firewall takes the check for a robot. Let “MechFrame site watch” in.",
    "elsewhere": "If that's meant, watch the other address. If it isn't, look at the domain's DNS and who can change it.",
    "unclear": "Open it yourself. Its certificate may be missing a part, which some programs stop at and browsers don't.",
    "private": "Only addresses on the public internet can be watched.",
    "files": "The page may come up without its looks, or not work. It often means an update was only half put up: put it up again.",
    "failed": "Try it on the site yourself. The site's own log says what went wrong.",
    "certificate_soon": "The host should have renewed it by now. Look at its page for the domain.",
    "domain_soon": "Renew it where it was bought. If it renews by itself, check the card on file there: some do it only on the last day.",
}


class Thing(Protocol):
    """A check, as far as words go."""

    kind: str
    key: str
    label: str
    why: str | None
    status: int | None
    detail: str | None
    until: datetime | None


def _short(words: str, most: int = 90) -> str:
    line = "".join(each if each.isprintable() else " " for each in words)
    return line if len(line) <= most else line[: most - 1] + "…"


def _file(address: str | None) -> str:
    """A file as a person reads it: its path, without what's after the `?`."""
    return _short(unquote(urlsplit(address or "").path)) or "a script or a style"


def date(when: datetime) -> str:
    return f"{when:%B} {when.day}, {when.year}"


def name(thing: Thing) -> str:
    """What a person calls it, to begin a sentence with."""
    if thing.kind in ("page", "files"):
        return "The home page" if thing.key == "/" else f"The page {_short(unquote(thing.key))}"
    return {"certificate": "The certificate", "domain": f"The domain {thing.label}"}.get(
        thing.kind, thing.label
    )


def _in_days(until: datetime, now: datetime | None) -> str:
    if now is None:
        return f"runs out on {date(until)}"
    days = (until - now).days
    if until <= now:
        return f"ran out on {date(until)}"
    if days == 0:
        return f"runs out on {date(until)}, " + (
            "today" if until.date() == now.date() else "in less than a day"
        )
    return f"runs out on {date(until)}, in " + ("1 day" if days == 1 else f"{days} days")


def says(thing: Thing, now: datetime | None) -> str | None:
    """One sentence on what's wrong with it, or None when nothing is. `now` has it say
    in how many days something runs out: None for words that are kept."""
    if thing.why is None:
        return None
    who, status = name(thing), f" (error {thing.status})" if thing.status else ""
    if thing.why in ("runs_out", "runs_out_soon"):
        return f"{who} {_in_days(thing.until, now)}." if thing.until else f"{who} runs out soon."
    return {
        "down": f"{who} doesn't answer.",
        "no_site": f"{who} can't be found: there's no site at its address.",
        "certificate": f"{who} can't be opened: browsers stop at its certificate.",
        "slow": f"{who} takes longer than 20 seconds.",
        "breaks": f"{who} doesn't open: the site answers with an error{status}.",
        "gone": f"{who} isn't there any more{status}.",
        "loops": f"{who} goes round in circles and never opens.",
        "blank": f"{who} comes up blank.",
        "turned_away": f"{who} turned the check away{status}.",
        "elsewhere": f"{who} goes to another site, {thing.detail or 'somewhere else'}.",
        "unclear": f"{who} couldn't be opened from here. A browser might.",
        "private": f"{who} isn't on the public internet.",
        "files": f"{who} opens, but a part of it doesn't load: {_file(thing.detail)}.",
        "failed": f"{who} doesn't work.",
    }.get(thing.why, f"{who} doesn't work.")


def fix(kind: str, why: str | None) -> str | None:
    """What puts it right."""
    if why is None:
        return None
    return _FIX.get(f"{kind}_soon" if why.startswith("runs_out") else why)


def lasted(began: datetime, ended: datetime) -> str:
    """How long something was broken: "4 minutes", "2 hours and 10 minutes", "3 days"."""
    minutes = max(1, round((ended - began).total_seconds() / 60))
    days, hours = minutes // 1440, minutes // 60

    def some(count: int, what: str) -> str:
        return f"{count} {what}" if count == 1 else f"{count} {what}s"

    if days >= 2:
        return some(days, "day")
    if hours >= 1:
        rest = minutes - hours * 60
        return some(hours, "hour") + (f" and {some(rest, 'minute')}" if rest else "")
    return some(minutes, "minute")
