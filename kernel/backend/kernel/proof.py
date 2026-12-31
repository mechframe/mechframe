"""Proof of a sale: what the site can show of one when a buyer's bank asks
(hook 16, decision 0153; contract `dev plans/contracts/chargebacks.md`;
SPEC.md sections 6 and 7).

A sale is known by its `purpose`, `<module>.<thing>:<id>`, as payments keeps
it (`shop.order:<uuid>`). The module that sold it knows what it was, another
what was fetched, and neither may import the other. So each gives what it
knows in its `proof.py`:

    async def _proof(db: AsyncSession, purpose: str) -> proof.Proof | None: ...

    PROOF = _proof

and whoever must answer the bank asks once:

    for given in await proof.about(db, purpose):
        ...

- **Only what happened.** A `Proof` holds facts the site recorded and their
  times, never a guess and never advice. It goes to a bank in the site's name,
  so it says no more than was recorded: a link that was given isn't a file
  that was downloaded, and an email that was queued isn't one that was sent.
- **None is an answer.** A module that knows nothing of a purpose, another's
  included, answers None, and a purpose no module knows has no proof.
- **The modules that are on** are asked, one at a time in id order, each in a
  savepoint. One that raises, or answers anything else, is logged by its
  module and its error's type, never its message, and left out: `about` names
  it in `Given.failed`, so nobody takes a missing part for one that was never
  there.
- **No table, no migration, no route and no permission** of the kernel's. It
  names people and where they live, so whoever asks shows it behind a
  permission of their own.
"""

from __future__ import annotations

import inspect
import logging
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

log = logging.getLogger(__name__)

#: The longest `purpose` asked about: payments' own.
MAX_PURPOSE = 200
#: The most a part holds: a bank reads no more, and a file fetched for years stays short.
MAX_FACTS = 200
MAX_WORDS = 500


@dataclass(frozen=True)
class Fact:
    """One thing that happened: plain words, and when if that's known."""

    words: str
    at: datetime | None = None


@dataclass(frozen=True)
class Buyer:
    """Whose sale it is, as the module holds it: their account, their address, or both."""

    user_id: uuid.UUID | None = None
    email: str | None = None


@dataclass(frozen=True)
class Proof:
    """What one module can show of a sale. Every part may be empty."""

    #: What was sold, a line each: "2 x Night Drive, Vinyl".
    sold: tuple[str, ...] = ()
    #: How it reached the buyer: paid, ready to download, shipped.
    delivered: tuple[Fact, ...] = ()
    #: What the buyer opened or asked for after it: "The link to download Mix.wav
    #: was asked for and given".
    used: tuple[Fact, ...] = ()
    #: What the buyer accepted before paying: "Accepted the lease's terms".
    agreed: tuple[Fact, ...] = ()
    #: What the site hasn't done yet: "The parcel hasn't been sent". It's for the
    #: person who answers, who may be better off giving the money back, and it's
    #: never put before a bank.
    gaps: tuple[str, ...] = ()
    #: The parcel, when there was one. The address as Stripe writes one:
    #: line1, line2, city, state, postal_code, country.
    carrier: str | None = None
    tracking: str | None = None
    shipped_at: datetime | None = None
    address: Mapping[str, Any] | None = None
    #: Where the buyer bought it from, when the module recorded it.
    ip: str | None = None
    #: The sale's own page in the admin, a path on the site.
    link: str | None = None
    #: Whose it is, None once they're erased. It's how whoever keeps something of
    #: the sale finds a person's own to export or erase (hook 7), a guest's among
    #: them, and it's never put before a bank.
    buyer: Buyer | None = None


@dataclass(frozen=True)
class Given:
    """What the modules answered, by module id, and the ones that couldn't."""

    proofs: tuple[tuple[str, Proof], ...] = ()
    failed: tuple[str, ...] = field(default=())


Prover = Callable[[AsyncSession, str], Awaitable[Proof | None]]


class _Switches(Protocol):
    async def on(self, db: AsyncSession, *, fresh: bool = False) -> frozenset[str]: ...


def build(installed: Iterable[InstalledModule]) -> tuple[tuple[str, Prover], ...]:
    """Every module's `PROOF` as (module id, function), by module id.
    ValueError, naming the module, for one that isn't `async def`."""
    found: list[tuple[str, Prover]] = []
    for module in sorted(installed, key=lambda each: each.id):
        if module.proof is None:
            continue
        if not inspect.iscoroutinefunction(module.proof):
            raise ValueError(f"{module.id}'s proof.py must give PROOF, an async def (db, purpose).")
        found.append((module.id, module.proof))
    return tuple(found)


_provers: tuple[tuple[str, Prover], ...] = ()
_switches: _Switches | None = None


def install(provers: Iterable[tuple[str, Prover]], switches: _Switches | None) -> None:
    """Sets what's asked and the modules' switches: `assemble` calls it.
    Without switches, every module counts as on."""
    global _provers, _switches
    _provers = tuple(provers)
    _switches = switches


def _short(facts: tuple[Fact, ...]) -> tuple[Fact, ...]:
    return tuple(Fact(each.words[:MAX_WORDS], each.at) for each in facts[:MAX_FACTS])


async def about(db: AsyncSession, purpose: str) -> Given:
    """What the modules that are on can show of the sale `purpose` names."""
    if not 1 <= len(purpose) <= MAX_PURPOSE:
        raise ValueError(f"A purpose is 1 to {MAX_PURPOSE} characters.")
    on = None if _switches is None else await _switches.on(db)
    proofs: list[tuple[str, Proof]] = []
    failed: list[str] = []
    for module, prover in _provers:
        if on is not None and module not in on:
            continue
        try:
            # A savepoint of its own: a database error rolls back only this
            # module's reads, and the next one's still run.
            async with db.begin_nested():
                answered = await prover(db, purpose)
            if answered is None:
                continue
            if not isinstance(answered, Proof):
                raise TypeError("not a proof.Proof")
        except Exception as error:  # one module's failure never hides another's proof
            log.warning("%s's proof failed (%s).", module, type(error).__name__)
            failed.append(module)
            continue
        proofs.append(
            (
                module,
                Proof(
                    sold=tuple(each[:MAX_WORDS] for each in answered.sold[:MAX_FACTS]),
                    delivered=_short(answered.delivered),
                    used=_short(answered.used),
                    agreed=_short(answered.agreed),
                    gaps=tuple(each[:MAX_WORDS] for each in answered.gaps[:MAX_FACTS]),
                    carrier=answered.carrier,
                    tracking=answered.tracking,
                    shipped_at=answered.shipped_at,
                    address=answered.address,
                    ip=answered.ip,
                    link=answered.link,
                    buyer=answered.buyer,
                ),
            )
        )
    return Given(tuple(proofs), tuple(failed))


__all__ = ["MAX_FACTS", "MAX_PURPOSE", "MAX_WORDS", "Buyer", "Fact", "Given", "Proof", "about"]
