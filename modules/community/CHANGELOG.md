# Changelog

## 0.4.12

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): what people wrote, in a channel or a direct message, is made up. Channels and every conversation stay where they were.
- Fixed: `module.json` names all eight of the module's tables. `community_channel_read` and `community_last_post` were missing from it.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.4.11

- Fixed: on a phone, the dots a channel is dragged by, on Admin › Community, are 44px wide to a finger, as 0.4.9 said they were. They were 30px. Nothing looks different: the room is the gap beside them and the first 4px of the name.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: in a browser at 390px, in both themes, with Move up and Move down shown and not, seen failing first.

## 0.4.10

- Fixed: on a phone, the dots a channel is dragged by, on Admin › Community, stand 14px in from the edge of the list, as they do on a computer. The kit draws a phone's dots 4px over the gap on each side, so they stood 10px in and the names 32px, where they're 40px on a computer.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: in a browser at 1440 and 390px, in both themes, seen failing first.

## 0.4.9

- Fixed: on a phone, Admin › Community's channels can be put in order. They were dragged with a mouse or moved with the arrow keys, and a finger could do neither. Pressing a channel's dots now shows Move up and Move down beside them, and a finger can drag by the dots.
- Changed: the list is the kit's `SortList` (decision 0156). A channel looks lifted while it's held, and its dots are 44px on a phone.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.29` or later, so upgrade the kernel first.

## 0.4.8

- Changed: the heading of an announcement, "New" over the unread messages, and the words under the pointer in Pinned and Close take the theme's `ext.accent-text` where it names one, else the accent as before. Machined Dark, new with the kernel's `0.1.0-dev.18`, names it: its accent is a button's fill, 3.8:1 as small words on its page. In every other theme nothing changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.

## 0.4.7

- Fixed: **Earlier messages** in a conversation says when they can't be read, with Try again. It said nothing: the button came back as it was.
- Fixed: when **More conversations** fails, the note under the list says so and tries that page again. It said "Your conversations couldn't be loaded." over the ones that were there.
- Fixed: the light themes, which name no `color.wash` and no `shadow.lifted`, have something behind a hovered action (`color.neutral-tint`), and Machined Light a shadow under the cards and pickers drawn over the page. In Vibrant Mindz nothing changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.4.6

- Added: its three notices carry names for staff, shown by a site's Email log: Reply in a channel, Mention in a channel, and New direct message (decision 0128). No email's own words change. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.4.5

- **Stable** (decision 0091): it passes every row of SPEC 16's quality gate in CI, and SPEC is v1.0. Only its status and version change: no code, no answer and no migration.

## 0.4.4

- Fixed: **a failure the site put no words to still says what didn't happen**: "Your message didn't send. Try again in a moment." in a channel and a conversation, and the same for an edit, opening a conversation, and a pin or an unpin. The kernel's client words those failures itself now (the connection dropped, or a host's page came back instead of the site's answer), and its words, "Check your connection, then try again.", don't say that what's in the box wasn't sent (VM Website's KS17, the owner's pick, 2026-12-25). A refusal the site words itself shows as it did.
- **To upgrade:** copy the module's files again, with the kernel's. On an older kernel nothing changes. There's no migration, and no answer changes.
- Tests: each of the five, failing three ways (a dropped connection, a host's 502, a proxy's 413), seen failing first but for a pin on a 502, which kept its line already.

## 0.4.3

- Fixed: **a Fire count of 10 to 99 no longer moves a message's actions and the messages under it** as it comes. The place held while the counts are on their way is two figures wide, and a count, once come, holds two figures' room (tabular figures), so one figure or two sit in the same place (the owner's pick, 2026-12-19). A count of 100 or more is still a figure wider when it comes.
- Changed: **the Community and Messages headings fit their room on a phone.** At the board's 64px, "COMMUNITY" needs 420 to 451px in the fallback fonts and a 390px window gives the hero 350, so it ran past the page's edge. Its size is now the board's 64px at the least, except where the hero's room is less: then it's as large as one line takes, `(100vw - 40px) / 7.5` (the owner's pick, 2026-12-19). From about 520px up nothing changes.
- Added: **the theme's own fit for those headings**, the optional token `ext.community-title.fit` (`themes/README.md`): how many of its own sizes "COMMUNITY" takes in the theme's display face, 7.5 without it and 9.5 at most. A theme whose display face is narrower names its own (Big Shoulders about 5.05), and the heading keeps the board's 64px wherever that fits (VM Website's CM41, the owner's pick, 2026-12-21). Vibrant Mindz names 5.05, Big Shoulders', VM Website's measure (the owner, 2026-12-21): a site on that theme loads its display face, and where the face doesn't come the fallback fonts run past the hero's edge below about 520px. Machined Light names none.
- **To upgrade:** copy the module's files again over the site's. A site on Vibrant Mindz takes the theme's new token too: `ext.community-title.fit`, from `themes/vibrant-mindz/tokens.json` into its own copy, and its `tokens.css` made again from it. Without it the headings take the fallback's 7.5, 46.7px at 390px, not the board's 64. There's no migration, and no answer changes.
- Each change's check, in `tests/e2e/boards.spec.ts`, was seen failing first: a count of 12 beside one of 3, at 360 to 1440px; the heading against the hero's room at 320 to 600px, both themes; and the heading at the theme's own fit, with none and with 5, at 320, 390 and 520px, both themes. `tests/test_themes.py` holds Vibrant Mindz's 5.05 and every theme's fit to a number of 9.5 or less.

## 0.4.2

- Fixed: **a message sent between a channel's first read and the socket's watch is no longer missed** till the next read. The server says `watching` once the watch is in place, and the page reads its messages again then, an open thread's too. A read still on its way is let finish and then asked again: TanStack folds a read asked meanwhile into the one on its way, whose answer may be from before.
- Fixed: the same for a conversation in Messages. Its first read, still on its way as the socket joins, is let finish and read again; it used to stand for the read the join asks for.
- Fixed: a channel's or a conversation's message read, a reconnect's included, that's cancelled for a newer one reads no more pages and writes nothing when its answer comes late. TanStack lets it run on, and it used to write its older pages over the newer read's (CodeRabbit and cubic on #281). A read the reader leaves before it's answered still lands, for coming back to.
- Changed: `community.channel.manage` on Roles reads "Make, change, order and archive the channels, and pin messages in any of them". It didn't name the pins (the owner's pick, 2026-12-19), and it named community's settings, which are saved with the kernel's `kernel.settings.manage` (cubic on #281).
- **To upgrade:** copy the module's files again over the site's. There's no migration. The socket's new frame, `watching {channel}`, is one an older page ignores.
- Each fix's test was seen failing first: in `tests/web` (the channel, its thread, a conversation) and `tests/backend/test_live.py`.

## 0.4.1

- Fixed: **a conversation in Messages stays at its newest message** as its message box grows, as a message grows after it arrives, and as more come, as a channel has since 0.4.0 (one hook now, `web/stick.ts`). It followed a new message only. A reader who has gone back up it stays where they are.
- Fixed: **a reply heard while its thread is being read stays**, and so do an edit and a delete. The answer on its way, read before them, used to win until the thread was read again. The same in a conversation: what's heard as its messages are read has them read once more.
- Fixed: an open thread's "1 reply" line counts the replies that come while it's open.
- Fixed: **nothing moves as a message's reactions come** (VM Website's CM38). Where a module on the site draws reactions, the Fire pill's place is held from the start, as wide as a pill with one figure. A count of ten or more is still a figure wider when it comes.
- Fixed: the initials in an accent's circle (the Artists, the site's own messages, an Artist's in Messages) are the theme's colour for words on that accent, `on-accent` and `on-accent-2`, not its canvas. In Machined Light they were 4.3 to 1 on the accent, and are 5.1 to 1. In Vibrant Mindz they go from one near-black to another, 7.6 to 1 and then 7.4.
- **To upgrade:** copy the module's files again over the site's (`mechframe upgrade` takes only the kernel yet). There's no migration, and no answer changes.
- Each one's test was seen failing first: in `tests/web`, and in `tests/e2e/boards.spec.ts`, both themes, for what only a browser can measure.

## 0.4.0

- **Pinned messages** (decision 0108, `dev plans/contracts/community-pins.md`): whoever manages the channels pins a message in any of them, and in a channel only some roles post in, whoever may post there does too. A "Pinned" button with how many comes in the channel's head, for visitors too, and opens the list: each message whole, who pinned it, "Show in the channel" while the feed has it loaded, and Unpin for those who may. The message itself says "Pinned" beside its time. Ten at most in a channel.
- **What can be pinned:** a message in the channel's own feed, anyone's, announcements too; not a thread's reply. Editing it keeps the pin. Deleting, hiding or holding it ends the pin, and letting it through again doesn't bring it back. An announcement whose thing has gone isn't listed until it's back.
- **New:** `GET /api/community/channels/{slug}/pins`, `PUT` and `DELETE /api/community/messages/{id}/pin`; `pins` and `can_pin` on each channel of the overview; `pinned` on a message; the socket's `channel.pins`, to everyone connected who may read the channel; `community_0004` (`pinned_at` and `pinned_by` on the messages). Export lists what a person pinned, and erase takes their name off it.
- Changed: a channel's title and topic wrap beside the button, not under it. A head with nothing pinned is as it was.
- Fixed: a channel stays at its newest message as the bar under it comes or grows, though a scroll of the page's own is told only then. It could stop short of the newest (#261).
- Fixed: three lines had a curly apostrophe where every other has a straight one: "This thread isn't here any more.", "This conversation isn't here." and, in Channels, "these changes can't be saved to it".
- **To upgrade:** copy the module's files again over the site's (`mechframe upgrade` takes only the kernel yet), then run the migrations. Nothing is rewritten.
- Drawn to VM Website's canvas 176 and measured in `tests/e2e/boards.spec.ts`, both themes at 1440 and 390; `tests/e2e/community.spec.ts` has an artist who pins and a visitor who sees it with no reload.

## 0.3.1

- **Words that fit any site** (decision 0107). Community spoke for the first site built with it: "Talk music, art and battles with the collective and other fans. Free to join.", "Only the collective posts here.", on Messages "Talk one to one with the artists and other fans." and, in Channels, "The collective only". It now says "Talk with other members, live.", "Only some members can post here.", "Talk one to one with other members." and the role's name, "Artist only".
- **New: a site gives its own words** in its `app/site/options.py` (hook 12): `Options(lead=, messages_lead=, some_post=, artists_only=)` from `community.public`, each optional. The page, its description, the server copy and the sitemap all say the same line.
- Changed: the Community page and Messages draw their heading alone, with "Loading…", until their first answer, then the rest at once. The line comes with that answer, and how wide it is says whether the buttons fit beside it, so nothing moves as either page loads.
- Fixed: a channel read to its newest message stays there when what's under it comes or grows (the composer, Join free), where it could be left up to its height above.
- The overview answers `lead`, `messages_lead` and `some_post`, and the admin's channels `artists_only`.
- Changed: the line a timed-out member reads gives the day in US order, "Dec 4, 2026, 3:15 PM", whatever order their browser writes dates in.
- The development seed's `#announcements` topic is "New releases and posts."
- **To upgrade:** copy the module's files again over the site's (`mechframe upgrade` takes only the kernel yet). A site that wants the words it had gives them as options; MODULE.md's Settings has the example.

## 0.3.0

- **Unread counts in the channels** (decision 0106, `dev plans/contracts/community-unread.md`): beside each channel a signed-in member has opened, how many messages are new to them since they last read it, up to 99+; its name reads "general, 3 unread". It grows while the page is open and goes in every tab once they read the channel: its newest message on the screen, in the tab in front. It shrinks when a message they hadn't read is deleted or hidden. Scrolled up, or in another tab, the channel they have open counts too. A channel never opened counts nothing.
- **What counts:** everyone else's messages in the feed, from when they first showed, so one a moderator lets through later counts; announcements while their thing is live. A thread's replies don't (`community.reply` tells their people), nor held, hidden or deleted messages.
- **A "New" line** in the feed over the first message they hadn't read when they opened the channel. It stays till they leave.
- **New:** `POST /api/community/channels/{slug}/read`; `unread` on each channel of the overview; `new_from` on a channel's newest page; the socket's `channel.count`; `community_0003` (`community_channel_read`, and an index on the messages). Export lists how far a person has read each channel, and erase takes it.
- **To upgrade:** copy the module's files again over the site's (`mechframe upgrade` takes only the kernel yet), then run the migrations. Nothing is rewritten, and every channel starts with no count until it's next opened.
- Drawn to VM Website's canvas 174 and measured in `tests/e2e/boards.spec.ts`, both themes at 1440 and 390; `tests/e2e/community.spec.ts` has a member in two tabs and another who writes.

## 0.2.4

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): names, roles, badges, the mention picker and who manages channels are read through the kernel's public `kernel.people`. Until now community named the kernel's account and role tables itself, so a change to them would have broken it without a word. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.2.3

- Changed (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): requires the kernel `^0.1.0-dev.1`, the first build with `kernel.session_live` (decision 0101), which it calls. `mechframe add` and `mechframe check` now refuse it on an older kernel, which it would have failed on without a word; run `mechframe upgrade kernel` first. Nothing else changes.

## 0.2.2

- Fixed (decision 0101, `dev plans/contracts/session-live.md`): a signed-in socket's session is checked by the kernel's own rule, `kernel.session_live`, when the socket opens and at each 30-second ping. Until now community read the kernel's `auth_session` itself and checked only the session's end, its epoch and the account's status. So a session idle past its limit, or a member made staff past the staff limits, kept its socket open until the 10-minute ticket was renewed over HTTP. community no longer reads `auth_session`. It needs a kernel with `session_live`.
- Tests: a socket whose session has been idle 15 days closes 4401 at the next tick, seen failing first (it stayed open, then closed 4408 for a missed pong).

## 0.2.1

- **DM2, the owner's answer of 2026-12-05:** an @mention in a channel message opens the mentioned member's card (canvas 153's "Person card", the @mention's) for a reader who may send a message, under the message's words, one card at a time as a name's; for anyone else, and the reader's own, it reads as before. A message's answer gains `mentions`: each account its words mention that's still there, once, in the order first mentioned, with its badge and page; its words mark whose each mention is (`<span class="mention" data-account="…">`), a gone account's still "@someone" (`dev plans/contracts/community-dms.md`, Changes after approval). The words are drawn from the server's HTML as the page's own elements, not set as HTML, so only its tags show, and the same words keep the same nodes.
- **VM Website's measure of 0.2.0** (its record, VM Website's `dev plans/2026-12-08-measure-community-020.md`), at 1440 and 390, against canvas 159's Messages and Community boards, each fix measured in `tests/e2e/boards.spec.ts` (a new Messages board check, with the direct messages' routes stood in) and seen failing first:
  - **Messages:** an Artist's messages in a conversation carry their initials in the accent's circle, 40px, as the inbox row and the head do (CM23); the head's mark has no online dot, "Online now" says it (CM24); Conversation options in the actions' look, 40px square, no line, muted, its icon 20px (CM25); a phone's way back in the actions' look, 32px high, its icon 16px (CM26); the options' item on the page's 1.55 line (CM31); an empty inbox draws no list under its words (CM32); a direct message's composer foot holds the count alone, so a wrapped count takes no extra row (CM33).
  - **Blocked people** (CM29): each row the person's mark before their name; Unblock 40px high on the font's normal line; the note under the list 15px and muted on the 1.55 line.
  - **No one is online across a block** (CM28, VM Website's owner's answer): a conversation's card says `online` false across a block, either side's, and the page lights neither "Online now" nor a dot for a blocked other whatever the socket says. Its test was seen failing on the server and on the page.
  - **Community:** editing's Cancel on Save's 1.5 line, in the channels and a conversation (CM30, which corrects 0.1.3's CM11 check); a member's name that opens their card keeps its 600 (CM34: `font: inherit` reset it); the Messages button's parts 10px apart (CM35).
  - Not built here, VM Website's note rather than a row: a feed keeps its scroll when the composer grows, so the newest message can slip under it until scrolled; the board's feed keeps its newest in view. Channels and conversations alike.
- **The review on #236 (CodeRabbit):** a block or an unblock tells both sides' sockets to read the conversation's card again (`dm.card`, naming the conversation alone), so an open conversation stops showing "Online now" and the composer at once rather than at its next read; a thread's root, shown in the feed and the thread at once, opens the card of the copy clicked alone; and the inbox reads every page "More conversations" loaded again on the socket's word, each from the cursor the page before it now gives, so a block reaches a row past the first page and none is skipped when one moves up, and More conversations lets a read the socket began finish before it adds a page, rather than cancelling it. Each seen failing first (the frame's in the hub test; the page already read the card again on any DM frame). CodeRabbit's look at the merge of `main`: a block, a message or a read that came between the page's read and its socket joining the hub reached no socket, and the first open read nothing again; now each socket reads the direct messages again once, on the server's first word of who's online, which it says only once the socket is in its hub. Seen failing first.
- **CM3:** where a name opens no card (a visitor's, or with direct messages off), an Artist's in the people column is a link to their page in the name's own look, with no underline, as the board draws it. DM2's card and CM3's links are measured in `tests/e2e/boards.spec.ts`, both themes, at 1440 and 390; the card's place was seen failing with the words not holding it.

## 0.2.0

- **Direct messages** (`dev plans/contracts/community-dms.md`): one conversation per pair of members (`community_0002`: `community_conversation`, `community_dm`, `community_block`), plain words to 2,000 characters with replies, edits for 15 minutes and deletes for both; no mentions, threads or reactions. Held as channel messages are, shown to the author alone; reported as `community.dm`, that message alone in front of staff. A block either way stops both, in the same words to both; a departed or suspended member's conversation can't be answered. The inbox newest first with an unread mark, `GET /dms/unread` for Community's button, read marks, and the notice `community.dm` for the first unread message from someone. The socket brings a member's direct messages wherever they are, the other's typing and who's online. The switch `direct_messages` (on) in Community settings; off, every route answers `community.dms_off`. Export and erase include them.
- **The web** to VM Website's boards (canvas 150's Messages, canvas 153's ways in): `/community/messages` and `/community/messages/:id`, the conversations beside the one open (one or the other on a phone), Block and Unblock in a conversation's options, Blocked people from the inbox's foot; on Community, Messages beside the heading with its unread mark, and a member's card from their name on a message or in the people column (DW12), an Artist's name in it linking their page (DM1, through hook 11's account pages, decision 0090); Channels' Direct messages switch (CA5). Not built: DM2, an @mention opening the card (0.2.1).
- **Changed answers:** `Author` gains `page`; who's online is `people: [Author]` in place of `names`, for a signed-in reader as before; the overview gains `direct_messages`.
- **The v1.0 gate's three community rows** (`dev plans/2026-12-06-v1-gate-evidence.md`): `/community` and each open channel's server copy carry JSON-LD (a `CollectionPage`, its open channels its parts); the contract suite checks a member is refused all five admin writes; `/community`'s first view, a visitor's and a member's, has nothing serious for axe in both themes (`tests/e2e/dms.spec.ts`).
- **Fixed:** who's online could go out stale or flicker (the gate's flaky `test_who_is_online_goes_out_when_it_changes_and_expires`): a presence mark that committed after a newer one moved `seen_at` back, so the newer read said someone had gone; a mark now never moves it back (`GREATEST`), and one process sends one presence round at a time. Its regression test was seen failing on the old upsert.
- **The review on #233 (Codex):** a DM's read mark is held against when it showed (`shown_at`), not when it was written, so one a moderator lets through after the other read a later one is unread and told; a conversation's earlier pages take the socket's edits and deletes, the reader's own Delete, and a reconnect's read, as its newest does.
- **Fixed:** a message's words were set again each time the page drew (a new `__html` object each render), losing a reader's selection as the typing line or a read mark changed; they're set only when they change.

## 0.1.3

- VM Website's board patch of 0.1.2, measured on staging against canvas 151 at 1440 and 390, its guest view and its signed-in states. Board checks in `tests/e2e/boards.spec.ts`, both themes at both widths, each seen failing first.
- The Community page: the board's boxes are content-box (CM7), so the channels column is 279px drawn, the people 267, the thread 381, each announcement card 550, the chat 782 tall and a person's dashed mark 42 (a deleted message's ring stays the board's 40); the channels' names on the font's normal line (CM8); #announcements' cards 26px apart, a chat's messages 22 (CM9); a message's reaction chip 32px high, 4px 10px inside a 1px line, a 6px gap, 14px words at 400 on the 1.55 line and a 14px flame (CM10, in community's CSS: reactions' small pill stays the comments' 40px); "2 replies" on the font's normal line (CM11); Join free and Sign in on the page's 1.55 line (CM12); a chat's feed staying at its newest message while what's in it grows, its reactions loading after it (CM16).
- Community › Channels: the role ticks in the accent (CA9), their legend level with the labels (CA10), Badges' hint at 12px (CA11).
- The signed-in states (canvas 151's 22, measured against 0.1.2): every action (Reply, Reply in thread, Report, Edit, Delete), editing's Cancel and Send on the font's normal line (CM11); the locked channel's lock ring 66 drawn, content-box (CM7); the locked panel's buttons on the page's 1.55 line (CM12); no Edit on the reader's own message while they can't post, as no Reply (CM17); Report's note 14px 18px inside, in community's CSS (CM19); Delete's words with the straight apostrophe (CM21). CM18 and CM20 stay as built: VM Website redraws the board to them.
- The review on #224 (Codex): a thread's root offers Edit to its writer while they may post, as in the feed. It's drawn with the reader's permission, and with no Reply or Reply in thread of its own.

## 0.1.2

- VM Website's board patch (its take of 0.1.0 against canvas 149, CM1 to CM6 and CA1 to CA5, and the Community board's signed-in states, `dev plans/done/2026-12-04-side-lane-community-boards.md`). Board checks in `tests/e2e/boards.spec.ts`, both themes at 1440 and 390, each seen failing first.
- The Community page (CM1 to CM6): the board's hero, its heading, the server copy's lead (CM6, the page's description too) and Join free beside them, or Join free and Sign in where sign-up is open; the chat 780px tall in a 1360px frame, the page full bleed; the channels' marks (a megaphone for a channel that posts by itself, a # for each chat, a lock for one the reader can't open); the people column's Artists with their initials, the Fans' count and who's online; "Only the collective posts here." under a channel only its roles post in; a visitor's foot, Join free alone (Sign in where nobody may join).
- The signed-in states, moved from the kit's look to the board: the messages' marks, badges and actions (their icons only under 560px), the held line under a lock, the composer with its Send button (held with `aria-disabled` during slow mode's wait, so it keeps its focus), the picker, replying, typing in the feed's foot, editing, the delete and Report dialogs, reconnecting, and a thread in the people column's place, 380px wide, in the messages' place under 1100px. The words VM Website's owner confirmed: CW1 "[n] characters too long: a message is at most 2,000."; CW2 "Join free to reply in the thread."; CW3 "You can't post until your time-out ends: [date], [time]." in the composer's place, from the overview's new `timed_out_until`, and when a send meets a time-out that began meanwhile; CW4 "Sign in to read #[channel]." with Sign in and Join free.
- Community › Channels (CA1 to CA5): two columns, the channels and Community settings at left and Edit channel at right, a card always shown, editing the row chosen (New channel puts a blank one there, and asks before a changed draft is dropped); the board's rows, each a grip (the arrow keys move its row) and the channel's name, kind and who posts; View Community with its icon; the days field 260px and a member's badge 360px wide; Badges as chips with Add a role; the announcing switches in the board's words. Direct messages wait for 0.2.0.
- The review on #218 (Codex and CodeRabbit): Channels' card keeps to its channel and draft when the list moves under it, asks nothing for the row it shows or for a card that took a gone channel's place, and puts focus in its first field each time it opens again; Badges don't offer Member; initials take whole characters; a time-out past its end is asked about again till the server says it's over; a visitor's thread offers Sign in where nobody may join; an open thread says Reconnecting… where it takes the messages' place; on a phone the feed scrolls in a box most of the screen tall, so a channel opens at its newest; a wide action keeps its words; the rows' focus ring shows in forced colours; the board checks read US English and wait for the page's own socket. CodeRabbit's second look: a thread still loading, or whose read failed, says Reconnecting… too; a draft for a channel archived elsewhere stays in the card, which says so, until it's dropped.

## 0.1.1

- Fixed (a CI failure on #217): after a name is picked from the @mention picker, the caret goes after it as the words change, before the next key, not a frame later. A key typed before that frame had the caret moved back behind it, so "hi" could go as "ih".

## 0.1.0

- The channels (`dev plans/contracts/community.md`, decision 0085): channels read and posted by scope (everyone, members, roles, a plan's members), messages with replies, threads, @mentions, edits within 15 minutes and deletes; holds for the kernel's filters, a new member's link and repeats; slow mode; announcements on `kernel.content.published` (a blog post when its writer chose "Post to community"); reports to the kernel's queue; notices for replies and mentions; the live socket fanned out by Postgres `LISTEN`/`NOTIFY`, with typing and who's online; Admin › Community › Channels; the server copy; export, erase and the seed.
- The web: the Community page (a visitor's view to VM Website's Community board; the composer, picker, threads, typing, who's online, edit, delete and Report in the kit's look until the boards draw them) and the Channels screen to the AdminChannels board. The site template's Vite proxy carries the socket.
- The review on #214 (Codex and CodeRabbit): slow mode outlasts a deleted message (`community_last_post`), and a manager sees no wait; an erase can't take a reply being written; a socket joining as its account is suspended or its roles change still closes; presence survives a database error; comments take no message; frames and threads name their channel; the web's countdown, refusals, earlier messages, whole-name mentions and the Channels screen's drag, roles, sign-up line and dialogs.
- CodeRabbit's second look at #214: sockets follow their session (signed out closes them), frames go only to a socket still on their channel, reply notices only to those who read it, a channel `version` with a conflict to resolve, at most 200 open channels, a page cursor that outlives its message, notices for a held message edited before it showed, and the web's kept history, typed words, input methods, textbox role, shared slow-mode wait and the editor's questions.
- CodeRabbit's third look at #214: an ended session or plan closes a socket at its next ping; a channel refresh never moves a socket back; a page reads past announcements whose thing went; a roles channel's picker filters in Postgres; the page reads again back to the oldest message loaded; a thread found gone shows nothing it read before; the Channels editor stays open when the list can't be read again; a frame's channel is checked at its turn to send; deletes heard are kept by age, not count; a page read again reads down to earlier pages loaded meanwhile; an idle composer counts slow mode from when it began; a plan check that fails closes the socket to come back; a read that was on its way keeps the edits and new messages heard meanwhile; an empty page with more before it offers Earlier messages; a thread's count heard meanwhile is replayed too; a late Earlier messages answer never moves the place back; turning slow mode off ends a wait already counting.
