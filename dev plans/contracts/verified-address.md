---
feature: "`auth.user.verified` names the address it confirmed (decision 0079)"
status: approved
approved: 2026-12-11, the owner ("Let's do all of them in order"; the address "Plain, like shop's event", as recommended)
plan: `dev plans/2026-12-11-side-lane-m29-anyof-landing.md`, section 4's first kernel ask
pr: — (read from GitHub just before the push)
---

# Contract: `auth.user.verified` names the address it confirmed

## 1. Goal

A guest's purchases at an address join the account that confirmed it, even when the account moves before downloads hears the event. Today the event says only `{user_id}`. When the delivery runs, downloads reads the address the account holds *then*. Confirm A, then confirm B before the worker runs, and A's paid downloads never join the account. They stay a guest's, and the account's Downloads never shows them. The window is seconds while the worker keeps up, and as long as an outage while it doesn't.

## 2. Interfaces

- **The payload, version 2** (`kernel/backend/kernel/events.py`):
  ```python
  @events.payload("auth.user.verified", v=2)
  class UserVerified(events.Payload):
      user_id: uuid.UUID
      email: str  # the address confirmed, as the account holds it
  ```
  A payload refuses fields it doesn't declare, so a field more is a new version, as blog's `blog.post.published` v2 was (SPEC 11 and 13: minor).
- **Who emits it, unchanged in when:** sign-up's link and a reset that confirms (`user.email`); an email change's confirmation (the new address); an outside sign-in's account (the provider's verified address).
- **downloads' view** (`downloads/events.py`) takes `email: str | None = None`. A v1 delivery queued before the upgrade still runs, on the account's confirmed address as now.
- **`downloads.service.joined(db, user_id, confirmed=None) -> int`**: with `confirmed`, the guest grants at that address (normalised) join the account, whatever it holds now; without it, the v1 rule. An account that's gone joins nothing.

## 3. Data

None. The address sits in the delivery job's payload in `kernel_job`, plain, as `shop.order.paid`'s buyer address already does. It's pruned 7 days after the job runs, or 30 after it dies. Account deletion doesn't clear job rows (the owner's call, 2026-12-11).

## 4. Files

`kernel/backend/kernel/events.py`; `kernel/backend/kernel/auth/{sign_up,resets,email_change,oauth_routes}.py`; `schema/events/auth.user.verified.v2.schema.json` (v1's removed, `python -m tools.event_schemas`); `modules/downloads/backend/downloads/{events,service}.py`; the tests below; SPEC 11's row and change log; decision 0079; downloads 0.1.5 (`module.json`, `CHANGELOG.md`, `MODULE.md`); `catalog.json`.

## 5. Conventions this follows

SPEC 11 (payloads declared once, versioned, exported as JSON Schema; a listener reads its own view, ignoring extra fields) and 13 (a new payload version is minor); blog 0.1.3's v2 precedent.

## 6. Non-goals

- **Sealed event payloads.** Not taken (the owner, 2026-12-11): a sealed delivery that dies can't be retried once its payload is wiped, and it's a bigger kernel change. `shop.order.paid` stays as it is.
- **A cut-off by time.** The join takes every guest grant at the address, as v1 did. A guest purchase made after the account left the address, heard before a long-delayed join, would join it. The worker would have to fall behind for the whole move, so this is left as v1 had it.

## 7. Acceptance

1. A v2 delivery joins the address it names after the account moved (downloads `test_privacy`, seen failing first).
2. A v1 delivery still queued joins on the account's confirmed address.
3. Each emitter sends `{user_id, email}`, with the address it confirmed (`test_sign_up`, `test_resets`, `test_email_change` with the new address, `test_oauth`).
4. The kernel declares `auth.user.verified` v2, and its schema file is v2's (`test_events`, `tests/test_event_schemas.py`).

## 8. Open questions

None: the owner answered the one about how the address is kept (§3).
