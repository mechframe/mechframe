# Handoff

Overwritten every session. This one: 2026-11-28, about 11:00 to 18:00 Eastern (16:00 to 23:00 UTC), Claude Code on the owner's machine, session M4o, the main lane.
- **Landed:** #173 (reactions 0.1.1) and #175 (comments 0.1.0).
- **The side lane landed** #174 (ask B, Bandcamp's own player).
- **`main`** was 018998e (#175) when this was written. This handoff is its own docs PR.

## State

- **Reactions 0.1.1 (#173).** VM Website Dev 28's X1 and X2, as the owner said (the board wins):
  - a count is drawn in the font's own figures;
  - a pill's line height is `normal`.
- **Comments 0.1.0 (#175, decision 0069).** The owner approved `dev plans/contracts/comments.md` as recommended, all seven answers.
  - **What it does:**
    - discussions under any module's live thing, named through item references and drawn by the kernel's new `content.comments` slot (`CommentParts`);
    - Top or Newest, and replies one level in;
    - reactions' `love` as each comment's heart;
    - "This comment was removed." keeps its replies;
    - reports go to the kernel's queue;
    - Comments to approve (Waiting, Approved, Spam);
    - replies by mail, through notifications for a member and a confirmed address for a guest, with a one-click unsubscribe.
  - **It came with:**
    - reactions 0.2.0: `counts`, `primeReactions`, and a row's `keys` and `small`;
    - blog 0.1.9: `open` from "Allow comments", its page's `thing`, and `CommentParts`;
    - the kernel's page parts (`server_copy.Part`, `Page.thing`), so a post's server copy holds its approved comments;
    - `refs.Ref.open`, and the kit's `TimeAgo`.
  - **The contract's "Changes after approval"** lists the review rounds (Codex and cubic). Three of them change what the contract said, and VM Website has been told:
    - Approve is offered on Spam rows too;
    - a guest's one-click unsubscribe goes to `/api/comments/webhooks/unsubscribe` (SameOriginWrites passes webhooks only);
    - staff's own first comment waits too, as the board says.
  - **CodeRabbit skipped the PR,** at 103 files against its limit of 100.
- **Ask B (#174, the side lane, decision 0075):** discography 0.1.5 and embeds 0.1.2. The Result is in `dev plans/done/2026-11-28-side-lane-m15-bandcamp.md` §9. VM Website must handle `playerItem` returning null.
- **The owner's call on VM Website's P1 and P2** (2026-11-28, "Main lane, with C"):
  - **P1:** Players' Add track gets an Upload a track.
  - **P2:** the site names its own players and where each one shows.
  - Both come to the main lane with ask C, uploaded video, in one contract. Their page is VM Website's `dev plans/2026-11-28-ask-players-places-upload.md`, at 0d9f136.
- **Worktrees:** the side lane removed its two at the owner's request. Only the detached `discography-0-1-0` is left.
- **Progress:** v1.0 is at 83% (51 of 61). Step 3 has reactions, portfolio and comments built, and roster still to go.

## Next

1. **Main lane:** fold in VM Website's board check of comments (it sends the items). Then write the contract for ask C with P1 and P2, for the owner (`dev plans/2026-11-28-next-session-m4p-video-players.md`).
2. **Side lane:** roster's contract, then the build, in a worktree (`dev plans/2026-11-28-side-lane-m16-roster.md`). This is the main lane's call, so the main lane can take ask C. The owner may swap it.

## Open questions for the owner

- The ask C, P1 and P2 contract, which changes decision 0054 and discography's non-goal.
- Roster:
  - whether the profile-tabs hook comes forward now;
  - whether a member gets permission to edit their own profile, separate from staff's (as portfolio split `.add` from `.manage`).
- Removing the `discography-0-1-0` worktree, and the two memory notes marked "can be deleted".

## Notes

- **IDs:**
  - **Used:** the main lane used decision 0069 and `comments_0001`; the side lane used 0075 and `discography_0002`.
  - **The main lane has:** decisions 0080 to 0089; `kernel_0017`, `kernel_0018`; `media_0002`, `featured_0002`, `discography_0003`, `comments_0002`, `blog_0002`.
  - **The side lane has:** decisions 0076 to 0079; `roster_0001`, `kernel_0019`, `embeds_0001`.
- **Traps met:**
  - **SameOriginWrites refuses an unsafe write that carries a foreign `Sec-Fetch-Site` or `Origin`.** The only paths it lets through are `/api/<id>/webhooks/...` and the kernel's `/api/kernel/notifications/unsubscribe` (`_WEBHOOK` in `kernel/backend/kernel/security.py`).
    - A mail provider's server posts a one-click unsubscribe with neither header.
    - A webmail client posting from the reader's browser sends both, which is why comments' one-click route sits under `webhooks/`. With the guard off there, the route checks its own secret token from the link.
  - **A module's first migration must grant its `default_roles`.** Without the grant, editors got 403.
  - **`db.expire_all()` in an async test** leads to MissingGreenlet. Read again with `db.get(..., populate_existing=True)`.
  - **Two modules' answer models with one name** (social's `Thing`) make the site's OpenAPI rename one. Give answers module-own names.
  - **Moving a row out of a list on a decision:** use `setQueriesData`, not an invalidate. An e2e that waits on the row's own message otherwise loses it to the refetch.
  - **The full suite reads the working tree.** Write the next change in a scratchpad copy while it runs.
  - **CodeRabbit skips a PR over 100 files.**
- **Still true:**
  - The full Python suite takes about 30 minutes.
  - On Windows, the generators rewrite some `schema.ts` files with CRLF only. `git checkout` them; `api:check` fails locally on line endings alone.
  - Commit with `git commit -F <file>`.
  - `docs/progress.json`: edit a step's one line in place, never through `json.dumps`.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
