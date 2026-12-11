# 0079: `auth.user.verified` names the address it confirmed

- **Date:** 2026-12-11
- **Status:** Decided; applied with its PR. The owner chose this job ("Let's do all of them in order") and the address kept plain in the queue ("Plain, like shop's event"), as recommended. The contract is `dev plans/contracts/verified-address.md`.
- **Context:**
  - The event said only `{user_id}`. downloads hears it to join a guest's purchases at the address an account confirms (decision 0088). It read the account's address when its delivery ran, not the one confirmed.
  - An account that confirmed A, then B, before the worker ran lost A's purchases: they stayed a guest's.
- **Decision:**
  1. **Version 2:** `auth.user.verified` is `{user_id, email}`, `email` the address confirmed, as the account holds it. A payload refuses fields it doesn't declare, so this is a new version (minor, SPEC 13), as blog's v2 was.
  2. **Emitted** where v1 was, each with its address: sign-up's link and a reset that confirms (the account's), an email change's confirmation (the new one), an outside sign-in's account (the provider's verified one).
  3. **downloads 0.1.5** joins the guest grants at the address the event names, whatever the account holds now. A v1 delivery still queued joins on the account's confirmed address, as before.
  4. **Kept plain:** the address sits in the delivery's job row until it's pruned (7 days after it runs, 30 after it dies), as `shop.order.paid`'s buyer address already does.
- **Alternatives:**
  - **Sealed deliveries** (encrypted at rest, wiped when the job ends). Not taken (the owner): a dead sealed delivery can't be retried once its payload is wiped, and events would need a new kernel rule.
  - **Reading the address from the security activity log at delivery.** Not taken: the log is for people, not a contract, and it would tie every listener to the kernel's private tables.
  - **Keeping v1 and having downloads compare `email_verified_at`.** Not taken: it can tell that the address moved, but not which one was confirmed.
- **Consequences:**
  - A listener's own view MUST take `email` as optional while v1 deliveries may still be queued, as downloads' does.
  - The job table holds one more kind of plain address. A site that seals event payloads later will move both this event and shop's together.
- **See:** `dev plans/contracts/verified-address.md`; decisions 0036, 0088 and 0095.
