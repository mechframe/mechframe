# 0106: A member's unread messages in each of community's channels

- **Date:** 2026-12-13
- **Status:** Decided; applied with its PR. The owner picked the gap on 2026-12-12 and gave the contract's five answers on 2026-12-13, each as recommended. The contract is `dev plans/contracts/community-unread.md`.
- **Context:** nothing said a channel had moved while a member was away. Only direct messages had an unread mark (0.2.0), and `MODULE.md` listed the channels' as a known limit.
- **Decision:**
  1. **A number beside each channel, up to 99+,** for signed-in members alone, and a "New" line in the feed over the first message they hadn't read when they opened the channel.
  2. **One mark a member and channel,** `community_channel_read`: when the last message they read was first shown. It never goes back. A channel never opened has none and counts nothing, so a new member isn't met with 99+ everywhere.
  3. **What's new is everyone else's messages first shown in the feed since:** announcements too, while their thing is live; never a thread's replies, nor held, hidden or deleted ones. A message a moderator lets through later counts from then.
  4. **The page names the message it has read to,** not "now", so one that arrives meanwhile stays unread.
  5. **The counts live on the socket:** `channel.count` sets a channel's to what it is now, for everyone who has opened it as messages come, go or come back there, and in the reader's tabs when they read further. The overview's read corrects them.
- **Alternatives:**
  - **A dot.** Not taken (the owner): it says something is new, not how much.
  - **The first visit counting everything.** Not taken (the owner): every channel would start at 99+.
  - **A row per message and reader.** Not taken: it grows with messages times members, for a list of who has read what, which nobody asked for.
  - **The socket saying "one more".** Built first, then changed in review: one told after a count that already had the message counted it twice.
  - **The page working out the line's place from the reader's mark.** Not taken: the rule for what's new would then be written twice.
- **Consequences:**
  - community is 0.3.0: two answers gain a field, and nothing is taken away. No module requires it.
  - Each message in a feed costs one count query on each process, for the members connected to it: about 10 to 30 ms for 300 of them on the owner's machine, 150 ms when all are past 99 behind.
  - Reading a busy channel costs a request every 5 seconds at most for each member at its newest message.
  - Two messages sent at once can be committed in the other order than their times. One committed after the reader's mark passed its time isn't counted once the channels are read again, though it's in the feed.
  - A pinned message is a job of its own, after this one.
- **See:** `dev plans/contracts/community-unread.md`; decisions 0085 (the channels), 0087 (who hears an event) and 0105 (`kernel.people`).
