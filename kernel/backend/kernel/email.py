"""Mail out of the kernel (SPEC.md sections 6 and 14; decisions 0013 and 0033).

`send(template, to, context)` is how a module, the kernel or a job sends mail:

- **Templates.** A `Template` holds a subject, a text body and an optional
  HTML body in `string.Template` syntax (`$name`, `${name}`; `$$` for a dollar
  sign). A module declares its own, named `<module id>.<name>`, on
  `InstalledModule(emails=...)`; a site rewords any of them through
  `create_app(emails=...)`, using only the placeholders the original uses.
  `create_app` checks both and refuses to start on a bad one.
- **Rendering.** Every template also gets `site_name` and `site_url`. In the
  subject, each value is folded onto one line; in the HTML, each is
  HTML-escaped; the text body takes them as they are. A missing value is
  ValueError naming the template and the placeholder, never a value.
- **The adapter** is the site's `Mailer` (`kernel.mail_adapters`: SMTP
  first, Resend only on a host that blocks SMTP), behind `Checked`. `create_app` installs it and the
  templates for `send`; a worker calls `install` itself. A failed delivery is
  `MailError`, which says whether trying again can help.
- **Queueing** (decision 0035). `queue(db, template, to, context)` renders now
  and adds a `kernel.send_mail` job to the caller's transaction, sealed
  (`kernel.jobs`): the mail goes out only if the change commits, and a
  provider's hiccup is retried (`MailError.retryable`, after `retry_after`),
  while a refusal ends it. The kernel's own mails go this way; `send` stays
  for a job or a script that sends now.
- **What became of each** (hook 14, decision 0128). Every message has a kind,
  its template's name or the one `queue_message` is given (`other` without
  one), and a module's `mail.py` may give a `Watch`, told as each is asked
  for, ends, is skipped on purpose (`skipped`) or is spoken of later by the
  provider (`outcome`). It hears an address, a kind, times and a reason from a
  fixed list, never a subject or a word, and it can't stop or repeat an email.
- **The last look** (decision 0159). A module's `emails.py` may give
  `EMAIL_CHECKS`, a `Check` by kind, asked just before each try to send one,
  the module on or off: whether the person still wants it. Its answer, one of
  the module's `EMAIL_SKIPS`, ends the email unsent, and that's no failure. The
  kernel asks the same of its own notices (`kernel.notifications`).

- `Mailer`: `async send(to, subject, text, html=None, headers=None)`. An
  adapter delivers or raises, may answer the id the message has at the
  provider, and never logs the address, the subject or the
  body. `headers` are only the one-click unsubscribe pair (`HEADERS`, RFC
  8058) a notice email (kernel.notifications) or a module's own bulk mail
  carries, such as a newsletter's (decision 0062).
- `Checked`: what `create_app` puts in front of the site's adapter, so every
  adapter gets one recipient, no line break in the address or the subject
  (header injection), and bounded sizes. A message that fails the checks is
  the caller's bug: ValueError, naming the field, never its value.
- `LogMailer`, the default until a site sets an adapter: sends nothing, and
  logs a warning that holds nothing of the message, so a missing adapter
  shows in the logs without anyone's address, codes or links in them.
- `CapturingMailer`: keeps each message in memory for the harness's
  `/api/_test/mail`. Never in a site: whoever reads it can sign in as anyone.
"""

from __future__ import annotations

import asyncio
import html as html_escape
import logging
import re
import string
import unicodedata
import uuid
from collections import deque
from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from inspect import iscoroutinefunction
from typing import TYPE_CHECKING, Any, Literal, Protocol, get_args

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock, copies, jobs
from kernel.models import Job as JobRow

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: RFC 5321's limit on a forward path, less its angle brackets.
MAX_ADDRESS = 254
MAX_SUBJECT = 255
MAX_BODY = 256 * 1024
#: One address, bare: no display name, quotes, comments, list separators or
#: whitespace, and exactly one @. Letters beyond ASCII are allowed (RFC 6531).
_ADDRESS = re.compile(r"[^@\s,;:<>()\[\]\"\\]+@[^@\s,;:<>()\[\]\"\\]+")
#: Control characters (CR, LF, tab, NUL, NEL…) and Unicode's line and paragraph
#: separators: any of them in a header can start a new one.
_BREAKS = {"Cc", "Zl", "Zp"}


#: The only headers a message may add: one-click unsubscribe (RFC 8058).
HEADERS = frozenset({"List-Unsubscribe", "List-Unsubscribe-Post"})
#: Short enough that `List-Unsubscribe-Post: ` and the value fit the wire's
#: 998 on one line, so an adapter needn't fold it (kernel.mail_adapters).
MAX_HEADER = 900


class Mailer(Protocol):
    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> str | None: ...


def _has_break(value: str) -> bool:
    return any(unicodedata.category(character) in _BREAKS for character in value)


def is_address(text: str) -> bool:
    """Whether `text` is one bare address a message can go to: what a form
    taking an address (sign-up) accepts, so mail to it can't fail `check`."""
    return len(text) <= MAX_ADDRESS and not _has_break(text) and bool(_ADDRESS.fullmatch(text))


def check(
    to: str,
    subject: str,
    text: str,
    html: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> None:
    """Raises ValueError, naming the field, unless the message is safe to hand
    to any adapter."""
    if not is_address(to):
        raise ValueError("A message's `to` must be one bare email address.")
    if not subject.strip() or len(subject) > MAX_SUBJECT or _has_break(subject):
        raise ValueError(f"A message's subject must be one line of 1 to {MAX_SUBJECT} characters.")
    _check_body("text", text)
    if html is not None:
        _check_body("html", html)
    for name, value in (headers or {}).items():
        if name not in HEADERS:
            raise ValueError(f"A message may add only the header(s) {sorted(HEADERS)}.")
        if not value.strip() or len(value) > MAX_HEADER or _has_break(value):
            raise ValueError(f"A message's {name} header must be one line of 1 to {MAX_HEADER}.")


def _check_body(field: str, body: str) -> None:
    if not body.strip() or len(body) > MAX_BODY or "\x00" in body:
        raise ValueError(f"A message's {field} must hold 1 to {MAX_BODY} characters and no NUL.")


class Checked:
    """The site's adapter behind `check`: the mailer `create_app` installs."""

    def __init__(self, inner: Mailer) -> None:
        self.inner = inner

    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> str | None:
        check(to, subject, text, html, headers)
        if copies.known() is not None:
            log.info("A message was dropped: a test copy of a site sends no mail.")
            return None
        if copies.quiet():
            raise MailError(
                "The database hasn't said whether this is a test copy, which sends no mail.",
                retryable=True,
                reason="unreachable",
            )
        if headers:
            return await self.inner.send(to, subject, text, html, headers)
        return await self.inner.send(to, subject, text, html)


class LogMailer:
    """Sends nothing: the default until a site sets its adapter."""

    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        log.warning("A message was dropped: no mail adapter is set, so the site sends no mail.")


def sends(mailer: Mailer | None = None) -> bool:
    """Whether the site sends mail: False while it has none set up, and on a test
    copy (`kernel.copies`). `mailer` is the installed one unless it's given."""
    if copies.known() is not None:
        return False
    if mailer is None:
        mailer = _current().mailer
    inner = mailer.inner if isinstance(mailer, Checked) else mailer
    return not isinstance(inner, LogMailer)


@dataclass(frozen=True)
class Captured:
    to: str
    subject: str
    text: str
    html: str | None
    headers: Mapping[str, str] | None = None


class CapturingMailer:
    """Keeps the newest `keep` messages, for the harness's test support only."""

    def __init__(self, keep: int = 1000) -> None:
        self._messages: deque[Captured] = deque(maxlen=keep)

    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self._messages.append(Captured(to, subject, text, html, dict(headers or {}) or None))

    def to(self, address: str) -> list[Captured]:
        """The messages to `address`, oldest first. Addresses match lowercased,
        as accounts are looked up (`auth_user.email_normal`)."""
        wanted = address.lower()
        return [message for message in self._messages if message.to.lower() == wanted]

    def clear(self) -> None:
        self._messages.clear()


def get_mailer(request: Request) -> Mailer:
    """The app's mailer, as a dependency: `mailer: Mailer = Depends(get_mailer)`."""
    mailer: Mailer = request.app.state.mailer
    return mailer


# --- templates and send (decision 0033) ------------------------------------------

#: A template's name: the owning module's id (or `kernel`), a dot, and a name.
_TEMPLATE_NAME = re.compile(r"([a-z][a-z0-9]*(?:-[a-z0-9]+)*)\.([a-z0-9_]+)")
#: What every template gets without being passed it.
SITE_VALUES = frozenset({"site_name", "site_url"})
#: A kind no caller named (`queue_message` without `kind=`).
OTHER = "other"
MAX_KIND = 130
MAX_LABEL = 80
#: Why a message failed, the whole list: a word of the kernel's own, never the
#: provider's text, which can quote an address or the message.
REASONS = frozenset(
    {
        "no_such_address",  # the server doesn't know the address, or its domain
        "address_refused",  # the server refused the recipient, and didn't say it's unknown
        "bad_address",  # an address a header can't carry
        "message_refused",  # the message itself was refused
        "sender_refused",  # the site's own address or domain was
        "sign_in_refused",  # the site's login or key was
        "too_many",  # a limit, or "try later", until the tries ran out
        "unreachable",  # no connection to the mail server
        "timed_out",  # it didn't answer in time
        "not_secure",  # it offers no encryption
        "server_error",  # its own fault
        "restored",  # held when the site was put back from a copy (decision 0126)
        "lost",  # the worker died on its last try
        "unknown",  # anything else
    }
)


class MailError(RuntimeError):
    """A message that wasn't delivered, or may not have been. `retryable` says
    whether trying again can help (a limit, a provider's 5xx, a dropped
    connection) or not (a bad key, an unverified domain, a refused address);
    `retry_after` is the provider's wait in seconds, when it gave one; `reason`
    is one of `REASONS`, and any other reads as `unknown`. The
    message never holds the address, the subject, the body or a credential."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool,
        retry_after: float | None = None,
        reason: str = "unknown",
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after
        self.reason = reason if reason in REASONS else "unknown"


@dataclass(frozen=True)
class Template:
    subject: str
    text: str
    html: str | None = None
    #: What staff know the email by, where a log lists it: "Order receipt".
    label: str | None = None
    #: How long the code or the link in it works, so a late one isn't sent again.
    lasts: timedelta | None = None


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str | None


def _placeholders(name: str, template: Template) -> frozenset[str]:
    """The template's placeholders; ValueError, naming it, if it can't render
    or if its fixed wording could never pass `check` (a blank or oversized
    subject or body, a NUL)."""
    subject = template.subject
    if not subject.strip() or len(subject) > MAX_SUBJECT or any(map(_has_break, subject)):
        raise ValueError(
            f"Email template {name}'s subject must be one line of 1 to {MAX_SUBJECT} characters."
        )
    for part, body in (("text", template.text), ("html", template.html)):
        if body is not None and (not body.strip() or len(body) > MAX_BODY or chr(0) in body):
            raise ValueError(
                f"Email template {name}'s {part} must hold 1 to {MAX_BODY} characters and no NUL."
            )
    found: set[str] = set()
    for body in (template.subject, template.text, template.html):
        if body is None:
            continue
        compiled = string.Template(body)
        if not compiled.is_valid():
            raise ValueError(
                f"Email template {name} has a $ that starts no placeholder: write $$ for a dollar sign."
            )
        found.update(compiled.get_identifiers())
    label = template.label
    if label is not None and not _is_line(label, MAX_LABEL):
        raise ValueError(
            f"Email template {name}'s label must be one line of 1 to {MAX_LABEL} characters."
        )
    if template.lasts is not None and template.lasts <= timedelta(0):
        raise ValueError(f"Email template {name}'s lasts must be more than nothing.")
    return frozenset(found)


def _is_line(value: object, most: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= most
        and not _has_break(value)
    )


def build_templates(
    declared: Iterable[tuple[str, Mapping[str, Template]]], site: Mapping[str, Template]
) -> dict[str, Template]:
    """Every template, from (module id, its templates) pairs and the site's
    rewording. Raises ValueError, naming the template, on any it can't take."""
    templates: dict[str, Template] = {}
    placeholders: dict[str, frozenset[str]] = {}
    for owner, emails in declared:
        for name, template in emails.items():
            match = _TEMPLATE_NAME.fullmatch(name)
            if match is None or match.group(1) != owner:
                raise ValueError(
                    f"{owner} may only declare {owner}.* email templates named in [a-z0-9_], not {name}."
                )
            placeholders[name] = _placeholders(name, template)
            templates[name] = template
    for name, template in site.items():
        if name not in templates:
            raise ValueError(f"The site rewords email template {name}, which no module declares.")
        extra = _placeholders(name, template) - placeholders[name] - SITE_VALUES
        if extra:
            listed = ", ".join(f"${placeholder}" for placeholder in sorted(extra))
            raise ValueError(f"The site's {name} uses {listed}, which its senders don't pass.")
        declared_one = templates[name]
        # The words are the site's; how long the link works is still its sender's.
        templates[name] = replace(
            template, label=template.label or declared_one.label, lasts=declared_one.lasts
        )
    return templates


# --- what became of each message (hook 14, decision 0128) --------------------------------


@dataclass(frozen=True)
class Message:
    """One email to one person, as a `Watch` hears of it: never its subject or
    its words. `id` stays the same when staff try a failed one again."""

    id: uuid.UUID
    kind: str
    to: str
    asked_at: datetime


@dataclass(frozen=True)
class AccountMessage(Message):
    """One of the kernel's own notices, as its check reads it: with the account it
    was queued for, whose address may be another's by now. A `Watch` never hears it."""

    person: uuid.UUID


@dataclass(frozen=True)
class Ended:
    """How a message ended: the mail server took it (`sent`), it was refused or
    out of tries (`failed`, with one of `REASONS`), the person no longer wanted
    it (`skipped`, with the word of the check that said so, `skip_words`'s), or
    the site has no mail set up (`unset`). `message_id` is its id at the
    provider, where it has one."""

    state: Literal["sent", "failed", "skipped", "unset"]
    at: datetime
    tries: int
    reason: str | None = None
    message_id: str | None = None


#: What a provider says of a message after it took it.
Outcome = Literal["delivered", "bounced", "complained", "failed"]
OUTCOMES: frozenset[str] = frozenset(get_args(Outcome))
#: The longest id at a provider that's kept: past it, it reads as none.
MAX_MESSAGE_ID = 300


class Watch:
    """What a module's `mail.py` gives as `WATCH`, told while the module is on.
    Each call gets a session of its own savepoint (`ended`, of its own
    transaction) and never commits. A call that raises is logged by its error's
    type and dropped: the email goes on as if nobody watched. Give only the
    calls the module needs."""

    async def queued(self, db: AsyncSession, message: Message) -> None:
        """The site asked for `message`, in the transaction that asks."""

    async def ended(self, db: AsyncSession, message: Message, ended: Ended) -> None:
        """`message` ended; it may end again, if staff tried a failed one again."""

    async def skipped(self, db: AsyncSession, kind: str, to: str, reason: str) -> None:
        """A module chose to send `to` nothing of `kind`: one of its `EMAIL_SKIPS`."""

    async def outcome(self, db: AsyncSession, message_id: str, state: Outcome) -> None:
        """The provider's later word on the message it knows as `message_id`,
        which may be one nobody here has seen."""


#: What a module's `EMAIL_CHECKS` gives for a kind of its own: None to send the
#: message, or the key in its `EMAIL_SKIPS` that says why not any more. Asked on
#: a session of its own that nothing is kept from, `_LOOKED_WITHIN` at most; one
#: that raises, or answers any other word, holds the email for its next try.
Check = Callable[[AsyncSession, Message], Awaitable[str | None]]


class _Switches(Protocol):
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]: ...

    def on_cached(self) -> frozenset[str]: ...


Sessions = Callable[[], AsyncSession]
_SKIP = re.compile(r"[a-z][a-z0-9_]{0,63}")
MAX_SKIP_WORDS = 200


def build_watches(installed: Iterable[InstalledModule]) -> tuple[tuple[str, Watch], ...]:
    """Each module's `WATCH`, by module id. ValueError for one that isn't a `Watch`."""
    found: list[tuple[str, Watch]] = []
    for module in sorted(installed, key=lambda each: each.id):
        if module.mail_watch is None:
            continue
        if not isinstance(module.mail_watch, Watch):
            raise ValueError(f"{module.id}'s mail.py gives a WATCH that isn't an email.Watch.")
        found.append((module.id, module.mail_watch))
    return tuple(found)


def build_skips(installed: Iterable[InstalledModule]) -> dict[str, dict[str, str]]:
    """Each module's `EMAIL_SKIPS`: why it sends nothing on purpose, a key and
    its words. ValueError, naming the module, for a key or words it can't take."""
    found: dict[str, dict[str, str]] = {}
    for module in installed:
        for key, words in module.email_skips.items():
            if not isinstance(key, str) or not _SKIP.fullmatch(key):
                raise ValueError(f"{module.id}'s EMAIL_SKIPS has a key not in [a-z0-9_]: {key!r}.")
            if not _is_line(words, MAX_SKIP_WORDS):
                raise ValueError(
                    f"{module.id}'s EMAIL_SKIPS gives {key} no words, or more than one line of "
                    f"{MAX_SKIP_WORDS} characters."
                )
        if module.email_skips:
            found[module.id] = dict(module.email_skips)
    return found


def build_checks(
    installed: Iterable[InstalledModule], notices: Collection[str] = ()
) -> dict[str, Check]:
    """Each module's `EMAIL_CHECKS`, by kind. ValueError, naming the module, for a
    kind that isn't its own, one of the `notices`, or one that can't be asked."""
    found: dict[str, Check] = {}
    for module in installed:
        for kind, look in module.email_checks.items():
            named = isinstance(kind, str) and _TEMPLATE_NAME.fullmatch(kind)
            if not named or kind.partition(".")[0] != module.id:
                raise ValueError(f"{module.id} may only check its own emails, not {kind!r}.")
            if kind in notices:
                raise ValueError(
                    f"{module.id}'s {kind} is a notice: the kernel asks the person's own choice."
                )
            if not (iscoroutinefunction(look) or iscoroutinefunction(type(look).__call__)):
                raise ValueError(f"{module.id}'s check of {kind} isn't an async function.")
            found[kind] = look
    return found


@dataclass(frozen=True)
class _Postbox:
    mailer: Mailer
    templates: Mapping[str, Template]
    site_name: str
    site_url: str
    skips: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    watches: tuple[tuple[str, Watch], ...] = ()
    checks: Mapping[str, Check] = field(default_factory=dict)
    switches: _Switches | None = None
    #: Where `send`, which has no session of its caller's, tells the watches.
    sessions: Sessions | None = None


_postbox: _Postbox | None = None


def install(
    mailer: Mailer,
    templates: Mapping[str, Template],
    *,
    site_name: str,
    site_url: str,
    skips: Mapping[str, Mapping[str, str]] | None = None,
    watches: Iterable[tuple[str, Watch]] = (),
    checks: Mapping[str, Check] | None = None,
    switches: _Switches | None = None,
) -> None:
    """Sets the mailer and the templates `send` uses: `create_app` calls it,
    and so does a worker that sends mail outside a request. Any mailer goes
    behind `Checked`, once, so a worker's mail gets the same checks. The
    watches are told while their module is on (always, without `switches`)."""
    global _postbox
    checked = mailer if isinstance(mailer, Checked) else Checked(mailer)
    _postbox = _Postbox(
        checked,
        dict(templates),
        site_name,
        site_url.rstrip("/"),
        skips=dict(skips or {}),
        watches=tuple(watches),
        checks=dict(checks or {}),
        switches=switches,
    )


def use_sessions(sessions: Sessions) -> None:
    """The database's sessions, for `send`'s watches: `create_app` and
    `create_worker` call it once they have a database."""
    global _postbox
    _postbox = replace(_current(), sessions=sessions)


def site_url() -> str:
    """SITE_URL as `install` was given it, without a trailing slash."""
    return _current().site_url


def _current() -> _Postbox:
    if _postbox is None:
        raise RuntimeError(
            "Mail isn't set up: create_app installs the mailer and templates (a worker calls install)."
        )
    return _postbox


def _one_line(value: str) -> str:
    return " ".join(
        "".join(" " if _has_break(character) else character for character in value).split()
    )


def render(template: str, context: Mapping[str, str | int]) -> Rendered:
    """The message `template` makes with `context`."""
    postbox = _current()
    chosen = postbox.templates.get(template)
    if chosen is None:
        raise ValueError(
            f"No email template {template}: a module declares it on InstalledModule(emails=...)."
        )
    for key in SITE_VALUES & set(context):
        raise ValueError(f"An email's context can't set {key}: the kernel fills it in.")
    values = {key: str(value) for key, value in context.items()}
    values.update(site_name=postbox.site_name, site_url=postbox.site_url)
    try:
        subject = string.Template(chosen.subject).substitute(
            {k: _one_line(v) for k, v in values.items()}
        )
        text = string.Template(chosen.text).substitute(values)
        html = (
            None
            if chosen.html is None
            else string.Template(chosen.html).substitute(
                {k: html_escape.escape(v) for k, v in values.items()}
            )
        )
    except KeyError as missing:
        raise ValueError(f"Email template {template} needs ${missing.args[0]}.") from None
    return Rendered(subject, text, html)


# --- telling the watches -----------------------------------------------------------------

#: How long a watch has to take in how a message ended.
_TOLD_WITHIN = 10.0

_Told = Callable[[AsyncSession, Watch], Awaitable[None]]


async def _is_on(box: _Postbox, db: AsyncSession, module: str) -> bool:
    return box.switches is None or module in await box.switches.on(db)


def _dropped(module: str, what: str, error: Exception) -> None:
    log.warning(
        "%s's email watch failed at %s (%s); the email itself isn't touched by it.",
        module,
        what,
        type(error).__name__,
    )


async def _tell(db: AsyncSession, what: str, told: _Told) -> None:
    """Tells the watches in the caller's transaction, each in a savepoint of its
    own, so nothing one does can undo the caller's change or stop its email."""
    box = _current()
    if not box.watches:
        return
    await db.flush()  # the caller's own rows first: an error in them stays the caller's
    for module, watch in box.watches:
        try:
            async with db.begin_nested():
                if await _is_on(box, db, module):
                    await told(db, watch)
        except Exception as error:
            _dropped(module, what, error)


async def _tell_alone(sessions: Sessions, what: str, told: _Told) -> None:
    """Tells the watches, each in a transaction of its own, `_TOLD_WITHIN` at most."""
    box = _current()
    for module, watch in box.watches:
        try:
            async with asyncio.timeout(_TOLD_WITHIN), sessions() as db:
                if await _is_on(box, db, module):
                    await told(db, watch)
                    await db.commit()
        except Exception as error:
            _dropped(module, what, error)


def _watched() -> bool:
    """Whether a module that's on watches the mail, as this process last read it."""
    box = _postbox
    if box is None or not box.watches:
        return False
    if box.switches is None:
        return True
    on = box.switches.on_cached()
    return any(module in on for module, _ in box.watches)


def _id_at_provider(answered: object) -> str | None:
    """The mailer's answer, when it's an id worth keeping."""
    if isinstance(answered, str) and _is_line(answered, MAX_MESSAGE_ID):
        return answered.strip()
    return None


def _took(mailer: Mailer, answered: object, tries: int) -> Ended:
    if not sends(mailer):
        return Ended("unset", clock.now(), tries)
    return Ended("sent", clock.now(), tries, message_id=_id_at_provider(answered))


async def skipped(db: AsyncSession, kind: str, to: str, reason: str) -> None:
    """Says the caller's module chose to send `to` nothing of `kind`, in the
    caller's transaction. `reason` is a key of the `EMAIL_SKIPS` in the module's
    `emails.py`: a fixed word, never free text. ValueError for any other, a kind
    that isn't `<module id>.<name>`, and a bad address."""
    kind = _kind(kind)
    if reason not in _current().skips.get(kind.partition(".")[0], {}):
        raise ValueError(f"{reason!r} isn't one of the EMAIL_SKIPS of the module {kind} is from.")
    if not is_address(to):
        raise ValueError("A skipped message's `to` must be one bare email address.")
    await _tell(db, "skipped", lambda own, watch: watch.skipped(own, kind, to, reason))


async def outcome(db: AsyncSession, message_id: str, state: Outcome) -> None:
    """Reports what the provider says of a message after taking it, in the
    caller's transaction, for whoever reads it: a bounce mailbox, a signed
    webhook. `message_id` is what the adapter's `send` answered: the Message-ID
    header by SMTP, Resend's own id. Report every message found, the caller's
    own or not. An id that can't be one is let go; ValueError for a state that
    isn't one of `OUTCOMES`."""
    if state not in OUTCOMES:
        raise ValueError(f"A message's outcome is one of {sorted(OUTCOMES)}, not {state!r}.")
    found = _id_at_provider(message_id)
    if found is None:
        return
    await _tell(db, "outcome", lambda own, watch: watch.outcome(own, found, state))


@dataclass(frozen=True)
class About:
    """What staff see for a kind: its label, and how long its link works."""

    label: str
    lasts: timedelta | None = None


def about(kind: str) -> About:
    """A kind's label and `lasts`, from its template; without one, its own name
    in words: `shop.gift_card` is "Gift card"."""
    template = _current().templates.get(kind)
    name = kind.rpartition(".")[2].replace("_", " ").strip()
    label = name[:1].upper() + name[1:] if name else kind
    if template is None:
        return About(label)
    return About(template.label or label, template.lasts)


def skip_words(kind: str, reason: str) -> str | None:
    """The words of a `skipped` reason, or None once its module gives it no more."""
    own = _current().skips.get(kind.partition(".")[0], {}).get(reason)
    return own or KERNEL_SKIPS.get(reason)


# --- sending and queueing ----------------------------------------------------------------


def _kind(kind: str | None) -> str:
    if kind is None:
        return OTHER
    if not isinstance(kind, str) or len(kind) > MAX_KIND or not _TEMPLATE_NAME.fullmatch(kind):
        raise ValueError(
            f"An email's kind is <module id>.<name>, the name in [a-z0-9_] and the whole "
            f"{MAX_KIND} characters at most, not {kind!r}."
        )
    return kind


async def send(template: str, to: str, context: Mapping[str, str | int]) -> None:
    """Renders `template` with `context` and sends it to `to` through the
    site's mailer. Raises ValueError on the caller's bug (an unknown template, a
    missing value, a bad address) and MailError when delivery fails."""
    rendered = render(template, context)
    check(to, rendered.subject, rendered.text, rendered.html)
    box = _current()
    message = Message(uuid.uuid4(), _kind(template), to, clock.now())

    async def tell(what: str, told: _Told) -> None:
        if box.sessions is not None:
            await _tell_alone(box.sessions, what, told)

    await tell("queued", lambda db, watch: watch.queued(db, message))
    try:
        answered = await box.mailer.send(to, rendered.subject, rendered.text, rendered.html)
    except Exception as error:
        reason = error.reason if isinstance(error, MailError) else "unknown"
        failed = Ended("failed", clock.now(), 1, reason=reason)
        await tell("ended", lambda db, watch: watch.ended(db, message, failed))
        raise
    took = _took(box.mailer, answered, 1)
    await tell("ended", lambda db, watch: watch.ended(db, message, took))


#: A queued mail's payload: any message within `check`'s bounds, as JSON.
#: `check` counts characters; a character takes at most 6 bytes once encoded
#: (4 in UTF-8, 6 for a control character JSON escapes as \u00XX), so a
#: message `send` would take is never refused here (Codex on #63).
_QUEUED_MAIL_LIMIT = 6 * (MAX_ADDRESS + MAX_SUBJECT + 2 * MAX_BODY) + 1024


async def queue(db: AsyncSession, template: str, to: str, context: Mapping[str, str | int]) -> None:
    """Renders `template` now and queues it for `to` in the caller's
    transaction, which the caller commits. Raises ValueError on the caller's
    bug, as `send` does, before anything is queued."""
    rendered = render(template, context)
    await queue_message(db, to, rendered.subject, rendered.text, rendered.html, kind=template)


async def queue_message(
    db: AsyncSession,
    to: str,
    subject: str,
    text: str,
    html: str | None = None,
    headers: Mapping[str, str] | None = None,
    *,
    kind: str | None = None,
) -> None:
    """Queues a message already rendered (the kernel's auth mails render
    theirs through `kernel.auth.mails`; a module, such as a newsletter, its
    own: public since decision 0062). Sealed: its links and codes are never
    readable in the jobs table, and are wiped once it's sent. `headers` may be
    only RFC 8058's two; ValueError for anything `check` refuses, before
    anything is queued. `kind` says what it is, as a template's name does
    (`campaigns.newsletter`), for whoever watches the mail: `other` without it."""
    await _queue_rendered(db, to, Rendered(subject, text, html), headers, kind)


async def queue_notice(
    db: AsyncSession,
    person: uuid.UUID,
    to: str,
    rendered: Rendered,
    headers: Mapping[str, str],
    *,
    kind: str,
) -> None:
    """Queues a notice to the account `person` at its address `to`, as
    `queue_message` does, keeping whose it is, sealed with the rest, for the last
    look before it goes: `kernel.notifications`'s own, not a module's."""
    await _queue_rendered(db, to, rendered, headers, kind, person)


async def _queue_rendered(
    db: AsyncSession,
    to: str,
    rendered: Rendered,
    headers: Mapping[str, str] | None,
    kind: str | None,
    person: uuid.UUID | None = None,
) -> None:
    subject, text, html = rendered.subject, rendered.text, rendered.html
    kind = _kind(kind)
    check(to, subject, text, html, headers)
    message = Message(uuid.uuid4(), kind, to, clock.now())
    payload: dict[str, Any] = {
        "id": str(message.id),
        "kind": kind,
        "at": message.asked_at.isoformat(),
        "to": to,
        "subject": subject,
        "text": text,
        "html": html,
    }
    if headers:
        payload["headers"] = dict(headers)
    if person is not None:
        payload["person"] = str(person)
    await jobs.enqueue_up_to(
        db,
        SEND_MAIL.name,
        payload,
        run_at=None,
        key=str(message.id),  # a retry's new job keeps it, so `standing` finds either
        sealed=True,
        limit=_QUEUED_MAIL_LIMIT,
    )
    await _tell(db, "queued", lambda own, watch: watch.queued(own, message))


#: Why a notice of the kernel's own wasn't sent after all (`kernel.notifications`).
TURNED_OFF = "turned_off"
KERNEL_SKIPS = {TURNED_OFF: "They turned these emails off after this one was asked for."}
#: How long a check has to answer.
_LOOKED_WITHIN = 10.0


def _message(payload: Mapping[str, Any]) -> Message | None:
    """The message a queued mail's payload holds, or None for one queued by a
    kernel from before decision 0128."""
    if not {"id", "kind", "at"} <= payload.keys():
        return None
    return Message(
        uuid.UUID(payload["id"]),
        payload["kind"],
        payload["to"],
        datetime.fromisoformat(payload["at"]),
    )


async def _unwanted(sessions: Sessions, payload: Mapping[str, Any]) -> str | None:
    """Why the message `payload` holds is no longer wanted, or None. A check that
    can't say holds the email for its next try: it never goes unasked."""
    message = _message(payload)
    look = None if message is None else _current().checks.get(message.kind)
    if message is None or look is None:
        return None
    if "person" in payload:
        message = AccountMessage(**vars(message), person=uuid.UUID(payload["person"]))
    try:
        async with asyncio.timeout(_LOOKED_WITHIN), sessions() as db:
            reason = await look(db, message)
        if reason is not None and skip_words(message.kind, reason) is None:
            raise ValueError("a check answers None or one of its module's EMAIL_SKIPS")
    except Exception as error:
        log.warning(
            "The check before a %s email failed (%s); the email waits for its next try.",
            message.kind,
            type(error).__name__,
        )
        raise jobs.Retry() from None  # the mail server had no part in it
    return reason


async def _send_queued(ctx: jobs.Context, payload: dict[str, Any]) -> object:
    reason = await _unwanted(ctx.sessions, payload)
    if reason is not None:
        return jobs.Skipped(reason)
    mailer: Mailer = ctx._mailer
    try:
        return await mailer.send(
            payload["to"],
            payload["subject"],
            payload["text"],
            payload.get("html"),
            payload.get("headers"),
        )
    except MailError as error:
        # The cause is `_told`'s, for its reason: a MailError holds nothing of the message.
        if error.retryable:
            after = None if error.retry_after is None else max(0.0, error.retry_after)
            raise jobs.Retry(after) from error
        raise jobs.Abandon("The mail provider refused the message.") from error


def _why(error: BaseException | None) -> str:
    cause = error.__cause__ if isinstance(error, jobs.Retry | jobs.Abandon) else error
    if isinstance(cause, MailError):
        return cause.reason
    return "timed_out" if isinstance(cause, TimeoutError) else "unknown"


async def _told(ctx: jobs.Context, payload: dict[str, Any], result: jobs.Result) -> None:
    """Tells the watches how a queued message ended, once the job's own outcome
    is written: nothing here can send it again."""
    message = _message(payload)
    if message is None:
        return
    if isinstance(result.answered, jobs.Skipped):
        # This try handed it to nobody, so only those before it count.
        reason = result.answered.reason
        ended = Ended("skipped", clock.now(), ctx.try_number - 1, reason=reason)
    elif result.state == "done":
        ended = _took(ctx._mailer, result.answered, ctx.try_number)
    else:
        ended = Ended("failed", clock.now(), ctx.try_number, reason=_why(result.error))
    await _tell_alone(ctx.sessions, "ended", lambda db, watch: watch.ended(db, message, ended))


#: Sends a queued mail through the worker's mailer. One that failed for good keeps
#: its sealed words while a module watches the mail, so staff can try it again.
SEND_MAIL = replace(
    jobs.handler("kernel.send_mail", tries=5, timeout=60)(_send_queued),
    told=_told,
    holds=_watched,
)


# --- where a message stands, and trying a failed one again -------------------------------


@dataclass(frozen=True)
class Standing:
    """Where a queued message stands: `waiting` (its next try at `next_at`, once
    it has one), or how it ended. `held` says its words are still kept, sealed,
    so `retry` can send it."""

    state: Literal["waiting", "sent", "failed", "skipped", "unset"]
    tries: int
    next_at: datetime | None = None
    ended_at: datetime | None = None
    reason: str | None = None
    held: bool = False


_JOB_REASONS = {jobs.HELD: "restored", "WorkerLost": "lost", "TimeoutError": "timed_out"}


def _standing(row: JobRow) -> Standing:
    if row.state in ("queued", "running"):
        return Standing("waiting", row.tries, next_at=row.run_at if row.state == "queued" else None)
    if row.state == "done" and (row.last_error or "").startswith(jobs.SKIPPED):
        reason = (row.last_error or "").removeprefix(jobs.SKIPPED)
        return Standing("skipped", row.tries - 1, ended_at=row.finished_at, reason=reason)
    if row.state == "done":
        # As it is now: whether mail was set up then isn't on the job.
        state: Literal["sent", "unset"] = "sent" if sends() else "unset"
        return Standing(state, row.tries, ended_at=row.finished_at)
    return Standing(
        "failed",
        row.tries,
        ended_at=row.finished_at,
        reason=_JOB_REASONS.get(row.last_error or "", "unknown"),
        held=row.payload is not None,
    )


async def standing(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Standing]:
    """Where each queued message stands, by its `Message.id`, from the kernel's
    own jobs: for one still waiting, or whose worker died before it could say.
    One with no job any more isn't in the answer: a sent one's is pruned after 7
    days and a failed one's after 30, or staff discarded it."""
    keys = {str(each) for each in ids}
    if not keys:
        return {}
    rows = await db.scalars(
        select(JobRow).where(JobRow.name == SEND_MAIL.name, JobRow.key.in_(keys))
    )
    return {uuid.UUID(str(row.key)): _standing(row) for row in rows}


async def retry(db: AsyncSession, message_id: uuid.UUID, *, by: uuid.UUID) -> bool:
    """Queues a failed message again, due now with all its tries, as System's
    Retry does, in the caller's transaction, audited as `kernel.job.retried` by
    the account `by`. False, and nothing done, when its words aren't held: it
    was sent, is still waiting, was discarded or is too old. The caller holds
    the permission check, and asks first whether its link still works (`about`)."""
    job = await db.scalar(
        select(JobRow)
        .where(
            JobRow.name == SEND_MAIL.name,
            JobRow.key == str(message_id),
            JobRow.state == "dead",
            JobRow.payload.is_not(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if job is None:
        return False
    old = job.id
    anew = await jobs.run_again(db, job)
    if anew is None:
        return False
    audit.record(
        db,
        "kernel.job.retried",
        actor=by,
        target=("kernel.job", old),
        details={"name": SEND_MAIL.name, "queued_as": str(anew)},
    )
    return True


async def forget(db: AsyncSession, ids: Iterable[uuid.UUID]) -> None:
    """Wipes the words held for failed messages, in the caller's transaction, so
    they can't be tried again: for whoever watches the mail, once it lets go of
    its own row, or the person asked to be forgotten."""
    keys = {str(each) for each in ids}
    if keys:
        await db.execute(
            update(JobRow)
            .where(JobRow.name == SEND_MAIL.name, JobRow.key.in_(keys), JobRow.state == "dead")
            .values(payload=None)
            .execution_options(synchronize_session=False)
        )
