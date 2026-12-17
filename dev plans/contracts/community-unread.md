---
feature: Unread counts in community's channels, the `community` module 0.3.0 (decision 0106)
status: approved
approved: 2026-12-13, §8's five answers, each as recommended
plan: `dev plans/done/2026-12-12-side-lane-m32-owner-picks.md` §4; the owner picked the gap on 2026-12-12
pr: "#259"
---

# Contract: unread counts in community's channels

## 1. Goal

A signed-in member sees, beside each channel on the Community page, how many messages are new to them since they last read it. The number grows while the page is open and goes when they read the channel, in every tab they have open. Today nothing says that a channel moved while they were away; only direct messages have an unread mark.

## 2. Interfaces

**Routes,** under `/api/community`, every refusal a `community.*` problem as today:

| Route | Access | What |
|---|---|---|
| `GET /` | `public`, `optional_user` | `ChannelCard` gains `unread: int \| null`, 0 to 100, where 100 means "more than 99". Null where nothing is counted: for a visitor, in a channel the reader can't open, and in one they never opened |
| `GET /channels/{slug}/messages` | as today | The newest page gains `new_from: {id, at} \| null`: the first message new to the reader, and when it was posted. Null with nothing new |
| `POST /channels/{slug}/read` | `current_user` | `ReadTo {message: id \| null}` → 204: read up to that message. 404 `community.not_found` for a message that isn't in that channel's feed or that the reader can't see; the channel's own refusals as `GET …/messages` |

- **What counts:** a message shown to everyone in the channel's feed and first shown after the reader's mark, so one a moderator lets through later still counts (`coalesce(told_at, created_at)`). Announcements count while their thing is live.
- **What doesn't:** the reader's own messages, held and hidden ones, deleted ones, and replies inside a thread (`community.reply` already tells their people).
- **The mark never goes back:** the server keeps the later of the two, so a slow tab can't make read messages unread. Naming a message, not "now", keeps one that arrives meanwhile unread: the mark stops short of the first message that shows below the one named.
- **Live,** on the socket already open: a signed-in socket gets `channel.count {channel, unread}`, its reader's count as it is now in a channel they've opened and may read, the one it watches included (scrolled up, it's unread there too): when someone else's message first shows in the feed, when one that showed there goes or comes back (deleted, hidden, held after an edit, let through again), and in each of their tabs when one of them reads further. Always the count, never "one more", so one told late counts nothing twice. A visitor's socket gets none. The `NOTIFY` names ids only, as now; who may read is decided per reader, once per channel and delivery.
- **The page** marks the open channel read when its newest message shows on the screen, the feed at its end and the tab in front (the feed's top showing isn't enough, in a window too short for the rest): on opening, on an arrival at the feed's end, and on scrolling to the end; at most one request every 5 seconds, the last one always sent. While the reader is scrolled up, or in another tab, the open channel counts like the rest.
- **The "New" line:** opening a channel with unread messages draws a line, "New", over the first of them, where the reader's mark was when the page opened it. It stays until they leave the channel, so it doesn't move as they read; a message that arrives while they're there adds none. The page still opens at the newest message. The server says where the line goes (`new_from`) rather than the reader's mark: what counts as new is its rule (a message let through late, an announcement whose thing has gone), and the page knows neither. Over the next message once that one's deleted, and over the first shown while it's on an earlier page.
- **A channel never opened** has no mark and counts nothing. Opening it makes the mark, even when it's empty: `ReadTo.message` may be null, and the mark is then when the channel was made, so a message that comes while that request is on its way stays unread.
- **Screen readers:** the channel's link reads "general, 3 unread" ("more than 99 unread" past 99), as Messages reads ", unread" today. Arrivals aren't announced.

## 3. Data

`community_0003_channel_reads.py`, on the branch `community`, after `community_0002`. No row-level security, as the module's other tables: the routes check the person.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `community_channel_read` | `channel_id` | `UUID` | no | PK; → `community_channel` `ON DELETE CASCADE` |
| | `user_id` | `UUID` | no | PK; → `auth_user` `ON DELETE CASCADE`; index |
| | `read_at` | `timestamptz` | no | when the last message read was first shown |

The count reads at most 100 rows a channel, one query however many channels, on a new partial index of `community_message`: `ix_community_message_unread`, (`channel_id`, `coalesce(told_at, created_at)`) where it's shown and in no thread. The index the module had is by `created_at`, which a message let through later isn't at.

## 4. Files

- **New:** `migrations/community_0003_channel_reads.py`, `backend/community/reads.py`, `backend/community/things.py` (the announcements' lookup, moved out of `service.py` for both), `web/reads.ts`, `tests/backend/test_reads.py`, `docs/decisions/0106-channel-unread.md`.
- **Changed:** `models.py`, `schemas.py`, `router.py`, `service.py` (the overview), `live.py`, `privacy.py`, `web/live.ts`, `web/pages/Community.tsx`, `web/community.css`, `module.json` 0.3.0, `MODULE.md`, `CHANGELOG.md`, `boards.spec.ts`; the generated files. No kernel change and no new setting.

## 5. Conventions this follows

`dev plans/contracts/community.md` and `community-dms.md`; the Messages inbox's read marks (`dms.py`); skill `alembic-multi-module-migrations`; memory notes "New module: hidden tests" and "Race tests that really race".

## 6. Non-goals

- Pinned messages: a contract of their own, after this (§8, 5).
- Who has read a message; muting a channel; a number on the site's header or the browser's tab; email or push.
- Unread marks inside threads.

## 7. Acceptance

- `tests/backend/test_reads.py`: each thing that counts and each that doesn't; a held message let through after a read; the cap; a visitor's and a locked channel's 0; the mark never going back, with two tabs at once on separate sessions; a message from another channel refused; export lists the marks, erase removes them; the migration's round trip; the overview's number of queries doesn't grow with the channels.
- The hub on the real Postgres: `channel.count` reaches each member who has opened the channel and may read it when a message comes, goes or comes back, never its author, one who may not read it or a visitor; the reader's sockets alone when they read; and has each message once however late it's told.
- `tests/contract/`: the route over HTTP alone. Web: the count drawn, growing, cleared on reading, kept while scrolled up or hidden, its accessible name; both themes, axe clean.
- E2e: two browsers; one posts in a channel the other isn't on, whose count shows with no reload and goes when they open it. `boards.spec.ts` measures it to VM Website's board.
- **Live:** VM Website's board check, before it lands.

## 8. The owner's answers (2026-12-13)

1. **A number** beside the channel, up to 99+, not a dot. *As recommended.*
2. **A channel never opened** shows no mark until they first open it. *As recommended.*
3. **A "New" line** in the feed where the unread messages start. *As recommended.*
4. **`#announcements`** counts too. *As recommended.*
5. **Pinned messages** are a job of their own, after this. *As recommended.*

VM Website draws the number and the "New" line first; the server side starts without them.

## 9. As built

VM Website's board is its commit `48809f8`, canvas 174 (its owner's pick, "A, orange"). §2 and §3 above were brought up to what was built: `new_from` in place of `read_at`, null in place of 0 where nothing is counted, `channel.count` alone on the socket, to a watching one too, the index, and the empty channel's mark.
