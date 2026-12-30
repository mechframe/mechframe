"""What staff read for each reason an email didn't go (contract §2). The reasons
are fixed keys: the kernel's `email.REASONS`, a module's own `EMAIL_SKIPS`, and
`OWN` here, so what a mail provider wrote never reaches the page or the table.
"""

from __future__ import annotations

from kernel import email

#: Why one failed, for each of `email.REASONS` (a test holds the two together).
FAILED = {
    "no_such_address": "The mail server doesn't know this address.",
    "address_refused": "The mail server refused this address, and didn't say it's unknown.",
    "bad_address": "This address has something in it that an email can't be addressed with.",
    "message_refused": "The mail server took the address and refused the email itself.",
    "sender_refused": (
        "The mail server refused the site's own address. Check that its domain is verified "
        "with the mail provider."
    ),
    "sign_in_refused": (
        "The mail server refused the site's login or key. Check the mail variables on the host."
    ),
    "too_many": "The mail server kept putting it off, as it does past a sending limit.",
    "unreachable": "The site couldn't connect to the mail server.",
    "timed_out": "The mail server didn't answer in time, so it may or may not have gone.",
    "not_secure": "The mail server offered no encrypted connection, so the site didn't use it.",
    "server_error": "The mail server had a fault of its own.",
    "restored": (
        "It was waiting when the site was put back from a backup, so it was held rather than "
        "perhaps sent twice."
    ),
    "lost": "The site lost track of this one, so it may or may not have gone.",
    "unknown": "Something went wrong that the site has no better words for.",
}
#: The provider took it, then said it couldn't be sent.
FAILED_LATER = "failed_later"
OWN = {FAILED_LATER: "The mail server took it, then said it couldn't be sent."}

#: Reasons that say nothing of whether the site's mail works: the mail server answered and
#: refused one person's address, or nobody asked it.
SAYS_NOTHING = frozenset({"no_such_address", "address_refused", "bad_address", "restored"})
_NO_LONGER_SAID = "The part of the site that chose not to send it no longer says why."


def why(kind: str, state: str, reason: str | None) -> str | None:
    """The sentence for a row's reason, or None where its standing says it all."""
    if state == "failed":
        key = reason or "unknown"
        return FAILED.get(key) or OWN.get(key) or FAILED["unknown"]
    if state == "skipped":
        return (email.skip_words(kind, reason) if reason else None) or _NO_LONGER_SAID
    return None
