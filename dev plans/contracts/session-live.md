---
feature: "A module asks the kernel whether a session still counts: `kernel.session_live` (decision 0101)"
status: approved
approved: 2026-12-11, the owner ("Let's do all of them in order": the third of the side lane's four kernel asks; the technical calls are the agent's)
plan: `dev plans/2026-12-11-side-lane-m29-anyof-landing.md`, section 4's third kernel ask (#214's "a public `is_live`")
pr: — (read from GitHub just before the push)
---

# Contract: `kernel.session_live`

## 1. Goal

A module that holds a session's hash rather than a request, such as community's live socket, asks the kernel whether that session still counts, by the kernel's own rule.

Today community reads the kernel's private `auth_session` and `auth_user` tables itself and checks only the stored end, the epoch and the account's status. So:

- **A session idle past its limit** keeps its socket open. So does a member made staff past staff limits. It closes up to 10 minutes later, when the socket's ticket is renewed over HTTP.
- **A change to the kernel's session table** would break community without a word, though SPEC 6 says modules reach the kernel only through its public surface.

After this change, the socket closes at its next 30-second check, and community no longer reads `auth_session`.

## 2. Interfaces

- **The kernel** (`kernel/backend/kernel/auth/sessions.py`, public as `kernel.session_live`):
  ```python
  async def session_live(db: AsyncSession, user_id: uuid.UUID, token_hash: str) -> bool
  ```
  It's True while the account's session with that token's SHA-256 exists and passes `is_live`:
  - the account is active, and the session's epoch is the account's;
  - it's inside its absolute and idle limits;
  - for a staff account, the shorter staff limits apply, a member made staff included.

  It reads both rows fresh, and never writes: asking isn't a visit, so it never keeps a session alive. Its lifetimes are the ones the kernel's own HTTP check uses when a site sets none (SPEC 14.5, Q6). Once Q6's site settings arrive from the database, both will read them.
- **community 0.2.2:** `service.session_counts(db, user_id, token_hash)` returns `kernel.session_live(...)`, and its private `auth_session` table is gone. The hub asks it, as now, when a socket opens and at each 30-second ping.

## 3. Data

None. Every check reads one session row by its hash (`auth_session`'s unique `token_hash`), the account, and whether it holds a role but `member`.

## 4. Files

- `kernel/backend/kernel/auth/sessions.py` and `kernel/backend/kernel/__init__.py`;
- `kernel/tests/auth/test_session_live.py` (new);
- `modules/community/backend/community/service.py`, with its `tests/backend/test_live.py`;
- SPEC section 6's surface table and the change log;
- decision 0101;
- community 0.2.2: `module.json`, `CHANGELOG.md` and `MODULE.md`;
- the generated `catalog.json`, `docs/HOST-VARIABLES.md` and community's `openapi.json` (the version only).

## 5. Conventions this follows

SPEC 6 (the public surface; semver), SPEC 14.5 (session lifetimes), decision 0085 (community's socket and its ticket).

## 6. Non-goals

- **The kernel's `users`, `roles` and grants tables,** which community also reads for names, badges and permissions. They're separate asks, and none of them changes what a socket may do.
- **`app.state.session_lifetimes`:** nothing outside the kernel sets it (checked), and the site settings will come from the database.
- **A socket keeping its session alive:** the 10-minute ticket over HTTP still touches the session as any request does.

## 7. Acceptance

1. A live session counts, and asking doesn't touch `last_seen_at`.
2. Idle past the limit, it doesn't count, though its stored end is 30 days off.
3. A member made staff: it counts at 8 hours less a minute idle, and not past 8 hours.
4. An ended epoch, a suspension or the end passed doesn't count; neither does another account's session or an unknown hash.
5. community: a socket whose session is idle 15 days closes 4401 at the next tick, seen failing first: it stayed open and closed later for a missed pong, 4408.

## 8. Open questions

None: the owner chose this job, and its calls are technical.
