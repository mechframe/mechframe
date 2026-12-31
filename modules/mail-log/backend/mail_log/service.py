"""What the site did about each email (`dev plans/contracts/mail-log.md`).

**The watch's side** (`mail.py`): `asked`, `ended`, `skipped` and `outcome` each
write one row's part. None commits: the kernel's hook gives each a savepoint or a
transaction of its own (decision 0128), so nothing here can stop an email or
send one twice. An email whose row is gone stays gone: how it ended is let go,
and the words held for it are wiped, so an erased person doesn't come back.

**The page's side:** `mails`, `summary` and `again`. A row still waiting, or that
failed, is read beside the kernel's own word on it (`email.standing`), so a retry
from System shows here too.

**Newsletters** are the kinds named `<module>.newsletter`: one send is thousands
of rows, so they're left out of the list and the counts until asked for.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, NamedTuple, cast

import sqlalchemy as sa
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Problem, attention, clock, email, jobs
from kernel import settings as kernel_settings
from mail_log import words
from mail_log.models import Day, Mail
from mail_log.schemas import Settings

READ = "mail-log.mail.read"
RETRY = "mail-log.mail.retry"
PAGE = "/admin/mail"
PAGE_SIZE = 50
WEEK = timedelta(days=7)

#: A kind of this name is one letter to a whole list.
NEWSLETTER = ".newsletter"
#: The kernel's last mail about an account, asked for as it's erased.
ACCOUNT_GONE = "kernel.account_deleted"

#: The counts by day outlive their rows this long: 13 months.
COUNTS_KEPT = timedelta(days=396)
#: Rows a transaction of the pruning, and of the settling, takes.
BATCH = 5000
ASK = 1000
#: A row waiting this long is asked about: well past any send's own time.
STALE = timedelta(minutes=10)
#: What a provider said of a message nobody here has seen is looked at again after this.
EARLY = timedelta(minutes=1)
LOOK_AGAIN = "mail-log.outcome"

#: How many in a row have to fail before the Dashboard says mail isn't going out,
#: and how many have to come back in a week.
FAILED_IN_A_ROW = 3
BOUNCED_IN_A_WEEK = 3


async def settings(db: AsyncSession) -> Settings:
    return cast(Settings, await kernel_settings.for_module(db, "mail-log"))


def normal(address: str) -> str:
    """An address as the log compares it, as accounts are (`auth_user.email_normal`)."""
    return address.strip().lower()


def is_newsletter(kind: str) -> bool:
    return kind.endswith(NEWSLETTER)


_NOT_NEWSLETTERS = ~Mail.kind.endswith(NEWSLETTER)


# --- as each email happens (mail.py) -----------------------------------------------------------


async def asked(db: AsyncSession, message: email.Message) -> None:
    """The site asked for `message`. The mail that tells someone their account is
    gone is written down without an address: theirs has just been erased here."""
    to = None if message.kind == ACCOUNT_GONE else message.to
    await db.execute(
        insert(Mail).values(
            id=message.id,
            kind=message.kind,
            address=to,
            address_normal=None if to is None else normal(to),
            state="waiting",
            tries=0,
            asked_at=message.asked_at,
        )
    )


#: What the provider said later stands over a word about the send itself.
_SAID_LATER = ("delivered", "bounced", "complained")


async def ended(db: AsyncSession, message: email.Message, how: email.Ended) -> None:
    """`message` was sent, failed or went nowhere, perhaps again after a retry."""
    row = await db.scalar(
        update(Mail)
        .where(Mail.id == message.id, Mail.state.not_in(_SAID_LATER))
        .values(
            state=how.state,
            reason=how.reason,
            tries=how.tries,
            message_id=how.message_id,
            ended_at=how.at,
            outcome_at=None,
        )
        .returning(Mail.id)
    )
    if how.state == "failed" and (row is None or message.kind == ACCOUNT_GONE):
        await email.forget(db, [message.id])


async def skipped(db: AsyncSession, kind: str, to: str, reason: str) -> None:
    """A module chose to send `to` nothing: written down whole, since it never was a message."""
    await db.execute(
        insert(Mail).values(
            id=uuid.uuid4(),
            kind=kind,
            address=to,
            address_normal=normal(to),
            state="skipped",
            reason=reason,
            tries=0,
            asked_at=clock.now(),
        )
    )


#: What may turn into what, since a provider's words can come late, twice or out of order.
_FROM: Mapping[email.Outcome, tuple[str, ...]] = {
    "delivered": ("sent",),
    "bounced": ("sent", "delivered"),
    "complained": ("sent", "delivered"),
    "failed": ("sent",),
}


async def outcome(
    db: AsyncSession, message_id: str, state: email.Outcome, *, at: datetime | None = None
) -> bool:
    """The provider's later word on the message it knows as `message_id`, said
    `at` (now, when None). One that would undo a surer word changes nothing.
    False for a message nobody here has seen."""
    told = await db.scalar(
        update(Mail)
        .where(Mail.message_id == message_id, Mail.state.in_(_FROM[state]))
        .values(
            state=state,
            reason=words.FAILED_LATER if state == "failed" else None,
            outcome_at=at or clock.now(),
        )
        .returning(Mail.id)
    )
    if told is not None:
        return True
    return (
        await db.scalar(select(Mail.id).where(Mail.message_id == message_id).limit(1)) is not None
    )


async def heard(db: AsyncSession, message_id: str, state: email.Outcome) -> None:
    """The same, as it's reported. A webhook can be faster than the worker that
    has yet to write down the send, and the provider says a thing once: a word on
    a message nobody here has seen is looked at again in a minute, then let go."""
    if not await outcome(db, message_id, state):
        now = clock.now()
        said = {"message_id": message_id, "state": state, "at": now.isoformat()}
        await jobs.enqueue(db, LOOK_AGAIN, said, run_at=now + EARLY)


# --- the jobs ----------------------------------------------------------------------------------

Place = tuple[datetime, uuid.UUID]


#: A failed one System's Retry may have sent since, which knows nothing of this log. Not one
#: the provider took and gave up on later: its job is done, and it failed all the same.
_MAY_HAVE_GONE = sa.and_(Mail.state == "failed", Mail.reason.is_distinct_from(words.FAILED_LATER))


def _went(state: str, reason: str | None, stand: email.Standing | None) -> bool:
    """Whether a row that says Failed has ended another way since, by the kernel's own word."""
    if state != "failed" or reason == words.FAILED_LATER or stand is None:
        return False
    return stand.state in ("sent", "skipped", "unset")


async def settle(db: AsyncSession, *, after: Place | None = None) -> Place | None:
    """Asks the kernel about the emails that have been waiting a while, and the
    failed ones, `ASK` at a time from `after`, and writes down the ones that ended
    with nobody told. The caller commits. Answers where to go on from, or None
    once it's through."""
    query = select(Mail.id, Mail.kind, Mail.asked_at, Mail.state, Mail.reason).where(
        sa.or_(Mail.state == "waiting", _MAY_HAVE_GONE), Mail.asked_at < clock.now() - STALE
    )
    if after is not None:
        query = query.where(sa.tuple_(Mail.asked_at, Mail.id) > sa.tuple_(*after))
    rows = (await db.execute(query.order_by(Mail.asked_at, Mail.id).limit(ASK))).all()
    stands = await email.standing(db, [row.id for row in rows])
    for row in rows:
        stand = stands.get(row.id)
        if row.state == "failed" and not _went(row.state, row.reason, stand):
            continue
        if stand is not None and stand.state == "waiting":
            continue
        await db.execute(
            update(Mail)
            .where(Mail.id == row.id, Mail.state == row.state)
            .values(
                state="failed" if stand is None else stand.state,
                reason="lost" if stand is None else stand.reason,
                tries=Mail.tries if stand is None else stand.tries,
                ended_at=(None if stand is None else stand.ended_at) or clock.now(),
            )
        )
        if row.kind == ACCOUNT_GONE:
            await email.forget(db, [row.id])
    return (rows[-1].asked_at, rows[-1].id) if len(rows) == ASK else None


async def prune(db: AsyncSession) -> bool:
    """Lets go of the rows past their keep, `BATCH` at a time, counting each under
    its day, and of the counts past theirs. One still waiting stays until it's
    settled. The caller commits. Answers whether there may be more."""
    now, keep = clock.now(), (await settings(db)).keep_days
    old = (
        select(Mail.id)
        .where(Mail.asked_at < now - timedelta(days=keep), Mail.state != "waiting")
        .order_by(Mail.asked_at)
        .limit(BATCH)
    )
    gone = await _let_go(db, Mail.id.in_(old))
    await db.execute(delete(Day).where(Day.day < (now - COUNTS_KEPT).date()))
    return gone == BATCH


async def _let_go(db: AsyncSession, which: sa.ColumnElement[bool]) -> int:
    """Deletes the rows, wipes the words held for any that failed, and keeps the
    day's count. One that never ended has no standing to count."""
    rows = (
        await db.execute(
            delete(Mail)
            .where(which)
            .returning(Mail.id, Mail.kind, Mail.state, Mail.asked_at)
            .execution_options(synchronize_session=False)
        )
    ).all()
    # Whatever each row says: one whose worker died says Waiting until it's settled.
    await email.forget(db, [row.id for row in rows])
    counted = Counter(
        (row.asked_at.astimezone(UTC).date(), row.kind, row.state)
        for row in rows
        if row.state != "waiting"
    )
    if counted:
        made = insert(Day).values(
            [
                {"day": day, "kind": kind, "state": state, "count": count}
                # In one order, so two that count at once wait for each other and never lock up.
                for (day, kind, state), count in sorted(counted.items())
            ]
        )
        await db.execute(
            made.on_conflict_do_update(
                index_elements=[Day.day, Day.kind, Day.state],
                set_={"count": Day.count + made.excluded.count},
            )
        )
    return len(rows)


# --- one person's (privacy.py) -----------------------------------------------------------------


async def sent_to(db: AsyncSession, address: str) -> list[dict[str, Any]]:
    """Every email in the log for `address`, oldest first, as its owner is given it."""
    rows = await db.scalars(
        select(Mail).where(Mail.address_normal == normal(address)).order_by(Mail.asked_at, Mail.id)
    )
    return [
        {
            "email": email.about(row.kind).label,
            "to": row.address,
            "asked_at": row.asked_at.isoformat(),
            "standing": row.state,
            "why": words.why(row.kind, row.state, row.reason),
            "ended_at": _iso(row.ended_at),
            "provider_said_at": _iso(row.outcome_at),
        }
        for row in rows
    ]


def _iso(at: datetime | None) -> str | None:
    return None if at is None else at.isoformat()


async def forget(db: AsyncSession, address: str) -> None:
    """Every row for `address` goes, in the caller's transaction."""
    await _let_go(db, Mail.address_normal == normal(address))


# --- the page ----------------------------------------------------------------------------------


async def mails(
    db: AsyncSession, *, q: str | None, kind: str | None, state: str | None, cursor: str | None
) -> dict[str, Any]:
    """The emails, newest first, `PAGE_SIZE` a page: every kind but newsletters, or
    one `kind`, or with `all` every one. A whole address in `q` finds that
    address alone, and part of one every address it's in."""
    query = select(Mail)
    sought = normal(q or "")
    if sought:
        query = query.where(
            Mail.address_normal == sought
            if email.is_address(sought)
            else Mail.address_normal.contains(sought, autoescape=True)
        )
    if not kind:
        query = query.where(_NOT_NEWSLETTERS)
    elif kind != "all":
        query = query.where(Mail.kind == kind)
    if state:
        query = query.where(Mail.state == state)
    if cursor:
        query = query.where(sa.tuple_(Mail.asked_at, Mail.id) < sa.tuple_(*_after(cursor)))
    found: Sequence[Mail] = (
        await db.scalars(query.order_by(Mail.asked_at.desc(), Mail.id.desc()).limit(PAGE_SIZE + 1))
    ).all()
    rows = found[:PAGE_SIZE]
    return {
        "items": await _views(db, rows),
        "next_cursor": (
            f"{rows[-1].asked_at.isoformat()}~{rows[-1].id}" if len(found) > PAGE_SIZE else None
        ),
    }


def _after(cursor: str) -> Place:
    at, _, ident = cursor.partition("~")
    try:
        when = datetime.fromisoformat(at)
        if when.utcoffset() is None:
            raise ValueError
        return when, uuid.UUID(ident)
    except ValueError:
        said = "That isn't a page's cursor."
        raise Problem("kernel.invalid_request", 422, said, errors={"cursor": [said]}) from None


async def _views(db: AsyncSession, rows: Iterable[Mail]) -> list[dict[str, Any]]:
    rows = list(rows)
    unsure = [row.id for row in rows if row.state in ("waiting", "failed")]
    stands = await email.standing(db, unsure)
    return [_view(row, stands.get(row.id)) for row in rows]


def _view(row: Mail, stand: email.Standing | None) -> dict[str, Any]:
    state, reason, tries = row.state, row.reason, row.tries
    ended_at, next_at = row.ended_at, None
    if stand is not None and (
        state == "waiting" or stand.state == "waiting" or _went(state, reason, stand)
    ):
        # The kernel knows more: how one ended with nobody told, or that System's Retry took it.
        state, reason, tries = stand.state, stand.reason, stand.tries
        ended_at, next_at = stand.ended_at, stand.next_at
    return {
        "id": str(row.id),
        "kind": row.kind,
        "label": email.about(row.kind).label,
        "address": row.address,
        "state": state,
        "why": words.why(row.kind, state, reason),
        "tries": tries,
        "asked_at": row.asked_at.isoformat(),
        "ended_at": _iso(ended_at),
        "outcome_at": _iso(row.outcome_at),
        # Only a wait worth telling: a first try is due at once.
        "next_at": _iso(next_at) if tries else None,
        "again": _again(row, reason, stand) if state == "failed" else None,
    }


Again = Literal["yes", "run_out", "gone"]


def _again(row: Mail, reason: str | None, stand: email.Standing | None) -> Again:
    """Whether a failed email can be sent again. A code or a link in one goes out
    with its time, and all of them did when the site was put back from a copy
    (hook 13)."""
    lasts = email.about(row.kind).lasts
    if lasts is not None and (reason == "restored" or row.asked_at + lasts <= clock.now()):
        return "run_out"
    return "yes" if stand is not None and stand.held else "gone"


async def again(db: AsyncSession, ident: uuid.UUID, by: uuid.UUID) -> dict[str, Any]:
    """Sends a failed email again, in the caller's transaction, which the kernel
    audits. 404 for one that isn't here; 409 for one that hasn't failed, whose
    code or link has run out, or whose words are gone."""
    row = await db.scalar(select(Mail).where(Mail.id == ident).with_for_update())
    if row is None:
        raise Problem("mail-log.mail_not_found", 404, "That email isn't in the log any more.")
    now = (await _views(db, [row]))[0]
    if now["state"] != "failed":
        raise Problem("mail-log.not_failed", 409, "That email isn't one that failed.")
    if now["again"] == "run_out":
        raise Problem(
            "mail-log.run_out",
            409,
            "The code or link in it has run out, so sending it again would be no use.",
        )
    if not await email.retry(db, ident, by=by):
        raise Problem("mail-log.gone", 409, "What it said isn't kept any more, so it can't go.")
    row.state, row.reason, row.ended_at, row.outcome_at = "waiting", None, None, None
    row.tries, row.message_id = 0, None
    await db.flush()
    return (await _views(db, [row]))[0]


# --- the counts --------------------------------------------------------------------------------


class _Count(NamedTuple):
    day: date
    kind: str
    state: str
    emails: int


_COUNTED = {
    "sent": "sent",
    "delivered": "sent",
    "complained": "sent",
    "bounced": "not_delivered",
    "failed": "not_delivered",
    "skipped": "skipped",
    "unset": "stopped",
}


def _tally(counts: Iterable[_Count]) -> dict[str, int]:
    found = dict.fromkeys(("sent", "not_delivered", "skipped", "stopped", "newsletters"), 0)
    for each in counts:
        if each.state == "waiting":
            continue
        found["newsletters" if is_newsletter(each.kind) else _COUNTED[each.state]] += each.emails
    return found


async def summary(db: AsyncSession) -> dict[str, Any]:
    """The last 7 days, each month still counted, and what the filters offer."""
    day = sa.cast(func.timezone("UTC", Mail.asked_at), sa.Date)
    here = [
        _Count(*row)
        for row in await db.execute(
            select(day, Mail.kind, Mail.state, func.count()).group_by(day, Mail.kind, Mail.state)
        )
    ]
    gone = [
        _Count(*row) for row in await db.execute(select(Day.day, Day.kind, Day.state, Day.count))
    ]
    today = clock.now().astimezone(UTC).date()
    months: dict[str, list[_Count]] = {}
    for each in [*here, *gone]:
        months.setdefault(each.day.strftime("%Y-%m"), []).append(each)
    kinds = [
        {"kind": kind, "label": email.about(kind).label, "newsletter": is_newsletter(kind)}
        for kind in {each.kind for each in here}
    ]
    return {
        "set_up": email.sends(),
        "week": _tally(each for each in [*here, *gone] if each.day > today - WEEK),
        "waiting": sum(
            each.emails for each in here if each.state == "waiting" and not is_newsletter(each.kind)
        ),
        "months": [
            {"month": month, **_tally(months[month])} for month in sorted(months, reverse=True)[:13]
        ],
        "kinds": sorted(kinds, key=lambda each: (str(each["label"]).lower(), each["kind"])),
        "keep_days": (await settings(db)).keep_days,
    }


# --- the Dashboard -----------------------------------------------------------------------------


async def items(db: AsyncSession) -> list[attention.Item]:
    found = [await _not_going_out(db), await _coming_back(db)]
    return [item for item in found if item is not None]


async def _not_going_out(db: AsyncSession) -> attention.Item | None:
    if not email.sends():
        stopped = await db.scalar(select(func.count()).where(Mail.state == "unset")) or 0
        if stopped == 0:
            return None
        return attention.Item(
            key="mail-log.not_set_up",
            tone="danger",
            what="This site has no mail set up",
            why=(
                f"{'1 email has' if stopped == 1 else f'{stopped:,} emails have'} gone nowhere, "
                "with any code or link in them. Set the mail variables on the host, then deploy."
            ),
            label="See the email log",
            to=PAGE,
            permission=READ,
        )
    newest = (
        await db.execute(
            select(Mail.state, Mail.reason)
            .where(
                Mail.ended_at.is_not(None),
                Mail.state != "unset",
                sa.or_(Mail.reason.is_(None), Mail.reason.not_in(words.SAYS_NOTHING)),
            )
            .order_by(Mail.ended_at.desc())
            .limit(FAILED_IN_A_ROW)
        )
    ).all()
    if len(newest) < FAILED_IN_A_ROW or any(row.state != "failed" for row in newest):
        return None
    return attention.Item(
        key="mail-log.failing",
        tone="danger",
        what="The site's emails aren't going out",
        why=f"The last three it tried all failed. {words.why('', 'failed', newest[0].reason)}",
        label="See the email log",
        to=f"{PAGE}?state=failed",
        permission=READ,
    )


async def _coming_back(db: AsyncSession) -> attention.Item | None:
    bounced = (
        await db.scalar(
            select(func.count()).where(
                Mail.state == "bounced", Mail.outcome_at > clock.now() - WEEK, _NOT_NEWSLETTERS
            )
        )
        or 0
    )
    if bounced < BOUNCED_IN_A_WEEK:
        return None
    return attention.Item(
        key="mail-log.bounced",
        tone="warning",
        what=f"{bounced:,} emails bounced this week",
        why="They came back after the mail server took them, so nobody read them.",
        label="See which",
        to=f"{PAGE}?state=bounced",
        permission=READ,
    )
