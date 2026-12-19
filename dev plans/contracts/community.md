---
feature: Community's channels, the `community` module 0.1.0 (decision 0085; module plan §8; step 4, the first of two)
status: approved
approved: 2026-12-02, §8's twelve answers, each answered (eight as recommended); §2's detail for what they added was written after, from them
plan: `dev plans/2026-12-02-side-lane-m20-community-contract.md` §4
pr: — (read from GitHub just before the push)
---

# Contract: community, the channels

Direct messages are the second half, community 0.2.0: `dev plans/contracts/community-dms.md`. The site takes community once both are in (§8, 12).

## 1. Goal

On the site's Community page anyone reads the channels open to them (`#announcements`, `#general`, `#new-music`, `#rap-battles`, `#art` on Vibrant Mindz), and new messages, edits and who's typing arrive while the page is open. A signed-in member with a verified address writes, replies to a message or in its thread, @mentions someone, gives a message Fire, and edits their own for 15 minutes or deletes it. `#announcements` posts by itself when a release, a blog post or (later) a product goes live. Staff run the channels on Admin › Community › Channels, and a channel can be for a paid plan's members (hook 9). Reports and held messages go to the kernel's moderation queue. VM Website's Community, AdminChannels and AdminModeration boards draw part of it; the rest is drawn first (§8, 10).

## 2. Interfaces

**Depends on, before the build:** hook 9, entitlements (§8, 5), whose `entitlements.granted(db, user, kind, resource_ids)` gives the channel list and the socket the channels of the kind `community.channel` a person may open (the main lane's draft, `dev plans/contracts/entitlements.md` §2, for the owner's approval); the kernel's Moderation queue screen, a kernel PR of its own (§8, 9); VM Website's boards for threads, presence, typing, the mention picker and editing (§8, 10). **Kernel change,** the main lane's OK given 2026-12-02, in community's own PR, tests first: `moderation.FILTER_REASONS` gains `new_member` and `repeat`.

**Routes,** under `/api/community`; every answer an `Answer`, every error a problem with a `community.*` code:

| Route | Access | What |
|---|---|---|
| `GET /` | `public`, `optional_user` | `Community {channels: [ChannelCard], artists: [Person], fans: int, online: Online, sign_up: str}` |
| `GET /channels/{slug}/messages?before=` | `public`, `optional_user` | `Messages {items: [MessageView], before}`: 50 a page, oldest first, thread replies left out; no `before` is the newest page |
| `GET /messages/{id}/thread` | as its channel | The root and its thread, oldest first |
| `POST /channels/{slug}/messages` | `moderation.can_post`, a verified address, `COMMUNITY_RATE_LIMIT` | `NewMessage {body, reply_to?, thread?}` → 201 `MessageView` |
| `PATCH /messages/{id}` | the author, `moderation.can_post`, within 15 minutes | `{body}` → `MessageView`, marked edited, screened again |
| `DELETE /messages/{id}` | the author, any time | 204; gone for everyone |
| `GET /channels/{slug}/people?q=` | `current_user`, verified, `30/1m` | The mention picker: up to 8 `{id, name, badge}` who may read the channel, by name |
| `POST /live/ticket`; `WEBSOCKET /live?ticket=` | `current_user`; `public` | The live socket, below |
| `GET`, `POST /admin/channels`; `PUT /admin/channels/{id}`, `/order`; `POST /admin/channels/{id}/archive`, `/restore` | `community.channel.manage` | `AdminChannel`s, with `announceable: [{type, label}]`; an archived channel leaves the page and keeps its messages |

- `ChannelCard {id, slug, topic, announces, can_read, can_post, offers, slow_seconds, wait_seconds}`: a channel the reader may not read shows locked, with hook 9's `offers` for a paid one; a roles-only channel is left out for anyone without the role. `MessageView {id, at, edited, author: {id, name, badge} | null, html | null, reply_to: {id, name} | null, thread: {count, last_at} | null, card: {heading, title, line, image, path} | null, mine, held}`. `Online {names: [str], count: int}`: names only for a signed-in reader.
- **Who reads:** `everyone`, `members`, `roles` (`read_roles`) or `entitled` (hook 9 grants the kind `community.channel` for it). **Who posts:** `members` or `roles` (`post_roles`), among those who may read, or `nobody` (only what posts by itself). The board's "The collective only" is `roles` with `["artist"]`. An owner reads and posts everywhere.
- **The words:** 1 to 2,000 characters of plain text, rendered per read as comments' are: escaped, line breaks kept, links with `rel="ugc nofollow noopener"`, cleaned by nh3. A mention is stored as `<@account id>` and drawn as `@` and the account's name now; at most 10, each someone who may read the channel. A reply and a thread name a shown message in the same channel; a thread's root is a channel message, never a thread reply.
- **Held, never dropped** (`moderation.hold`; its author sees it marked, nobody else; a dismissal shows it): the kernel's filters; a link from an account younger than `new_member_days` (the owner's 7, 2026-11-18); the same words as one of the author's last 3 there within 10 minutes. An edit is screened the same way: one held goes from every other reader's view as a delete does (`message.gone` to their sockets, `message.changed` to its author's), and a dismissal sends it again as `message.new`.
- **Slow mode:** `slow_seconds`, 0 to 21,600, between one person's messages in a channel, under an advisory lock per person and channel; `community.slow` 429 with `wait_seconds`. Holders of `community.channel.manage` aren't slowed.
- **Deleting** a message its thread hangs on leaves "This message was deleted." (`removed`); any other is gone, and a reply to it loses its "Replying to".
- **The refusals:** `community.not_found` 404, `community.members_only` 403, `community.no_access` 403 (hook 9), `community.may_not_post` 403, `community.email_unverified` 403, `community.slow` 429, `community.bad_reply` 422, `community.too_late` 409 (editing after 15 minutes), `community.not_yours` 403; the kernel's 401, 403 `kernel.timed_out` and 429.
- **Reactions:** `<ReactionParts type="community.message" id keys={["fire"]} small />`, the board's Fire pill, so community requires no module. `refs.py` gives `community.message` (`find`: live while shown and its channel open; `pick`: nothing).
- **Reports:** the kernel's `POST /api/kernel/moderation/reports` with `{type: "community.message", id}`; the kind's actions are `hide` (its author still sees it) and `delete`. Announcements can't be reported.
- **Notices** (`notifications.notify`, in the site by default): `community.reply` to the author replied to, inline or in their thread; `community.mention` to each person mentioned, once, when the message shows.

**What posts by itself:** a listener to the kernel's `kernel.content.published {type, id}` posts one card in each open channel whose `announces` lists that type, once per channel and thing, whatever module gave it. The card is drawn per read through `refs.find`, and left out while the thing isn't live. `announceable` is `refs.types` narrowed to `lifecycle.model_of`. Headings: `discography.release` "New release", `blog.post` "New on the blog", `shop.product` "New in the Marketplace", any other "New in {label}". The author is the site's name, with the badge "Automatic".

**Live** (`live.py`; §8, 7):
- **Writes go over HTTP; the socket tells.** The client sends `{"watch": slug}`, `{"typing": slug, "thread"?: id}` (at most every 3 seconds) and `{"pong": n}`. The server sends `message.new`, `message.changed {message}`, `message.gone {id}`, `thread.changed {id, count, last_at}`, `typing {name, thread}`, `online {names, count}`, `channels.changed` and `ping` every 30 seconds; and, once a watch is in place, `watching {channel}`, so the page reads again for what was sent between its read and the watch (0.4.2).
- **Fan-out through Postgres,** no new service: a change calls `pg_notify('community_live', ids)` in its own transaction, so nothing is told before it commits; typing goes the same way and is never stored. Each web process holds one asyncpg connection that `LISTEN`s, started with its first socket; it reads a message once and sends it to its sockets watching that channel that may read it. The worker, run as its own service, reaches them the same way.
- **Presence:** each process marks its signed-in sockets' accounts in `community_presence` every 30 seconds; online is seen within the last 75. Each process reads the set on that tick and sends `online` when it changes.
- **Who's on a socket:** `POST /live/ticket` is an ordinary signed-in request, under the kernel's session and same-origin checks; the ticket, signed with `SECRET_KEY`, names the account and its session and lasts 60 seconds. A signed-in socket lives 10 minutes, then takes a new ticket. Signed out, it sees `everyone` channels. Listeners to `auth.user.suspended`, `auth.user.role_changed` and `auth.user.deleted` close an account's sockets at once.
- **Limits:** 5 sockets an account, 20 an address. The client reconnects after 1, 2, 4… up to 30 seconds (VybeMindz's back-off), then reads the newest page and any open thread again and puts them in place of what it showed, so a message edited, held or deleted meanwhile is right; it reads them the same way every 20 seconds while it can't connect.

**The port, from VybeMindz** (read only: `backend/app/routers/channels.py`, `messages.py`, `ws.py`, `ws/manager.py`, `models/__init__.py`). Lifted: a channel's slug, position and slow mode; a reply as a pointer; paging by cursor; edits and deletes by the author; the socket's watch, typing and ping, and its back-off. Fixed: its socket took the session token in the address and fanned out inside one process; no backfill; slow mode never enforced; no cap on length or rate; a ban never closed a socket; mentions never reached the server; typing never expired. Not lifted: its accounts, roles and invites (the kernel's), E2E, uploads, GIFs, polls, bookmarks, search, its Zustand UI.

**The web:** pages `/community` (the first channel) and `/community/:slug` (`messages` is reserved for 0.2.0); `nav.admin` "Channels" (section Community, `community.channel.manage`), page `/admin/community`: the AdminChannels board, its "Anyone can join" a line naming the kernel's sign-up mode with a link to Settings › Site, its DM switches 0.2.0's. Drag and the keyboard reorder, as Players does.

**Settings** (section `community`, the kernel's settings route under `kernel.settings.manage`; the Channels screen saves them): `hold_new_member_links: bool = true`, `new_member_days: int = 7` (1 to 90), `hold_repeats: bool = true`, `badges: list[str] = ["artist"]` (the roles whose name shows; their holders are the board's Artists), `member_badge: str = "Fan"`. **Env:** `COMMUNITY_RATE_LIMIT`, `20/1m` per account. **Hooks:** export and erase (a person's messages; erase deletes them as above); seed (the board's five channels, in development only). **Server copy** (§8, 8): `/community` and `/community/<slug>`, each with its heading and line, every channel everyone may read with its topic, and `#announcements`' newest 20 cards as links; members' messages left out.

## 3. Data

Branch `community`, `community_0001_community.py`, `depends_on` `kernel_0002`; it grants `community.channel.manage` to admins and editors and makes no channels. No row-level security: each route checks the person and the channel.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `community_channel` | `id` | `UUID` | no | PK |
| | `slug` | `String(40)` | no | UNIQUE; CHECK `^[a-z0-9]+(-[a-z0-9]+)*$`, not `messages` |
| | `topic` | `String(200)` | yes | |
| | `position` | `Integer` | no | index |
| | `read`, `post` | `String(8)` | no | `everyone`, `members`; CHECK `read` in `everyone`, `members`, `roles`, `entitled`; `post` in `members`, `roles`, `nobody` |
| | `read_roles`, `post_roles` | `ARRAY(String(64))` | no | `{}` |
| | `slow_seconds` | `Integer` | no | `0`; CHECK 0 to 21600 |
| | `announces` | `ARRAY(String(80))` | no | `{}` |
| | `archived_at`, `created_at` | `timestamptz` | yes, no | `now()` |
| | `version` | `Integer` | no | `1`; CHECK `>= 1`; up with each save, archive and restore (added after approval) |
| `community_message` | `id` | `UUID` | no | PK |
| | `channel_id` | `UUID` | no | → `community_channel` `ON DELETE CASCADE`; index `(channel_id, thread_id, created_at, id)` |
| | `author_id` | `UUID` | yes | → `auth_user` `ON DELETE SET NULL`; index `(author_id, channel_id, created_at)` |
| | `body` | `Text` | yes | CHECK `length(body) <= 2000` |
| | `reply_to_id`, `thread_id` | `UUID` | yes | → `community_message`, `ON DELETE SET NULL` and `CASCADE`; index each |
| | `ref_type`, `ref_id` | `String(80)`, `UUID` | yes | an announcement's thing, no FK (SPEC 10); UNIQUE `(channel_id, ref_type, ref_id)`; CHECK both or neither, and never with `body` |
| | `status` | `String(8)` | no | `shown`; CHECK in `shown`, `held`, `hidden`, `removed`; `body` null only when `removed` or an announcement |
| | `reason` | `String(16)` | yes | why it's held |
| | `created_at`, `edited_at` | `timestamptz` | no, yes | `now()` |
| | `told_at` | `timestamptz` | yes | when its notices went, the first time it showed (added after approval) |
| `community_last_post` | `channel_id`, `user_id` | `UUID` | no | PK; → `community_channel` and `auth_user`, `ON DELETE CASCADE`; index `user_id` |
| | `posted_at` | `timestamptz` | no | when slow mode counts from (added after approval, below) |
| `community_presence` | `user_id` | `UUID` | no | PK, → `auth_user` `ON DELETE CASCADE` |
| | `seen_at` | `timestamptz` | no | index |

## 4. Files

- **New:** `modules/community/`, laid out as comments: `module.json` 0.1.0 `experimental`, no `requires.modules`; permission `community.channel.manage`; notifications `community.reply`, `community.mention`; grants none, the kind `community.channel` checked; listens `kernel.content.published`, `auth.user.suspended`, `auth.user.role_changed`, `auth.user.deleted`. `backend/community/` (`models.py`, `schemas.py`, `service.py`, `router.py`, `live.py`, `text.py`, `announce.py`, `moderation.py`, `refs.py`, `server_copy.py`, `events.py`, `privacy.py`, `seed.py`, `emails/`, an empty `public.py`); `migrations/`; `tests/`; `web/` (`module.web.ts`, `Community.tsx`, `Thread.tsx`, `Composer.tsx` with the picker, `AdminChannels.tsx`, `live.ts`, `community.css`, `schema.ts`); `docs/decisions/0085-community.md`.
- **Changed:** the kernel's `moderation.py` (§2); `SPEC.md` (2's Realtime row, 6's moderation line, the change log); `docs/progress.json`; the generated files.

## 5. Conventions this follows

`CLAUDE.md` (Rules; Two lanes); SPEC 2, 6 to 11 and 14.7; `dev plans/contracts/comments.md`, `reactions.md` and `hooks.md`; decisions 0035, 0039, 0052, 0068, 0069 and 0072; `k3-moderation.md`, `k3-notifications.md`; skills `mechframe-module-extractor`, `module-contract-lint`, `alembic-multi-module-migrations`; memory notes "New module: hidden tests" and "Race tests that really race".

## 6. Non-goals

- Direct messages (0.2.0) and end-to-end encryption.
- Pins and unread counts in channels; categories; invites (the kernel's sign-up mode).
- Uploads, pictures, GIFs, custom emojis, polls, bookmarks and search in messages (polls and bookmarks are wave 2b's); Markdown and embeds' players: plain words and links.
- Push or email per message; live reaction counts; avatars; names linked to roster.
- Voice and video rooms (`rooms`, wave 2b); a retention job.

## 7. Acceptance

- `tests/backend/`: each route's access by read and post scope (signed out, unverified, timed out, archived, not entitled); each refusal; slow mode with two posts at once (separate sessions); each hold, an edit held, a dismissal; replies, threads and mentions within a channel only, mention notices once; edits within 15 minutes; deletes, a thread's root left as removed; one card per channel and thing, none for a type not chosen, left out while not live; the moderation kind; tickets (expired, altered, another session's); the hub on the real Postgres: a `NOTIFY` reaches a listener, a socket that may not read is refused (4403), a suspension closes an account's sockets, typing and presence go out and expire; `refs` and the server copy; export and erase; the migration's round trip.
- `tests/contract/`: the routes and the socket over HTTP alone.
- Web: Community (each reader, posting, held, slow, a reply, a thread, the picker, an edit, delete, report, live arrivals, an edit held leaving another reader's view, typing, online, a reconnect putting right a message edited and one deleted meanwhile, a locked channel); AdminChannels (reorder by drag and keyboard, new, edit, archive, the switches); both themes; axe clean.
- E2e `community.spec.ts`: two browsers, one member posts and the other sees it and the typing line; signed out, `#announcements` shows a published post's card.
- `module-contract-lint`, `tests/` and `kernel/tests/contract/`, the brand check, `mechframe add community`, `mechframe check`. **Live:** VM Website's board check.

## 8. The owner's answers (2026-12-02)

1. **Direct messages:** plain ones in the first release (not the recommended "not yet"); E2E stays out. → `community-dms.md`.
2. **Threads, presence and typing:** all three (not the recommended "none"), drawn by VM Website first.
3. **@mentions:** yes, with a picker by account (not the recommended "not yet").
4. **Own messages:** delete any time, and edit within 15 minutes, marked edited (not the recommended "delete, no edit").
5. **Paid channels:** community waits for hook 9, so a channel can be for a plan's members (not the recommended "ship without").
6. **"Anyone can join":** a line naming the kernel's sign-up mode, with a link to Settings › Site. *As recommended.*
7. **Live:** Postgres `LISTEN`/`NOTIFY` inside community, amending SPEC 2 (decision 0085); to the kernel when a second module needs it. *As recommended.*
8. **Crawlers:** names, topics and announcement cards; no members' messages. *As recommended.*
9. **The kernel's Moderation queue screen:** built first, a kernel PR of its own, by whichever lane is free. *As recommended.*
10. **New screens:** VM Website draws them first (threads, online, typing, the picker, editing, the DM inbox and conversation) and confirms the words of the rest: the composer, a held message's "Waiting for a moderator. Only you can see this.", slow mode, the unverified and timed-out lines, a locked channel, an empty one, Delete's confirmation, Report's dialog, "Reconnecting…". *As recommended.*
11. **Who may DM whom:** see `community-dms.md` §8. *As recommended.*
12. **The split:** two contracts and two PRs, channels (0.1.0) then DMs (0.2.0); the site takes community once both are in. *As recommended.*

## Changes after approval

- **2026-12-02, CodeRabbit on #199:** an edit that's held goes from other readers' views as a delete does, and comes back at a dismissal; a reconnect reads the newest page and any open thread again in place of what it showed, so edits and deletes made meanwhile land (`after` is gone from the routes). With the main lane's word the same day: hook 9's `entitlements.granted` named, and the kernel change cleared for community's PR.
- **2026-12-03, the build (decision 0085):** `MessageView` gains `thread_id` (the channel message a thread reply is in), and an author's `id` is null for what posts by itself. The answers are named `Author` (the table's `Person`), `Mentionable`, `ChannelOrder` and `ThreadView`, so the generated specs keep the kernel's, roster's and comments' names. More refusals: `community.bad_mention` 422, `community.bad_cursor` 422, `community.slug_taken` 409, `community.bad_order` 422; the socket closes with 4401, 4403, 4404, 4408, 4429, 1008 or 1012. The ticket is sealed with the kernel's `crypto`, not signed with `SECRET_KEY`, and names a hash of the session cookie, checked against the cookie on the handshake; a socket's `Origin` must be its own address or `SITE_URL`'s. A process's LISTEN connection closes with its last socket; the limits are per process. The announcing is in `service.py` and the mails in `emails.py` (the kernel reads `EMAILS` there), so there's no `announce.py` or `emails/`. A held message's notices go when a dismissal shows it, unless it showed before (an edit held). The owner, the same day: a blog post is announced only when its writer chose "Post to community", read from blog's `blog.post.published` (its `post_to_community`), not the kernel's event; every other type as above.
- **2026-12-03, the web:** `MessageView` gains `source`, the stored words with each mention as `<@id>`, for its own author only, so an edit starts from them; `ChannelCard` gains `post`, so a visitor's foot says who posts there ("Join free to chat in #general."). The owner, the same day ("Build now, patch later"): the guest view and the Channels screen to the existing boards, the parts the boards don't draw yet to these words in the kit's look, and a later patch matches VM Website's drawings. The web's files are `pages/Community.tsx` (the thread in it), `pages/AdminChannels.tsx`, `Message.tsx`, `Report.tsx` and `words.ts` besides those named; the site template's Vite proxy gains `ws: true`.
- **2026-12-04, CodeRabbit and Codex on #214:** slow mode counts from `community_last_post`, a row per person and channel kept when a message goes, so deleting one doesn't end the wait; a manager's `wait_seconds` is 0, as the server lets them post. An erase locks a channel message before it asks whether a thread hangs on it. A socket reads its account again once it's joined, so a suspension or role change told meanwhile still closes it; who's online keeps going after a database error. A message's reference is never `open`: comments take none, so no comment's notice carries a restricted channel's words. `ThreadView` gains `channel` (its slug) and every socket frame about a channel names it, so a page shows a thread only under its own channel and drops a frame for one it has left. The web: slow mode's wait starts from the channel read again after a send; a refused channel is read again at once and watched again once a newer read has it; `channels.changed` is heard with no channel on screen; earlier messages merge with what arrived meanwhile and offer a retry; a mention is encoded only as the whole picked name; the Channels screen drags by id, shows a stored role the picker doesn't offer, says when the sign-up mode can't be read, and a save that ends late closes only its own dialog.
- **2026-12-04, CodeRabbit's second look at #214:** the socket checks the kernel session its ticket came from, as it opens and at each ping, so signing out or ending every session closes it within 30 seconds; a socket that fails its check after joining leaves the hub; a frame about a channel goes only to a socket still on that channel, and typing names the account (`id`). A reply's notice goes only to an author who still reads the channel; one held, edited and let through tells as a new message would (`told_at`); someone else's message in a channel the reader can't open answers as missing, not `community.not_yours`. The page cursor is a place in the channel (when and which message), so it reads after that message goes. Channels carry a `version`: a save sends it, and an older one is refused 409 `community.channel_changed` with the channel as it is (422 `community.version_needed` without one); at most 200 channels are open at once (409 `community.too_many_channels`), the most an order names. The picker looks past names that can't read the channel. The web: earlier pages are kept apart from the newest, so reading it again keeps them, and one deleted meanwhile stays gone; a failed read of the channels keeps the page; while a refused channel stays on screen and no newer read has it, the page isn't live and is read every 20 seconds; words typed after Send and a reply chosen meanwhile stay; an input method's Enter and Shift+Enter don't pick; the picker follows the caret and doesn't complete in front of a word; the message box is a textbox (a textarea takes no combobox role); both composers share slow mode's wait; a message let through goes in its place in time, and a deleted message whose last reply went goes too; a thread that fails to load offers Try again; each channel starts at its newest; the editor asks before dropping changes, names what's saving, and shows a type it announces that's no longer offered. Not in 0.1.0, as approved: message retention (§6). For the main lane and the owner: hook 11's `find` has no reader, so reactions can't apply a roles channel's read rule to a message's Fire (CodeRabbit, minor); a reader-aware reference contract is the kernel's change to make.
- **2026-12-04, CodeRabbit's third look at #214:** a socket's session check also reads the session's end (`expires_at`), and a socket on a plan's channel asks hook 9 again at each ping, closing 4403 once the plan ends; reading the channels again never takes a socket back to one it left; a page reads on past announcements whose thing went, in batches of 51 and at most 10, so it's a page of what the reader sees; a roles channel's picker asks Postgres for those holding a role it names, and any picker looks through at most 5 batches; the web reads the page again back to the place its oldest loaded message started, shows nothing of a thread a read again found gone, and keeps the Channels editor open when the list can't be read again. Its follow-ups on the second look's threads: a frame's channel is checked once the socket's turn to send comes; the deletes a page heard are kept 10 minutes rather than the last 200, for a read on its way, and watched so the query cache never collects them, and a read slower than that is read again; a page read again also reads down to earlier pages loaded meanwhile; and slow mode's wait counts from when it began in a composer that sat idle. Then: a plan check that fails closes the socket 1012 to come back and be asked again, rather than go on unchecked; what the socket said of a channel's messages (what went, edits, new ones) is kept 10 minutes and a read that was on its way meanwhile is brought up to it; and a page with none to show but more before it offers Earlier messages rather than "No messages yet." Then: a plan check that fails after the socket moved leaves its new channel alone; a thread's count heard meanwhile is replayed too; what the socket said is let go 10 minutes after the reader leaves the channel; a late Earlier messages answer never moves the place back nor repeats what's held; and turning slow mode off ends a wait already counting. Its idle limit stays the kernel's: a signed-in socket lasts 10 minutes, then asks for a ticket over HTTP. Nothing in the API's shape changed.
- **2026-12-04, VM Website's boards (0.1.2):** `Community` (the overview) gains `timed_out_until`, when the reader's time-out ends while one runs, so the page says it in the composer's place (CW3, the words VM Website's owner confirmed) rather than offering a composer the kernel refuses; a send that meets a time-out begun meanwhile (`kernel.timed_out`, 403) says the same. The server copy's description is the board's lead (CM6). The page runs full bleed, and Channels' editor is a card always shown beside the list, its rows moved with the arrow keys on their grip (CA1, CA2). No other shape changes.
- **2026-12-19, the side lane's M34 (0.4.2):** the server says `watching {channel}` once a socket's watch is in place, and the page reads its messages again then, an open thread's too, so one sent between the page's read and the watch is no longer missed till the next read. A read on its way when it comes, or when the socket first joins the hub, is let finish and asked again, as TanStack folds a read asked meanwhile into it (the same for the direct messages). `community.channel.manage`'s words on Roles name the pins it lets one make (the owner's pick, 2026-12-19). A new frame a client ignores; nothing else in the API's shape changed.
