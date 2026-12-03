---
feature: The kernel's Moderation queue screen (decision 0078; K3's queue, left by K4 for site step 4; community.md §8, 9)
status: approved
approved: 2026-12-02, §8's six answers, each as recommended
plan: `dev plans/contracts/community.md` §8, 9 (the owner, 2026-12-02: build it first, by whichever lane is free)
pr: — (read from GitHub just before the push)
---

# Contract: the Moderation queue

## 1. Goal

Staff holding `kernel.moderation.act` open Admin › Community › Moderation queue and see every open report and every post the filters held, newest first: what it is, why, how many reported it and when, who wrote it and how often they've been reported before, and what they posted. One click hides it, deletes it, times its author out for a day, bans them (with `auth.user.suspend`) or dismisses it, and the row says what happened. A Handled tab keeps what's been decided. The Filters card shows and edits the kernel's blocked words, blocked sites and link limit. The Dashboard gets the board's Moderation card and a "Needs you" item while reports wait. That's VM Website's AdminModeration board and the Dashboard's Moderation tile. Comments' reports, waiting since #175, finally have somewhere to be seen.

## 2. Interfaces

**Kernel, `moderation.py`** (K3's routes stay; these widen them):
- `Item` gains `what: str | None = None`, the thing in words ("A comment on Catalyst", "A message in #general"), and `author_name: str | None = None`, a name for an author with no account ("Sam"). `Kind` gains `label: ClassVar[str] = ""` ("A comment"). The case keeps both when it opens, as it keeps the excerpt; with no `what` it shows the kind's label, else "Something reported".
- **The case's view** gains:
  - `what`;
  - `author: {name, guest, earlier} | null`: the account's display name ("A member" with none), or `author_name` with `guest: true`; `earlier`, the author's cases opened before this one (§8, 6);
  - `reason`: the leading reason (most reports, then `REASONS`' order), `filter` for a hold;
  - `note`: the newest note on an `other` report, for "Something else: [note]";
  - `held`: the filters' reasons for a hold (`term`, `domain`, `links`);
  - `actions`: what this person may do now: `dismiss`; `hide` and `delete` where the kind lists them; `time_out` and `ban` only where the author is an account and not staff; `ban` only with `auth.user.suspend`.
- **`listed`** takes `status` `open`, `handled` (actioned or dismissed, the newest closed first), `actioned` or `dismissed`, and `order` `newest` (the default) or `oldest`, and answers `counts: {open, handled}` and `reported_before`, the open cases whose author has an earlier one.
- **`act`'s `reason`** may be left out: it's the case's leading reason, and `spam` for a hold (§8, 1).

**Routes** (`routes.py`, once hook 9's #200 has landed, since it changes that file; the main lane's word, 2026-12-02):
- `GET /api/kernel/admin/moderation/cases?status=&order=&kind=&source=&cursor=&limit=` → `Cases {items: [Case], counts, reported_before, next_cursor}`.
- `POST /api/kernel/admin/moderation/cases/{id}/actions` → `{action, reason?, note?, minutes?}`.
- The rest are K3's as they are: `GET .../cases/{id}`, `GET .../log`, the settings section `kernel.moderation`.

**Attention** (`attention.py`): the kernel's own item `kernel.reports_waiting` for holders of `kernel.moderation.act` while any case is open: "[n] reports are waiting" / "Reported posts stay up until someone acts. The oldest has waited [time]." / "Review reports", a warning.

**The web,** `kernel/web/src/admin/`:
- **`Moderation.tsx`** at `/admin/moderation` (permission `kernel.moderation.act`), drawn to the board under `.mf-admin-look`:
  - **Heading:** "Moderation queue", with the line "Reports from the community and comments, newest first. Every action is written to the activity log." and the button "Activity log".
  - **Attention:** while any are open, "Reports are waiting" / "Reported posts stay up until someone acts." and, when there are some, "One member has been reported before." or "[n] members have been reported before." Its link "Start with the oldest" sets `order=oldest`.
  - **Tabs:** "Open ([n])" and "Handled ([n])".
  - **Each row:**
    - its `what`, a link to the thing while there's one;
    - why: "Harassment", "Something else: [note]", or "Held by the filters: a blocked word", "a blocked site" or "too many links";
    - by: "Reported by [n] people" or "Reported by 1 person", or "Held by the filters", with the relative time;
    - who: "[name], [n] earlier reports" or "No earlier reports", and "[name], a guest";
    - the excerpt;
    - buttons from `actions`: Hide, Delete, "Time out for a day" (`minutes` 1,440), Ban, Dismiss. Ban asks first (§8, 2).
  - **After an action,** the row's line is the board's: "Hidden. The author can still see it." · "Deleted for good." · "Timed out for a day." · "Banned and signed out." · "Dismissed. The post stays up." A Handled row shows its outcome and when.
  - **Empty:** "Nothing to review" / "New reports will show up here."; "Nothing handled yet" / "Reports you act on show up here."
  - **Filters card:** Blocked words ("Messages and comments with them are held", "[n] words"), Blocked sites ("Links to them are held", "[n] sites"), Links ("More than [n] in one post is held"). Edit, for holders of `kernel.settings.manage`, opens a dialog for the three, saved through the kernel's settings route with its save conflict.
  - **"What each action does":** the board's five lines.
- **`ModerationLog.tsx`** at `/admin/moderation/log`, the Activity log button's page (§8, 3): K3's narrower log, in the Activity page's table, for holders of `kernel.moderation.act`.
- **The sidebar:** "Moderation queue" in the Community section, between community's Channels and comments' "Comments to approve". `sidebar.ts`'s kernel items may name a section, and `ADMIN_SECTIONS`' Community lists `/admin/community`, `/admin/moderation`, `/admin/comments`.
- **The Dashboard's Moderation card** (§8, 5), a `StatCard` for holders of `kernel.moderation.act`: "Clear" or "[n] open"; "0 open reports" or "[n] open reports"; "Nothing waiting in the queue" or "The oldest has waited [time]"; linking to the queue.
- **Pages** in `kernel/kernel.json`, `app/pages.ts`, `app/screens.ts` and `server_copy.py`'s list, held equal by their tests.

**Comments 0.1.4** (the main lane's module, with its word): `describe` gives `what` "A comment on [post title]" and a guest's `author_name`. Until then a comment shows as "A comment", and a guest's as "A guest".

## 3. Data

`kernel/migrations/0019_moderation_case_words.py` (`kernel_0019`): `kernel_moderation_case` gains `what` `varchar(200)` null and `author_name` `varchar(120)` null, and the index `(author_id, opened_at)` for `earlier`. The downgrade drops them.

## 4. Files

- **New:** `kernel/migrations/0019_moderation_case_words.py`; `kernel/web/src/admin/Moderation.tsx`, `ModerationLog.tsx`, `moderation.css`, their tests; `docs/decisions/0078-the-moderation-queue.md`.
- **Changed:** `kernel/backend/kernel/moderation.py`, `models.py`, `routes.py` (after #200), `attention.py`, `server_copy.py`'s page list, `kernel/kernel.json`; `kernel/tests/test_moderation.py`, `tests/test_migrations.py`; `kernel/web/src/app/pages.ts`, `screens.ts`, `slots/sidebar.ts`, `admin/Dashboard.tsx`; the OpenAPI spec and `schema.ts`; `SPEC.md` (6's moderation line, 8's admin pages, the change log); comments 0.1.4, as above.

## 5. Conventions this follows

`CLAUDE.md` (Rules; Two lanes); `dev plans/contracts/k3-moderation.md` and decision 0039; `k4-web-kernel.md` and decision 0040 (the admin look); `Activity.tsx` and `People.tsx` for an admin list; comments' `AdminComments.tsx` for a queue's tabs and row lines; memory notes "Board parity e2e pattern" and "aria-label holds the visible words".

## 6. Non-goals

- Reporters' names on the screen, appeals, a word to the reporter.
- Bulk actions, search, a reason picker, a note box (§8, 1).
- Live updates: the queue reads again on focus and after each action.
- Restoring a banned account here (People does), or lifting a time-out (K3's route, no button yet).
- Community's own holds (new members' links, repeats) in the Filters card (§8, 4).

## 7. Acceptance

- `kernel/tests/test_moderation.py`: `what` and `author_name` kept at opening; `author` with a name, without one, and a guest; `earlier` counting only earlier cases; the leading reason and its ties; `note`; `actions` for an editor, an admin, staff as the author and an author with no account; `status=handled`, `order=oldest`, `counts` and `reported_before`; `act` with no reason taking the leading one, and `spam` for a hold; the attention item for holders only.
- `tests/test_migrations.py`: `kernel_0019`'s round trip.
- Web: Moderation (open and handled tabs, each row's words, each action's line, Ban's confirmation, actions shown only as `actions` allows, the attention and its oldest-first link, both empty states, Filters' Edit for a settings holder only, its save conflict); ModerationLog; the sidebar's place; the Dashboard card; both themes; axe clean.
- E2e `kernel/tests/e2e/moderation.spec.ts`: a comment reported in one browser is hidden from the queue in another, and its row says so; board parity for the row and the Filters card.
- `tests/` and `kernel/tests/contract/`, lint, types, Vitest. **Live:** VM Website's board check of the queue and the Dashboard tile.

## 8. The owner's answers (2026-12-02, each as recommended)

1. **One click, no reason picker:** an action's reason, which the author's mail names, is the case's leading reported reason, or `spam` for what the filters held.
2. **Ban asks first:** "Ban [name]? They're signed out everywhere and can't sign in again until an admin restores them.", Ban and Cancel. VM Website is told.
3. **"Activity log"** opens a moderators' log page of its own, K3's narrower log, since editors don't hold `auth.audit.read`.
4. **The Filters card** shows the kernel's three; community adds its two rows (new members' links, repeats) through a props slot, `admin.moderation.filters`, which comes with community.
5. **The Dashboard:** the board's Moderation card, and a "Needs you" item while reports wait, both for moderators only.
6. **"Earlier reports"** counts every earlier case about the author, dismissed ones included.

## Changes after approval

- **2026-12-02, as built:**
  - **The queue's answer gains `filters`** (how many words and sites the filters hold, and the link limit): editors moderate but can't read the settings section, so the Filters card counts from the queue's own read. Only Edit needs `kernel.settings.manage`.
  - **The moderators' log gains `people`,** each by their name alone, so its page can say who did what: K3's log had ids only.
  - **With no `what` and no `label`,** a case shows its entity with an article (`label_of`: "A comment", "An entry"), not "Something reported".
  - **Comments 0.1.4 is in this PR,** with the main lane's word: its `describe` gives `what` and a guest's `author_name`.
  - **A hold's pill** names what the filters found ("A blocked word, too many links") and its line says "Held by the filters"; §2 had "Held by the filters: …" on the pill too.
  - **The Dashboard card's line** is "The oldest came in [time ago]", from the kit's `timeAgo`.
  - **The styles** are in `admin.css`, as the kernel's other admin screens' are, not a `moderation.css` of their own; the reason words in `moderationWords.ts`, which the log shares.
  - **Codex on #202:** the queue's answer gains `oldest_open_at`, when the longest-waiting open case opened, which the Dashboard's card reads (the first case by last report isn't it once an older case is reported again); the Filters card reads the queue again after a save.
  - **CodeRabbit on #202:** a removed account's case offers no time-out or ban, only what can go of its words; after an action, focus moves to the line that took the buttons' place, Ban's dialog returning it there; the Filters dialog's fields wait while a save is on its way; oldest-first says so with "Show newest first", and another tab lists newest first again.
  - **2026-12-02, VM Website's board check of #202 (Dev 38; the owner's "Yes, all as recommended"), #204:** a row's buttons in the board's order, Hide, Delete, Time out for a day, Ban, Dismiss, filtered by `actions`, Hide the primary (Q1, Q2); 22px from the attention to the tabs and 46px from the lead with no attention, the side column level with the tabs (Q5); at 390 the reports' card 38px above Filters (Q6); a rule above each filter and each action (Q7); a handled row's line without its time (Q10); the Dashboard's card after the modules' cards (Q12). The rest VM Website draws on its boards as built.
  - **2026-12-03, VM Website's check of #204 (Dev 38, the owner's "Yes, and ask for Q14"):** the log page's breadcrumb ends "Moderation log" (Admin / Community / Moderation log), as other sub-pages' end in their own name.
  - **`kernel_0019` follows `kernel_0017`:** `kernel_0018` is the main lane's and unwritten.
