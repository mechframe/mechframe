---
feature: Community's direct messages, `community` 0.2.0 (decision 0085; step 4, the second of two)
status: approved
approved: 2026-12-02, with community's channels: its §8, 1, 10, 11 and 12; §2's detail was written after, from them
plan: `dev plans/2026-12-02-side-lane-m20-community-contract.md` §4
pr: #233 (community 0.2.0)
---

# Contract: community, direct messages

Built on community 0.1.0 (`dev plans/contracts/community.md`): its words, holds, edits, deletes, notices, socket and presence. Only what differs is here.

## 1. Goal

A signed-in member with a verified address opens a private conversation with another member from their name (on a message, the member list or the mention picker), and the two write to each other, see new messages and typing live, and see who's online. The inbox marks a conversation with something new. Anyone can block someone, which stops DMs both ways. Staff never browse DMs: a reported DM puts that one message in front of them.

## 2. Interfaces

**The switch:** the setting `direct_messages: bool = true`, AdminChannels' "Direct messages: Members can message each other". Off, every DM route answers `community.dms_off` 404 and the inbox leaves the page; conversations are kept.

**Routes,** under `/api/community`:

| Route | Access | What |
|---|---|---|
| `GET /dms?cursor=` | `current_user` | `Inbox {items: [ConversationCard], next_cursor}`, newest first, 30 a page |
| `GET /dms/unread` | `current_user` | `{unread: bool}`: whether any conversation has something new, for the Community page's Messages button |
| `POST /dms` | `moderation.can_post`, a verified address | `{to: account id}` → `ConversationCard`: the one conversation between the two, made the first time |
| `GET /dms/{id}/messages?before=` | a participant | `Messages`, as a channel's, read again in full on a reconnect |
| `POST /dms/{id}/messages` | a participant, `moderation.can_post`, verified, `COMMUNITY_RATE_LIMIT` (the channels' budget) | `NewDm {body, reply_to?}` → 201 `MessageView` |
| `PATCH`, `DELETE /dms/{id}/messages/{mid}` | the author | As a channel message's: edit within 15 minutes, delete any time |
| `POST /dms/{id}/read` | a participant | 204: read up to now |
| `GET /blocks`; `PUT`, `DELETE /blocks/{account id}` | `current_user` | `[Person {id, name}]`; 204 |

- `ConversationCard {id, with: {id, name, badge, online} | null, last: {at, excerpt, mine} | null, unread: bool}`. `with` is null once the other account is gone: the conversation reads "A former member" and takes no more messages.
- **Who may message whom** (§8, 11): any active account but oneself, unless either has blocked the other. A block also hides the conversation's composer for both, with "You can't message this member." either way, so neither learns who blocked.
- **The words, holds and edits** are the channels': plain text to 2,000 characters, the kernel's filters, a new member's link and repeats held for a moderator, its author alone seeing it until a dismissal. No mentions, threads or reactions.
- **The refusals:** `community.dms_off` 404; `community.not_found` 404 (no such account or conversation, or not a participant); `community.dm_blocked` 403; and the channels' `community.email_unverified`, `community.too_late`, `community.not_yours`, the kernel's 401, 403 `kernel.timed_out` and 429.
- **Reports:** `{type: "community.dm", id}` through the kernel's route. The kind's `describe` gives that message alone as the excerpt, so a report shows staff nothing else; actions `hide` and `delete`.
- **Notices:** `community.dm`, in the site by default (email by the person's own choice in their notification settings), for a conversation's first unread message only: none again until they've read it.
- **Live,** on the channels' socket: a signed-in socket gets its account's DM events without a `watch`: `dm.new {conversation, message}`, `dm.changed`, `dm.gone`, `dm.read {conversation}`; `{"typing": "dm", "conversation": id}` sends `typing` to the other participant, and is dropped with no answer while either has blocked the other, so typing never tells of a block. A held DM goes to its author's sockets alone; an edit that holds one sends the other participant `dm.gone`, and a dismissal `dm.new`. The `NOTIFY` names ids only, and each process sends to the participants' sockets it holds.
- **The web:** member pages `/community/messages` (the inbox) and `/community/messages/:id`, drawn to VM Website's boards (§8, 10); "Message" on a member's name; Block and Unblock in a conversation's menu, and the list on the inbox.
- **Export and erase:** a person's own DMs, never the other's words; erase deletes them, and a conversation goes once neither side has a message left. Deleting an account leaves the other's side as above.

## 3. Data

`community_0002_direct_messages.py`, on the branch `community`, after `community_0001`.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `community_conversation` | `id` | `UUID` | no | PK |
| | `a_id`, `b_id` | `UUID` | yes | → `auth_user` `ON DELETE SET NULL`; CHECK `a_id < b_id`; UNIQUE `(a_id, b_id)`; index `b_id` |
| | `a_read_at`, `b_read_at` | `timestamptz` | yes | |
| | `last_at`, `created_at` | `timestamptz` | no | `now()`; index `last_at` |
| `community_dm` | `id` | `UUID` | no | PK |
| | `conversation_id` | `UUID` | no | → `community_conversation` `ON DELETE CASCADE`; index `(conversation_id, created_at, id)` |
| | `author_id` | `UUID` | yes | → `auth_user` `ON DELETE SET NULL`; index `(author_id, created_at)` |
| | `body` | `Text` | no | CHECK `length(body) <= 2000` |
| | `reply_to_id` | `UUID` | yes | → `community_dm` `ON DELETE SET NULL` |
| | `status`, `reason` | `String(8)`, `String(16)` | no, yes | `shown`; CHECK in `shown`, `held`, `hidden` |
| | `created_at`, `edited_at` | `timestamptz` | no, yes | `now()` |
| `community_block` | `blocker_id`, `blocked_id` | `UUID` | no | PK both; → `auth_user` `ON DELETE CASCADE`; CHECK they differ; index `blocked_id` |
| | `created_at` | `timestamptz` | no | `now()` |

## 4. Files

- **New:** in `modules/community/`: `backend/community/dms.py` (service and routes), `migrations/` (`community_0002`), `tests/backend/test_dms.py` and the contract and web tests, `web/Inbox.tsx`, `web/Conversation.tsx`, the email `community.dm`.
- **Changed:** `module.json` 0.2.0 (notification `community.dm`, reportable `community.dm`), `live.py`, `privacy.py`, `moderation.py`, `AdminChannels.tsx` (its DM switch), `MODULE.md`, `CHANGELOG.md`; the generated files.

## 5. Conventions this follows

`dev plans/contracts/community.md`, and its §5.

## 6. Non-goals

- End-to-end encryption, and its AdminChannels switch.
- Group conversations; attachments; reactions, mentions and threads in DMs.
- Staff reading DMs other than a reported one; message requests to accept first.

## 7. Acceptance

- `tests/backend/test_dms.py`: one conversation per pair, whichever opens it; each route's access (a stranger to the conversation gets 404); blocking each way, both answered the same; the switch off; holds, edits and deletes as a channel's; the first-unread notice only; read marks; a report's case holds that message alone; the departed side; the socket sends a DM to its participants only, a held one to its author alone, and an edit held as `dm.gone` to the other; typing dropped under a block either way; export and erase; the migration's round trip.
- `tests/contract/`: the routes over HTTP alone. Web: the inbox (unread, empty, off), a conversation (live, typing, online, blocked, held), both themes, axe clean.
- E2e: two browsers, one member messages the other, who sees it arrive and the inbox mark it.

## 8. The owner's answers (2026-12-02)

1. **Direct messages** in the first release, plain, one to one; E2E out (community.md §8, 1).
2. **Who may DM whom** (§8, 11): any verified member may message any member; anyone can block someone, which stops DMs both ways; the filters and holds apply; staff see a DM only when it's reported, that message alone. *As recommended.*
3. **Screens:** VM Website draws the inbox and the conversation first (community.md §8, 10).
4. **Built second,** as community 0.2.0, after the channels (community.md §8, 12).

## Changes after approval

- **2026-12-08, community 0.2.1: no one is online across a block** (VM Website's measure of 0.2.0, CM28, its owner's answer "Hide, as the board"): a block either way shows both sides the same, so `Other.online` is false across one, and the page lights neither "Online now" nor a mark's dot for a blocked other, whatever the socket's list of who's online says.
- **2026-12-08, community 0.2.1: DM2** (the owner's answer of 2026-12-05: an @mention in a channel message opens the member's card; the picker stays as it is):
  - **Each mention's account in the message's answer.** `MessageView` gains `mentions: [Author]`: each account its words mention that's still there, once, in the order first mentioned, with its badge and page as an author carries them. One that's gone is left out, and its words still read "@someone". A direct message's is always empty: it can't mention anyone.
  - **The words say whose each mention is:** `<span class="mention" data-account="<id>">@Name</span>`, the one attribute nh3 keeps beyond the channels' tags; a gone account's stays `<span class="mention">@someone</span>`.
  - **The page:** for a reader who may send a message (`canDm`, as a name's card), a mention is a button that opens the member's card under the message's words (canvas 153's "Person card", the @mention's: under the words, `min(300px, the column)` wide); for anyone else, and the reader's own, it's drawn as before. The words are drawn from that HTML as the page's own elements, not set as HTML, so nothing outside the allowlist's tags can show.
- **2026-12-07, as built** (community 0.2.0, #233; each a detail the contract left open, none a change of what it promised):
  - **A conversation's card:** `GET /dms/{id}` answers the `ConversationCard` the conversation's page draws its head from.
  - **`ConversationCard.blocked`** means no one may write there: a block either way, or the other gone or suspended (`with` is null once they've gone). `Other` carries `page` and `online` (seen within 75 seconds). The blocks' list answers `BlockedPeople {items: [Blocked {id, name}]}`: every route answers a typed model (`tests/test_openapi.py`), and a schema named `Person` would have renamed the kernel's in the OpenAPI.
  - **Refusals:** a DM with an @mention is refused (422, "A direct message can't mention anyone."); an edit under a block, and a write to a departed or suspended member, answer `community.dm_blocked` (403, "You can't message this member."). The blocks' routes are behind the switch too.
  - **The overview** gains `direct_messages`, so the page knows the switch without a refused read.
  - **The socket:** `dm.read` goes to the reader's own sockets alone (their other tabs), not the other's; a released DM reaches its author as `dm.changed`, the other as `dm.new`. Typing in a conversation is the frame `{"typing": "dm", "conversation": id}`.
  - **Who's online** names the first 50 by name, as `names` did; the conversation's "Online now" is the card's word unless the socket's list names everyone.
  - **Read marks** (Codex on #233): what's unread, and the notice, count from when a message showed (`community_dm.shown_at`: on sending, or when a moderator lets it through), not when it was written.
  - **Not built:** DM2, an @mention in a channel message opening the member's card (VM Website's Community board, the owner's answer of 2026-12-05). It needs each mention's account in the message's answer; it's 0.2.1's.
- **2026-12-07, the owner's three calls before building** (the side lane's prompt asked them; each picked as recommended):
  - **The inbox-wide mark:** `GET /dms/unread` (§2's table). The Community page reads it once; a `dm.new` from the other participant lights the button's dot, and a `dm.read` reads it again.
  - **DM1's page link:** through the kernel's account pages, hook 11's `PAGES` (`dev plans/contracts/account-pages.md`, decision 0090), which roster fills. Community's `Author` gains `page: str | null`, so the Artists, a message's author, `ConversationCard.with` and who's online carry it. Community still requires no module.
  - **Who's online carries accounts:** `Online.people: [Author]` in place of `names`, for a signed-in reader alone as before, and the socket's `online` the same, so a name there opens the member's card. VM Website takes it with 0.2.0.
- **2026-12-02, CodeRabbit on #199:** typing is dropped silently under a block; a held DM, and an edit that holds one, reach its author alone, the other participant getting `dm.gone`; a reconnect reads the conversation again in full, as a channel's.
