---
feature: Unread counts in community's channels, the `community` module 0.3.0 (decision 0106)
status: approved
approved: 2026-12-13, §8's five answers, each as recommended
plan: `dev plans/2026-12-12-side-lane-m32-owner-picks.md` §4; the owner picked the gap on 2026-12-12
pr: — (read from GitHub just before the push)
---

# Contract: unread counts in community's channels

## 1. Goal

A signed-in member sees, beside each channel on the Community page, how many messages are new to them since they last read it. The number grows while the page is open and goes when they read the channel, in every tab they have open. Today nothing says that a channel moved while they were away; only direct messages have an unread mark.

## 2. Interfaces

**Routes,** under `/api/community`, every refusal a `community.*` problem as today:

| Route | Access | What |
|---|---|---|
| `GET /` | `public`, `optional_user` | `ChannelCard` gains `unread: int`, 0 to 100, where 100 means "more than 99". 0 for a visitor and for a channel the reader can't open |
| `POST /channels/{slug}/read` | `current_user` | `ChannelRead {message: id}` → 204: read up to that message. 404 `community.not_found` for a message that isn't in that channel or that the reader can't see; the channel's own refusals as `GET …/messages` |

- **What counts:** a message shown to everyone in the channel's feed and first shown after the reader's mark, so one a moderator lets through later still counts (`coalesce(told_at, created_at)`). Announcements count while their thing is live.
- **What doesn't:** the reader's own messages, held and hidden ones, deleted ones, and replies inside a thread (`community.reply` already tells their people).
- **The mark never goes back:** the server keeps the later of the two, so a slow tab can't make read messages unread. Naming a message, not "now", keeps one that arrives meanwhile unread.
- **Live,** on the socket already open: a signed-in socket gets `channel.unread {channel}` when a message shows in a channel it may read but isn't watching, and `channel.read {channel, unread}` in the reader's other tabs when one of them reads. A visitor's socket gets neither. The `NOTIFY` names ids only, as now; who may read is decided per reader, once per channel and delivery.
- **The page** marks the open channel read when its newest message is in view and the tab is visible: on opening, on an arrival at the feed's end, and on scrolling to the end; at most one request every 5 seconds, the last one always sent. While the reader is scrolled up, or in another tab, the open channel counts like the rest.
- **The "New" line:** opening a channel with unread messages draws a line, "New", over the first of them, where the reader's mark was when the page opened it. It stays until they leave the channel, so it doesn't move as they read; a message that arrives while they're there adds none. The page still opens at the newest message. `Messages` gains `read_at`, the reader's mark (null for a visitor or a channel never opened), so the page knows where the line goes.
- **A channel never opened** has no mark and counts nothing. Opening it makes the mark, even when it's empty: `ChannelRead.message` may be null, which marks it read as of now.
- **Screen readers:** the channel's link reads "general, 3 unread" ("more than 99 unread" past 99), as Messages reads ", unread" today. Arrivals aren't announced.

## 3. Data

`community_0003_channel_reads.py`, on the branch `community`, after `community_0002`. No row-level security, as the module's other tables: the routes check the person.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `community_channel_read` | `channel_id` | `UUID` | no | PK; → `community_channel` `ON DELETE CASCADE` |
| | `user_id` | `UUID` | no | PK; → `auth_user` `ON DELETE CASCADE`; index |
| | `read_at` | `timestamptz` | no | when the last message read was first shown |

The count reads at most 100 rows a channel, on the index `community_message` already has.

## 4. Files

- **New:** `migrations/community_0003_channel_reads.py`, `backend/community/reads.py`, `tests/backend/test_reads.py`, `docs/decisions/0106-channel-unread.md`.
- **Changed:** `models.py`, `schemas.py`, `router.py`, `service.py` (the overview), `live.py`, `privacy.py`, `web/live.ts`, `web/pages/Community.tsx`, `web/community.css`, `module.json` 0.3.0, `MODULE.md`, `CHANGELOG.md`, `boards.spec.ts`; the generated files. No kernel change and no new setting.

## 5. Conventions this follows

`dev plans/contracts/community.md` and `community-dms.md`; the Messages inbox's read marks (`dms.py`); skill `alembic-multi-module-migrations`; memory notes "New module: hidden tests" and "Race tests that really race".

## 6. Non-goals

- Pinned messages: a contract of their own, after this (§8, 5).
- Who has read a message; muting a channel; a number on the site's header or the browser's tab; email or push.
- Unread marks inside threads.

## 7. Acceptance

- `tests/backend/test_reads.py`: each thing that counts and each that doesn't; a held message let through after a read; the cap; a visitor's and a locked channel's 0; the mark never going back, with two tabs at once on separate sessions; a message from another channel refused; export lists the marks, erase removes them; the migration's round trip; the overview's number of queries doesn't grow with the channels.
- The hub on the real Postgres: `channel.unread` reaches a member not watching, never one who may not read or a visitor; `channel.read` reaches the reader's other socket alone.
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
