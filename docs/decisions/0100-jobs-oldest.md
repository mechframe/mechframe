# 0100: A module reads its oldest job that may still run, `jobs.oldest`

- **Date:** 2026-12-11
- **Status:** Decided; applied with its PR. The owner chose this job ("Let's do all of them in order"): the side lane's second kernel ask. The contract is `dev plans/contracts/jobs-oldest.md`.
- **Context:**
  - downloads keeps an erasure 30 days, so a purchase paid before it and heard after makes nothing (decision 0088). That assumed every delivery runs within 30 days.
  - Two don't:
    - a switched-off module's queued jobs wait and are never pruned;
    - an admin may retry a dead job until it's pruned, 30 days after it died (decision 0035).
  - Either one, heard after the erasure was pruned, gave the erased person their file again, their address on the grant.
- **Decision:**
  1. **`jobs.oldest(db, name) -> datetime | None`,** public: when the oldest job of that name that may still run was enqueued. A job may still run while queued, running, or dead with its payload kept; a wiped sealed one and a done one don't count. A bad name is a `ValueError`.
  2. **An event's delivery is its listener's job,** so a module asks by its listener's name.
     - **One clock.** A job's enqueue time is the kernel's clock's, not the database's, because `oldest` is compared with times that clock made: an erasure's, an event's. An event's delivery is stamped with the instant it was emitted, so no erasure can fall between the event and its job (CodeRabbit on #247).
     - **A retry keeps when the job was first enqueued.** An admin's retry queues it as a new job, and the new job takes the old one's `created_at`, so a delivery from before an erasure stays older than it (Codex on #247).
  3. **downloads 0.1.6** keeps an erasure for at least 30 days, and for as long as a `downloads.deliver` enqueued before it may still run.
- **Alternatives:**
  - **`events.oldest_delivery(listener)`.** Not taken: the same rule for every job is simpler, and covers a module's own queued jobs too.
  - **Keeping erasures forever.** Not taken: they're small, but a record kept with no end goes against keeping only what's needed. The rule above keeps one exactly as long as it can matter.
  - **Keeping an erasure longer, by a margin for clock skew** (CodeRabbit's other way). Not taken: stamping both times from one clock removes the skew instead of guessing how big it could be.
  - **A migration giving each waiting delivery its event's `emitted_at` as its enqueue time** (CodeRabbit on #247), for rows stamped before this change, a retry's time among them. Not taken: there are none. The one site on MechFrame, VM Website's staging, has taken no order (Stripe isn't connected) and has no members, so no `downloads.deliver` was ever enqueued there (its `CLAUDE.md`, 2026-12-11), and every new site starts on this kernel.
  - **Wiping an erased person from queued payloads.** Not taken: the kernel would have to read and edit other modules' payloads. The kept erasure already makes the delivery make nothing.
- **Consequences:**
  - Any module that keeps a record "until a late delivery can't arrive" now has a rule to read, instead of a guessed window.
  - The query reads one name's unpruned rows once per erasure. No index is needed.
- **See:** `dev plans/contracts/jobs-oldest.md`; decisions 0035, 0036 and 0088.
