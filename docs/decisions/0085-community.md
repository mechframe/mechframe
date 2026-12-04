# 0085: community 0.1.0, the channels, live through Postgres

- **Date:** 2026-12-03
- **Status:** Decided. The owner approved `dev plans/contracts/community.md` on 2026-12-02 (§8's twelve answers, eight as recommended), and the main lane cleared the kernel change for community's PR the same day. Applied with community 0.1.0.
- **Context:**
  - The Vibrant Mindz site's Community page (module plan §8) needs channels anyone reads, members write in, live: new messages, edits and who's typing arrive while the page is open. SPEC 2 named "FastAPI WebSockets; Redis pub/sub once a site runs more than one worker", and no module had a socket yet.
  - VybeMindz's chat (read only) fanned out inside one process, took the session token in the socket's address, never enforced slow mode and never closed a banned person's socket.
  - Community holds a message for two reasons of its own, a new member's link and the same words again, and the kernel's queue words only the reasons it knows.
- **Decision:**
  1. **Writes go over HTTP; the socket only tells.** Posting, editing and deleting are ordinary routes under the kernel's session, same-origin, rate and time-out checks; the socket (`WEBSOCKET /api/community/live`) watches one channel, sends typing and answers pings.
  2. **Fan-out through Postgres, no broker:** a change calls `pg_notify('community_live', …)` inside its own transaction, so nothing is told before it commits; typing goes the same way and is never stored. Each web process holds one asyncpg connection that `LISTEN`s, opened with its first socket and closed with its last, and draws each change once per reader as that reader may see it (a held message to its author only). It lives in community's `live.py` until a second module needs it, then moves to the kernel. SPEC 2's Realtime row says so.
  3. **Who's on a socket:** `POST /live/ticket` answers a 60-second ticket sealed with the kernel's `crypto` (`ENCRYPTION_KEYS`), naming the account and a hash of its session cookie; the socket's handshake checks the ticket against the cookie it carries, so a ticket alone opens nothing. A socket's `Origin` must be the address it came in on or `SITE_URL`'s. A signed-in socket lives 10 minutes; the listeners to `auth.user.suspended`, `auth.user.role_changed` and `auth.user.deleted` close an account's sockets on every process at once.
  4. **Presence** is a row per account (`community_presence`), marked every 30 seconds by each process for its signed-in sockets; online is seen within 75. Names go only to a signed-in reader.
  5. **Holds, never drops:** the kernel's filters, then a link from an account younger than `new_member_days`, then the same words as one of the author's last 3 in that channel within 10 minutes. `moderation.FILTER_REASONS` gains `new_member` and `repeat` (SPEC 6's moderation row); the queue words both.
  6. **Slow mode** is checked under `pg_advisory_xact_lock` per person and channel, so two posts at once can't both pass; 429 `community.slow` with `wait_seconds` and `Retry-After`.
  7. **Announcements:** a listener to `kernel.content.published` posts one card in each open channel whose `announces` lists the type, once per channel and thing (a unique key), drawn per read through `kernel.refs` and left out while the thing isn't live. A blog post is the exception (the owner, 2026-12-03): it's announced only when its writer chose "Post to community", which community reads from blog's own `blog.post.published` in a view of its own, importing nothing of blog's.
  8. **Answers' names** are community's own (`Author`, `Mentionable`, `ChannelOrder`, `ThreadView`; the contract's `Person` is `Author`), since the generated specs are made from one app, where a second `Person`, `People`, `Order` or `Thread` renames the kernel's, roster's and comments' in theirs.
- **Alternatives:**
  - Redis pub/sub (SPEC 2 as it stood). Not taken: a new service on every site for one module, when Postgres already delivers after commit.
  - Fan-out inside one process (VybeMindz's). Not taken: the worker and a second web process would never reach the sockets.
  - The session cookie on the socket alone, no ticket. Not taken: a ticket ties the socket to one sign-in for a minute, and the cookie check keeps a leaked ticket useless.
  - A raw Starlette `WebSocketRoute`. Not taken: it escapes the kernel's check that every route declares its access; the socket is a FastAPI route declared `public`.
- **Consequences:**
  - Limits (5 sockets an account, 20 an address) are per process.
  - Each process with sockets holds one more Postgres connection.
  - The template's Vite proxy needs `ws: true` for `/api/community/live` in development.
  - A type whose module sends its own choice, as blog does, is announced by that event rather than the kernel's; blog is the only one so far.
  - New problem codes beyond the contract's: `community.bad_mention` 422, `community.bad_cursor` 422, `community.slug_taken` 409, `community.bad_order` 422; the socket's close codes 4401 (ticket), 4403 (may not read), 4404 (no such channel), 4408 (no pong), 4429 (too many), 1008 (a frame it can't read) and 1012 (the hub restarting).
- **See:** `dev plans/contracts/community.md` (and its "Changes after approval"), `dev plans/contracts/community-dms.md`; SPEC 2, 6 and the change log; decisions 0039, 0052, 0069, 0072 and 0078.
