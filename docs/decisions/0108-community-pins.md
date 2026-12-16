# 0108: Pinned messages in community's channels

- **Date:** 2026-12-16
- **Status:** Decided; applied with its PR. The owner made it a job of its own on 2026-12-13 and gave the contract's four answers on 2026-12-14. The contract is `dev plans/contracts/community-pins.md`.
- **Context:** a message worth keeping (the rules, a link, a date) scrolled away with the talk, and nothing kept it in view.
- **Decision:**
  1. **Who pins:** whoever manages the channels (admins and editors), in every channel; and in a channel only some roles post in, whoever may post there, so the artists pin in theirs. The owner's pick, where staff alone was recommended. They run the channel together: one may take off another's pin, or staff's.
  2. **A "Pinned" button with a number** in the channel's head, while something is pinned, opening the list of them over the feed (VM Website's canvas 176). Visitors see it in the channels open to them.
  3. **Ten at most in a channel,** counted under the channel's row lock, so two people pinning at once can't pass it.
  4. **A pin is two columns on its message** (`pinned_at`, `pinned_by`), and a check that a pinned message is shown and in no thread. It ends when the message is deleted, hidden or held, and letting the message through again doesn't bring it back: whoever pinned it saw other words.
  5. **An announcement whose thing has gone keeps its pin,** isn't listed or counted meanwhile, and comes back with it.
  6. **The socket says `channel.pins`,** how many are pinned now, to everyone connected who may read the channel, whatever they have open; the message itself goes to those watching it as `message.changed`.
- **Alternatives:**
  - **Admins and editors alone.** Recommended, not taken (the owner): in a channel only the artists post in, they know what should stay up.
  - **A bar always in view over the messages.** Not taken (the owner): it takes the feed's room on a phone, for what's read once.
  - **The list filling the chat on a computer too.** Not taken (VM Website's owner's pick, "A, a panel").
  - **A table of pins.** Not taken: a pin is one fact about one message, and goes with it.
- **Consequences:**
  - community is 0.4.0: answers gain fields and nothing is taken away. No module requires it, and the kernel doesn't change.
  - A pinned announcement whose thing is away holds no place, so ten more can be pinned meanwhile and its return makes eleven. All show; the next pin is refused until there are fewer than ten.
  - A pinned message further back than the feed has loaded is read whole in the list, and has no "Show in the channel".
  - Export lists what a person pinned; erase takes their name off their pins ("a former member"), which stay.
- **See:** `dev plans/contracts/community-pins.md`; decisions 0085 (the channels) and 0106 (the unread counts and their socket).
