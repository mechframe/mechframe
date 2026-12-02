# 0078: the kernel's Moderation queue screen

- **Date:** 2026-12-02
- **Status:** Decided. The owner approved `dev plans/contracts/moderation-queue.md` on 2026-12-02, its six answers each as recommended, after choosing on community's contract (§8, 9) to build the queue first, as a kernel PR of its own, by whichever lane is free. Built in the side lane, with the main lane's word on `routes.py` once hook 9 (#200) had landed.
- **Context:**
  - K3 (decision 0039) built moderation's reports, cases, filters and actions, with their routes, and left the pages to K4; K4 left the queue to site step 4. So comments' reports (#175) went to a queue nobody could see, and community, step 4, would add more.
  - VM Website's AdminModeration board draws the queue: each row says what it is, why, how many reported it and when, who wrote it and their earlier reports, and what they posted, with one-click Hide, Delete, "Time out for a day", Ban and Dismiss; Open and Handled; a Filters card; what each action does. The Dashboard board draws a Moderation card.
  - K3's case view had none of the words: no name, no "what", no earlier count, no list of what the person looking may do, no Handled tab or counts, and an action needed a reason the board has no picker for.
- **Decision:**
  1. **A case keeps the thing in words.** `moderation.Item` gains `what` ("A comment on Catalyst") and `author_name` (an author with no account, such as a guest), kept on the case when it opens (`kernel_0019`), as the excerpt is. With no `what`, a case shows its kind's `label`, else its entity with an article (`label_of`: "comments.comment" is "A comment").
  2. **The case's view** names its author (the display name, "A member" with none, "A former member" once gone, or the guest's name), counts their earlier cases (every one, dismissed included: the owner's answer 6), leads with the reason most reported (ties in `REASONS`' order; `filter` for a hold), gives the newest note on an `other` report and what the filters held, and lists `actions`: what the person asking may do now, in `ACTIONS`' order, as `act`'s own rules would let through.
  3. **The list** takes `status=handled` (every closed case, the newest closed first) and `order=oldest`, and answers `counts: {open, handled}`, `reported_before` (the open cases' authors who have an earlier case) and `filters` (how many words and sites the kernel's filters hold, and the link limit), so an editor, who can't read the settings section, sees the Filters card whole.
  4. **One click** (the owner's answer 1): an action with no reason takes the case's leading reason, `spam` for what the filters held.
  5. **The screen** at `/admin/moderation` (`kernel.moderation.act`), in the sidebar's Community section between community's Channels and comments' Comments to approve: the kernel's own items may now sit in a module's section. Ban asks first (answer 2). Edit on the Filters card, for holders of `kernel.settings.manage`, edits the three filters through the settings route with its save conflict.
  6. **The moderators' log** at `/admin/moderation/log` (answer 3), the queue's "Activity log": K3's narrower log, its people named (`people`, names alone, no address).
  7. **The Dashboard** (answer 5): the board's Moderation card, and the kernel's "Needs you" item `kernel.reports_waiting` while any case is open, both for moderators only.
- **Alternatives:**
  - Computing a case's words each time from its module's `describe`. Not taken: a deleted thing has nothing to describe, and the queue keeps what was reported.
  - Reading the filters for the card through the settings section. Not taken: editors moderate but don't hold `kernel.settings.manage`.
  - Linking "Activity log" to the full Activity page. Not taken: it needs `auth.audit.read`, which editors don't hold, and shows addresses.
- **Consequences:**
  - A module's `describe` may now give `what` and `author_name`; comments 0.1.4's does, in the same PR ("A comment on [its thing's title]", and a guest's name), with the main lane's word.
  - Community adds its two holds' rows to the Filters card through a props slot, `admin.moderation.filters`, which comes with it (answer 4); `moderation.FILTER_REASONS` gains `new_member` and `repeat` then.
  - `kernel_0018` is the main lane's and unwritten: `kernel_0019` follows `kernel_0017`, and whichever comes second follows the other.
- **See:** `dev plans/contracts/moderation-queue.md`; decisions 0031, 0037, 0039 and 0040; `dev plans/contracts/community.md` §8, 9.
