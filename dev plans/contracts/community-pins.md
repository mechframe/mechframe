---
feature: Pinned messages in community's channels, the `community` module 0.4.0 (decision 0108)
status: approved
approved: 2026-12-14, §8's four answers
plan: `dev plans/done/2026-12-12-side-lane-m32-owner-picks.md` §4; the owner made it a job of its own on 2026-12-13 (`community-unread.md` §8, 5)
pr: "#261"
---

# Contract: pinned messages in community's channels

## 1. Goal

Staff, and the artists in the channels only they post in, pin a message (the rules, a link, a date), and anyone who reads the channel finds it in one place at the top, however far the talk has moved on. Today a message worth keeping scrolls away.

## 2. Interfaces

**Routes,** under `/api/community`, every refusal a `community.*` problem as today:

| Route | Access | What |
|---|---|---|
| `GET /` | `public`, `optional_user` | `ChannelCard` gains `pins: int`, how many its reader would see, 0 in a channel they can't open; and `can_pin: bool` |
| `GET /channels/{slug}/pins` | as `GET …/messages` | `Pins {items: PinView[]}`, newest pin first, never paged: `PinView {message: MessageView, pinned_at, by: str \| null}`, `by` the pinner's name now, null once they've left |
| `PUT /messages/{id}/pin` | `moderation.can_post`; who may pin, below | Pins → `PinView`. Pinned already: the same answer, nothing moved. 404 `community.not_found` for a message not shown in a channel's feed (a thread's reply, held, hidden, deleted, an announcement whose thing is gone); 409 `community.pins_full` past 10; 403 `community.no_pin` for a reader who may not pin there |
| `DELETE /messages/{id}/pin` | the same | Unpins → 204, pinned or not, whoever pinned it |

- **Who may pin:** the holders of `community.channel.manage` (admins and editors), in every channel; and in a channel whose posting is by role (`post: "roles"`), the holders of those roles who may post there now: their address verified and no time-out running, as for a message. So the artists pin in `#announcements`, and nobody but staff in a channel every member posts in. One rule, `service.may_pin`, behind `can_pin` and both routes; a channel they can't read answers as a missing one does. An artist may unpin another's or staff's pin there: they run the channel together.
- **`MessageView` gains `pinned: bool`,** so the message shows its mark in the feed and the button of those who may pin says Pin or Unpin. Always false in a direct message.
- **What can be pinned:** a message shown in the channel's own feed, anyone's, announcements too. Not a thread's reply: its place is its thread.
- **What ends a pin:** the message being deleted, or hidden or held (by a moderator, or by its author's edit). One let through again isn't pinned again: whoever pinned it saw other words. An announcement whose thing isn't live is left out and comes back with it.
- **An edit within the 15 minutes keeps the pin,** and the list shows the new words: they've passed the filters again.
- **Ten at most in a channel,** held under the channel's row lock, so two people pinning at once can't pass it.
- **Live,** on the socket already open: `channel.pins {channel, pins}` to each socket that may read the channel, visitors included, when its count changes; and `message.changed` to those watching it, as for an edit. The open list is read again on either. No notice, no mail, and no unread count moves.
- **The page,** as VM Website's board draws it (its commit `645a3a2`, canvas 176, ten states; every measurement in its `dev plans/2026-12-15-pinned-messages-board.md`; its owner's pick, "A, a panel"):
  - **The button,** at the right end of the channel's head: the pin, "Pinned" and the count, `aria-expanded`; its word for screen readers only at 560 px and under. Shown while something is pinned, or while the list is open. The head keeps its height with it or without.
  - **The list** ("Pinned messages" and Close): a panel over the feed's right side; at 560 px and under it fills the feed's box. Each row is the message as the feed draws it, with no reactions, replies or reports; "Pinned by Dana", or "Pinned by a former member" when `by` is null; "Show in the channel" while the loaded feed holds it; and Unpin for those who may.
  - **In the feed:** "Pinned" beside the time, for everyone; Pin or Unpin after Reply in thread. An announcement's card has no row of actions, so it gets one for those who may pin.
  - **Focus:** the list's title on opening and after an Unpin there; the button on Close, or the message box once the button has gone; the message on Show in the channel. Escape closes the list, as do another channel and a thread.
  - **Its words:** "Nothing is pinned here now.", "Loading…", "The pinned messages couldn't be loaded." with Try again, and for `community.pins_full` "This channel has 10 pinned messages, the most it can have. Unpin one first."

## 3. Data

`community_0004_pins.py`, on the branch `community`, after `community_0003`. No row-level security, as the module's other tables: the routes check the person.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `community_message` | `pinned_at` | `timestamptz` | yes | null: not pinned |
| | `pinned_by` | `UUID` | yes | → `auth_user` `ON DELETE SET NULL`; index |

A partial index, `ix_community_message_pinned` (`channel_id`, `pinned_at`) where `pinned_at` isn't null; a check that a pinned row is shown and in no thread, so no path can leave a hidden message pinned. Columns, not a table: a pin is one fact about one message, and goes with it.

## 4. Files

- **New:** `migrations/community_0004_pins.py`, `backend/community/pins.py`, `web/Pins.tsx`, `tests/backend/test_pins.py`, `docs/decisions/0108-community-pins.md`.
- **Changed:** `models.py`, `schemas.py`, `router.py`, `service.py` (a message drawn, hidden, held and removed), `live.py`, `privacy.py` (the export says which were pinned), `web/Message.tsx`, `web/live.ts`, `web/pages/Community.tsx`, `web/community.css`, `web/reads.ts` and `web/pinning.ts` (new), `module.json` 0.4.0, `MODULE.md`, `CHANGELOG.md`, `boards.spec.ts`; the generated files. No kernel change, no new permission and no new setting.

## 5. Conventions this follows

`community-unread.md` and its `channel.count`; the channels' row lock in `service.py`; skill `alembic-multi-module-migrations`; memory notes "New module: hidden tests" and "Race tests that really race".

## 6. Non-goals

- Pins in a direct message or a thread; a member pinning for themselves (a bookmark).
- Ordering pins by hand; a pin that ends by itself on a date.
- A notice that something was pinned.
- Going to a message further back than the feed has loaded: the list shows it whole.
- Pins in the server copy: they're messages, which it already leaves out.

## 7. Acceptance

- `tests/backend/test_pins.py`: each thing that can be pinned and each that can't; who may pin, in each kind of channel: staff, an artist in theirs and in one open to all, one timed out or unverified, a member, a visitor; pinned twice, unpinned twice; the eleventh, with two people at once on separate sessions; each end of a pin, and a dismissal not bringing it back; an announcement whose thing goes and comes back; a pinner who leaves; a locked channel's list refused and its count 0; the migration's round trip; the overview's number of queries doesn't grow with the channels.
- The hub on the real Postgres: `channel.pins` reaches each reader who may open the channel and nobody else, after the commit.
- `tests/contract/`: the routes over HTTP alone. Web: the button, the list, the empty state after the last Unpin, focus back on the button when it closes; both themes, axe clean.
- E2e: an artist pins in one browser; in another the button appears with no reload and the list shows the message. `boards.spec.ts` measures it to VM Website's board.
- **Live:** VM Website's board check, before it lands.

## 8. The owner's answers (2026-12-14)

1. **Artists may pin too, in the channels only they post in,** beside admins and editors everywhere. *Recommended was admins and editors alone.* One artist may unpin another's message there.
2. **A "Pinned" button with a number,** opening a list, not a bar always in view. *As recommended.*
3. **Ten at most in a channel.** *As recommended.*
4. **Visitors see the pins** in channels open to everyone. *As recommended.*

VM Website's board is drawn (2026-12-15, §2); the build started once #260 had landed (2026-12-16).

## 9. As built, where §2 didn't say

- **An announcement whose thing has gone holds no place of the ten,** so its return can make eleven; the next pin is refused until there are fewer than ten (decision 0108).
- **The count is told as an announcement's thing goes and comes back too:** community listens to `kernel.content.unpublished`, and tells `channel.pins` on it and on `kernel.content.published` where the thing's card is pinned (CodeRabbit on #261).
- **Unpin on a message deleted or hidden a moment ago** answers 404 and the page takes it as done: the pin went with the message.
- **On a phone the list covers the feed,** so nothing under it is marked read until it's shut (0.3.0's rule: reading is the newest message on the screen).
- **Under the pointer,** the count and an open button's words stay strong where the board turns them the accent: Machined Light's accent is 4.0 to 1 on the tinted ground, under WCAG's 4.5.
