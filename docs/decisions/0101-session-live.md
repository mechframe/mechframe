# 0101: A module asks the kernel whether a session still counts, `kernel.session_live`

- **Date:** 2026-12-11
- **Status:** Decided; applied with its PR. The owner chose this job ("Let's do all of them in order"): the side lane's third kernel ask, #214's "a public `is_live`". The contract is `dev plans/contracts/session-live.md`.
- **Context:**
  - community's live socket holds a session's hash, not a request, so it couldn't use the kernel's session dependency.
  - It read `auth_session` and `auth_user` itself and checked the stored end, the epoch and the account's status (decision 0085). It couldn't check the idle limit or a member made staff, and it tied community to the kernel's private tables.
- **Decision:**
  1. **`kernel.session_live(db, user_id, token_hash) -> bool`,** public: the session with that token's SHA-256, the account's, checked by `is_live`'s rule (status, epoch, absolute and idle limits, staff limits once the account holds a role but `member`).
  2. **It only reads.** Asking isn't a visit, so it never keeps a session alive.
  3. **Its lifetimes are the kernel's own** (SPEC 14.5). Q6's site settings, when they arrive from the database, are read by it and by the HTTP check alike.
  4. **community 0.2.2** asks it when a socket opens and at each 30-second ping, and its private `auth_session` table is gone.
- **Alternatives:**
  - **Exporting `is_live` itself.** Not taken: it needs the session and user rows and the staff flag, which a module would then read from private tables again.
  - **Passing the lifetimes in.** Not taken: `Lifetimes` is private, nothing outside the kernel sets them, and the database will carry them.
  - **Leaving it to the 10-minute ticket.** Not taken: the owner chose the change, and the private-table read was the larger problem.
- **Consequences:**
  - An idle or expired session's socket closes within 30 seconds, not up to 10 minutes later.
  - The next module with a live connection asks the same thing in one call.
  - community still reads the kernel's users, roles and grants tables for names and permissions. Those are separate asks.
- **See:** `dev plans/contracts/session-live.md`; decisions 0003, 0085.
