# community

Live channels where members talk: anyone reads the channels open to them, a signed-in member with a verified address writes, replies, starts a thread, @mentions someone and edits their own message for 15 minutes, and new messages, edits and who's typing arrive while the page is open. A channel announces releases and posts by itself as they go live, and one can be for a role or a paid plan's members. Reports and held messages go to the kernel's Moderation queue. Members message each other one to one too, with a block either way. The contracts are `dev plans/contracts/community.md`, for direct messages (0.2.0) `dev plans/contracts/community-dms.md`, for the unread counts (0.3.0) `dev plans/contracts/community-unread.md`, and for pinned messages (0.4.0) `dev plans/contracts/community-pins.md`; the decisions are 0085, 0106 and 0108.

## What it does

- **Channels**, in the order staff give them. Who reads: `everyone`, `members`, a role's holders (`roles`) or a plan's members (`entitled`, hook 9's kind `community.channel`). Who posts: `members`, a role's holders, or `nobody` (only what posts by itself). A channel the reader may not open shows locked, with a paid one's offers; a roles-only one is left out. An owner reads and posts everywhere.
- **Messages:** 1 to 2,000 characters of plain words, links made links (`rel="ugc nofollow noopener"`), drawn per read and cleaned by nh3; 50 a page, oldest first. A reply names a message in the same channel ("Replying to"); a thread hangs on a channel message. Up to 10 @mentions, each of someone who may read the channel, stored by account and drawn with the name they have now; a message's answer names each mentioned account that's still there (`mentions`, with its badge and page), and its words mark whose each mention is (0.2.1).
- **Edits and deletes:** an author edits within 15 minutes (marked edited, screened again) and deletes any time; a deleted message a thread hangs on reads "This message was deleted.".
- **Held, never dropped:** the kernel's word and link filters, a link from an account younger than `new_member_days`, and the same words as one of the author's last 3 there within 10 minutes. Its author sees it marked; staff see it in the queue, and a dismissal shows it to everyone.
- **Slow mode:** up to 6 hours between one person's messages in a channel (`community.slow` 429 with the wait); staff aren't slowed.
- **Announcements:** when a release, a blog post or any type a channel lists goes live (`kernel.content.published`), one card in each open channel that announces it, drawn through `kernel.refs` and left out while the thing isn't live; its author is the site, badge "Automatic". A blog post is announced only when its writer chose "Post to community" (blog's `blog.post.published`).
- **Live:** a socket watches one channel and hears new messages, edits, deletes, threads, typing and who's online; the writes go over HTTP. The server says `watching` once a watch is in place, and the page reads again then, so nothing sent between its read and the watch is missed. Each web process holds one Postgres `LISTEN` connection while it has sockets, so a change reaches every process after it commits. A suspension, a change of roles or a deleted account closes that person's sockets at once; a signed-in socket's session is asked at each 30-second ping through `kernel.session_live` (decision 0101), so one idle past its limit, past staff limits or ended closes then.
- **Unread counts** (0.3.0): beside each channel a signed-in member has opened, how many messages are new to them, up to 99+, live; and a "New" line over the first of them when they open it, until they leave. New is everyone else's messages first shown in the feed since the member's mark, announcements while their thing is live among them; a thread's replies, and held, hidden and deleted messages, don't count. Reading is the newest message on the screen, in the tab in front: the page then names that message (`POST /channels/{slug}/read`, at most every 5 seconds), and the mark never goes back. The socket says `channel.count`, the count as it is now, to each member who has opened the channel and may read it as messages come, go or come back there, and to the reader's own tabs when they read further; a visitor has no counts.
- **Pinned messages** (0.4.0): whoever manages the channels pins any message of a channel's feed, announcements too, and in a channel only some roles post in, whoever may post there does as well; ten at most in a channel. Each reader of the channel, a visitor too, has a "Pinned" button with how many in its head, opening the list over the feed: the newest pin first, each message whole with who pinned it, "Show in the channel" while the feed has it loaded, and Unpin for those who may. A pin ends when its message is deleted, hidden or held; an announcement whose thing has gone isn't listed until it's back. The socket says `channel.pins`, how many now, to everyone connected who may read the channel.
- **Direct messages** (0.2.0): one conversation per pair of members, made the first time either writes (`POST /dms`). Plain words to 2,000 characters, no mentions, threads or reactions; replies within the conversation; edits for 15 minutes, deletes for both. Held as a channel message is (the filters, a new member's link, a repeat), shown to its author alone, and reported as `community.dm` to the kernel's queue. A block either way stops both writing, in the same words to both ("You can't message this member."); a departed or suspended member's conversation can't be answered. The other's messages are marked read when the conversation is open; the inbox lists the conversations newest first, each with the other's mark, name, badge, whether they're online (never across a block, 0.2.1), the last words and an unread mark. The live socket brings a member's direct messages wherever they are, and the other's typing. The switch `direct_messages` turns it all off: the routes answer `community.dms_off` (404) and the page leaves Messages and the cards out.
- **Notices:** `community.reply` to the author replied to, in place or in their thread; `community.mention` to each person mentioned, once, when the message shows; `community.dm` for the first message from someone not read yet, its words left in the site.
- **The page** (`/community`, the first channel, and `/community/:slug`, full bleed): VM Website's Community board, canvas 149. A visitor's view: the heading, the lead and Join free, the channels with their marks, the feed with its announcement cards, who posts there, the Artists and the fans' count, and Join free (or Sign in) in the composer's place. Signed in: the composer with the @mention picker and its count near 2,000, Reply, a thread in the people column's place (`?thread=`, in the messages' place under 1100px), Fire, Edit and Delete on one's own and Report on anyone else's, who's typing and who's online; in the composer's place, why the reader can't write (an unconfirmed address, a time-out with when it ends, or who posts there). With direct messages on (0.2.0, canvas 153): Messages beside the heading, its unread mark lit by the socket; and for a reader who may send a message, a member's name on a message or in the people column, or an @mention in a message's words (0.2.1), opens their card (their mark, name, badge, "Online now", Message), an Artist's name in it linking their page (hook 11's account pages, decision 0090). Where a name opens no card, an Artist's in the people column is a link to their page.
- **Messages** (`/community/messages` and `/community/messages/:id`, a member's pages, full bleed; VM Website's Messages board, canvas 150): the conversations 380px beside the one open; on a phone, the inbox alone or the conversation alone with a way back. A conversation: the other's name and "Online now", Block or Unblock in its options, the messages with Reply and Report on theirs and Reply, Edit and Delete on one's own, the other's typing, and the composer, or why not in its place (a block, a departed member, an unconfirmed address, a time-out). Blocked people opens from the inbox's foot.
- **Admin › Community › Channels** (`/admin/community`), as the AdminChannels board draws it: two columns, the channels at left dragged (or moved with the arrow keys on a row's grip) into order, each one's kind and who posts, and at right Edit channel, a card always shown for the row chosen, or a new one; Archive and Restore; and, for those who may save settings, community's settings with a line naming the kernel's sign-up mode, Direct messages' switch and the Badges as chips.
- **Search engines** read `/community` and each channel everyone reads: its name, topic and the newest announcement cards, with JSON-LD (a `CollectionPage`, its open channels as its parts). Members' messages and direct messages are left out.

## Use when / avoid when

- Use when members and fans should talk to each other live, new releases and posts should announce themselves, or a channel should be for a role or a plan's members.
- Avoid when people discuss one post or work under it (use comments), or only staff talk to visitors (use contact).

## What it adds

- **Routes**, under `/api/community`:
  - `GET /` (public): the channels as the reader sees them, the artists (with their page), the fans' count, who's online (each one's account, to a signed-in reader), the sign-up mode, the page's line, Messages' and the one under a channel only some roles post in (the site's words or community's), when the reader's time-out ends while one runs, and whether direct messages are on.
  - `GET /channels/{slug}/messages?before=` and `GET /messages/{id}/thread` (as the channel): a page, a thread. The reader's own message carries its stored words (`source`) to edit from, and each channel card says who posts there (`post`). Signed in, a channel card has its `unread` count (null where nothing is counted), and the newest page where the new messages start (`new_from`).
  - `GET /channels/{slug}/pins` (as the channel): its pinned messages. `PUT` and `DELETE /messages/{id}/pin` (a member who may post, verified; whoever may pin there): pin, unpin. Each channel card says how many are pinned (`pins`) and whether the reader may pin (`can_pin`); each message whether it's `pinned`.
  - `POST /channels/{slug}/read` (signed in): read up to `{message}`, or opened with nothing in it (null).
  - `POST /channels/{slug}/messages`, `PATCH` and `DELETE /messages/{id}` (a member who may post, verified; `COMMUNITY_RATE_LIMIT`): post, edit, delete.
  - `GET /channels/{slug}/people?q=` (signed in, verified; 30 a minute): the mention picker, up to 8.
  - `POST /live/ticket` (signed in): a 60-second ticket; `WEBSOCKET /live?ticket=` (public): the socket.
  - Direct messages (signed in; a stranger to a conversation gets `community.not_found`; the writes need a verified address and `COMMUNITY_RATE_LIMIT`): `GET /dms?cursor=` (the inbox, 30 a page), `GET /dms/unread`, `POST /dms` (open or make one, `{to}`), `GET /dms/{id}` (its card), `GET` and `POST /dms/{id}/messages`, `PATCH` and `DELETE /dms/{id}/messages/{message}`, `POST /dms/{id}/read`, and `GET /blocks`, `PUT` and `DELETE /blocks/{account}`.
  - `GET`, `POST /admin/channels`, `PUT /admin/channels/order` and `/{id}`, `POST /admin/channels/{id}/archive` and `/restore` (`community.channel.manage`).
- **Pages:** `/community` and `/community/:slug`, a member's `/community/messages` and `/community/messages/:id`, and `/admin/community` (Channels, under Community in the sidebar).
- **Permission:** `community.channel.manage` (admins and editors): the channels, and pins in any of them. Saving community's settings, on the Channels screen or Settings › Site, needs the kernel's `kernel.settings.manage`.
- **Tables:** `community_channel`, `community_message`, `community_last_post` (when each person last posted in each channel, which slow mode counts from) and `community_presence`, migration `community_0001`; `community_conversation`, `community_dm` and `community_block`, `community_0002`; `community_channel_read` (how far each member has read each channel), `community_0003`; the messages' `pinned_at` and `pinned_by`, `community_0004`; on the branch `community`.
- **Hooks:** `community.message` through item references and moderation (hide and delete), and `community.dm` through moderation (hide and delete); account pages through `kernel.refs.pages` (hook 11); the listeners to `kernel.content.published`, `kernel.content.unpublished`, `blog.post.published`, `auth.user.suspended`, `auth.user.role_changed` and `auth.user.deleted`; the notifications `community.reply`, `community.mention` and `community.dm`; the server copy; export and erase; the seed's five channels (development only).

## Settings and env vars

- **The settings section `community`:** `hold_new_member_links` (true), `new_member_days` (7, 1 to 90), `hold_repeats` (true), `direct_messages` (true), `badges` (`["artist"]`, the roles whose name shows beside a member's; their holders are the Artists) and `member_badge` ("Fan"). Saved through the kernel's `PUT /api/kernel/admin/settings/community` under `kernel.settings.manage`.
- **`COMMUNITY_RATE_LIMIT`** (optional): how many messages an account may post, as count/period; `20/1m` by default (`docs/HOST-VARIABLES.md`).

The site's option:

- `Options(lead=, messages_lead=, some_post=, artists_only=)` in the site's `app/site/options.py` (hook 12): its own words for who talks there, each one line of up to 200 characters, and each optional.
  - `lead`: the line under the Community page's heading, and the page's description: "Talk with other members, live." by default.
  - `messages_lead`: the line under the Messages page's heading: "Talk one to one with other members." by default.
  - `some_post`: under a channel only some roles post in, for a reader who can't: "Only some members can post here." by default.
  - `artists_only`: in Channels on the admin, who posts in a channel only the `artist` role does: the role's name, "Artist only", by default.

```python
from community.public import Options

OPTIONS: dict[str, object] = {
    "community": Options(
        lead="Talk music with the band and other fans. Free to join.",
        messages_lead="Talk one to one with the band and other fans.",
        some_post="Only the band posts here.",
        artists_only="The band only",
    )
}
```

The theme's option:

- `ext.community-title.fit` (optional, `themes/README.md`): how many of its own sizes the Community and Messages headings' word takes in the theme's display face. Below about 520px the heading is the board's 64px unless the hero's room is less, then `(100vw - 40px) / fit`. Without it, 7.5, "COMMUNITY" in the fallback fonts. A theme whose display face it loads is narrower names its own (Vibrant Mindz's Big Shoulders, 5.05), so the heading keeps 64px wherever that fits; the site loads that face, or below about 520px the fallback fonts run past the hero's edge. Keep the fit at 9.5 or less, which holds from a 280px window up. On a phone the heading's `9vw` beats the hero's room from a fit of about 9.7 at 320px and about 10 at 390px, `(width - 40px) / 9vw` (for a fit of 12 at 390px, 35.1px against 350 / 12 = 29.2px), and the word runs past the edge.

## Install notes

`mechframe add community`. It requires no module; a channel announces another module's type once that module gives it through `refs.py` and `kernel.lifecycle`. The socket needs nothing new on the host: each web process opens one more Postgres connection while it has sockets. In development the site's Vite proxy carries the socket (`ws: true`, in the template since 0.1.0); a site made before then adds it.

## Extension points

- A module's type is announceable once it gives it through `refs.py` and publishes it through `kernel.lifecycle`.
- A plan's members open an `entitled` channel once a module grants the kind `community.channel` (hook 9).
- `public.py`: `Options`, for the site's code (above).

## Known limits

- The socket's limits (5 an account, 20 an address) are per process.
- No pins in a thread or a direct message, uploads, pictures, polls, search, push or mail per message, group conversations or end-to-end encryption, or a retention job (the contracts' §6).
- A pinned message further back than the feed has loaded is read in the list, with no "Show in the channel".
- Who's online names the first 50 by name; a member's card says "Online now" only for those.

## Its tests

`tests/backend` holds the rules on the database: each scope and refusal, holds and dismissals, slow mode with two posts at once, replies, threads and mentions, edits and deletes, announcements, the moderation kind, refs, the server copy, export and erase, and the live hub on the real Postgres (a change after commit, per-reader views, tickets, origins, suspensions, typing, presence, limits). `tests/backend/test_reads.py` the unread counts: what counts and what doesn't, the mark with several tabs at once, and who the socket tells. `tests/backend/test_pins.py` pinned messages: what can be pinned and who may, ten at most with two people at once, what ends a pin, who the socket tells, export and erase. `tests/backend/test_options.py` the site's own words, and the ones said without them. `tests/backend/test_dms.py` direct messages on the database: one conversation per pair (two at once), who may read and write, blocks both ways, the switch, holds and dismissals, edits and deletes, the first-unread notice, reads, reports, a departed member, export and erase, and the socket's frames, typing and presence. `tests/contract` every route over HTTP with blog's posts as the things, a member refused every admin write, the direct messages' routes, and the socket through a real server. `tests/web` the page and the Channels screen with a fake socket: a visitor's view, a locked channel, posting, the picker, slow mode, a time-out, what the socket hears, held, edit, delete, Report, a thread, the order, new, edit, archive, restore, the settings and the Badges; `tests/web/dms.test.tsx` the inbox, a conversation, blocks and Community's ways in, an @mention's card among them. `tests/e2e/boards.spec.ts` measures the page and Channels against VM Website's boards in both themes at 1440 and 390, with an @mention's card and the Artists' links (canvas 153), the unread counts (canvas 174) and the pinned messages (canvas 176); `tests/e2e/dms.spec.ts` a direct message reaching the other's inbox live in two browsers, and axe on `/community`'s first view, in both themes.

## Source and license

The behaviour of VybeMindz's channels, messages and socket (read only), with its gaps fixed (fan-out across processes, the ticket instead of a token in the address, slow mode enforced, length and rate caps, sockets closed on a ban, mentions on the server, typing that expires); VM Website's Community, Messages, AdminChannels and AdminModeration boards. The owner's code, proprietary.
