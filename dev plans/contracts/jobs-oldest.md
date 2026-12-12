---
feature: "A module reads when its oldest job that may still run was enqueued: `jobs.oldest` (decision 0100)"
status: approved
approved: 2026-12-11, the owner ("Let's do all of them in order": the second of the side lane's four kernel asks; the technical calls are the agent's)
plan: `dev plans/2026-12-11-side-lane-m29-anyof-landing.md`, section 4's second kernel ask
pr: — (read from GitHub just before the push)
---

# Contract: `jobs.oldest`, the oldest job that may still run

## 1. Goal

An erased person never gets their file again from a purchase heard late. downloads keeps an erasure for 30 days so a purchase paid before it, and heard after, makes nothing (decision 0088). Two things can hold a delivery longer than that:

- **A switched-off module's queued jobs wait,** never pruned. Turn downloads off for more than 30 days and back on, and a delivery queued before an erasure runs after the erasure is gone. The erased person gets the file, with their address on the grant.
- **An admin may retry a dead delivery** until `kernel.prune_jobs` deletes it, 30 days after it died.

After this change, the erasure stays for as long as such a delivery could still run.

## 2. Interfaces

- **The kernel** (`kernel/backend/kernel/jobs.py`, public as `kernel.jobs`):
  ```python
  async def oldest(db: AsyncSession, name: str) -> datetime | None
  ```
  It answers when the oldest job named `name` that may still run was enqueued (`created_at`), or None when there's none. A job may still run while:
  - queued, a switched-off module's included;
  - running;
  - dead with its payload kept.

  A sealed job whose payload was wiped can't run again, and a done one is over. `ValueError` for a name that isn't one (`check_name`). An event's delivery is its listener's job, enqueued when the event is emitted, so `oldest(db, "downloads.deliver")` is the oldest delivery of `shop.order.paid` downloads hasn't finished.
- **One clock:** `jobs.enqueue` stamps `created_at` with the kernel's clock, as it does `run_at`, not the database's `now()`: `oldest` is compared with an erasure's time and an event's, which that clock made. `events.emit` stamps each delivery with the instant it was emitted (`enqueue_up_to`'s `enqueued_at`), so an erasure made between the two can't be pruned while the delivery waits (CodeRabbit on #247; tests in `kernel/tests/test_jobs.py` and `test_events.py`).
- **The admin's retry** (`kernel/backend/kernel/admin.py`, `retry_job`) queues a dead job again as a new one. The new job keeps the old one's `created_at`, so a retried delivery from before an erasure still counts as older than it (Codex on #247; the test is in `kernel/tests/test_admin.py`).
- **downloads** (`service.forget`): an erasure is deleted once it's older than `FORGOTTEN_DAYS` (30) **and** older than `jobs.oldest(db, DELIVER)`. Pruning still happens at the next erasure, as now.

## 3. Data

None. The query runs once per erasure, over one job name's rows not yet pruned: those queued and running, done ones for 7 days, and dead ones for 30. It needs no index (`ix_kernel_job_due` and `uq_kernel_job_live_key` don't cover dead rows, and it doesn't need them to).

## 4. Files

- `kernel/backend/kernel/jobs.py`, with tests in `kernel/tests/test_jobs.py`;
- `kernel/backend/kernel/admin.py`'s `retry_job`, with a test in `kernel/tests/test_admin.py`;
- `kernel/backend/kernel/events.py`'s `emit`, with a test in `kernel/tests/test_events.py`;
- `modules/downloads/backend/downloads/service.py`, with tests in its `tests/backend/test_privacy.py`;
- SPEC section 6's `jobs` row and the change log;
- decision 0100;
- downloads 0.1.6: `module.json`, `CHANGELOG.md` and `MODULE.md`;
- the generated `catalog.json`, `docs/HOST-VARIABLES.md` and downloads' `openapi.json` (the version only).

## 5. Conventions this follows

SPEC 6 (a module reaches the kernel only through its public surface); decision 0035 (jobs, pruning, dead jobs retried from the admin's System page); decision 0088 (downloads' erasure record).

## 6. Non-goals

- **Purging an erased person from queued payloads.** The delivery itself makes nothing because the erasure is still there. Reaching into another module's queued jobs is a bigger contract.
- **An events-only call** (`events.oldest_delivery(listener)`): `jobs.oldest` covers deliveries and any other job, with one rule.
- **A time cut-off on dead jobs:** a dead job counts until it's pruned, since that's how long it may be retried.

## 7. Acceptance

1. `oldest` is None with none of the name, with only done ones, with only a wiped sealed dead one, and with only another name's.
2. `oldest` is the creation time of the oldest that's queued, running or dead, ignoring the done and the newer.
3. `oldest` refuses a bad name.
4. downloads keeps a 40-day-old erasure while a delivery enqueued before it is queued, seen failing first. It prunes the erasure at the next erasure once that delivery is done.

## 8. Open questions

None: the owner chose this job, and its calls are technical.
