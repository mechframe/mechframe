# Handoff

Overwritten every session. This one: 2026-11-29, about 18:45 to 20:15 Eastern, Claude Code on the owner's machine, session M4q, the main lane.
- **Landed:** #179, hook 11's uses and uploads (it was green and up to date with `main`).
- **Open:** #184, comments 0.1.1 and reactions 0.2.1 to VM Website's boards, pushed about 20:05 with every local suite green; CI and the bots were pending, and Auto-fix is off. Land it first, then this handoff's docs PR.
- **The side lane landed** #181 and #182 (roster 0.1.1 and 0.1.2) and pushed #183 (hook 12); its featured 0.2.0 is next.
- **`main`** is d3d8d37 (#179). This handoff is its own docs PR.

## State

- **Comments 0.1.1 (#184, open):** VM Website's board check of comments 0.1.0 (its `dev plans/2026-11-29-take-175-comments.md`), every item, with the owner's two calls (the board wins but for A6's link; US dates):
  - the section, its Report dialog, Comments to approve and the reply-by-email pages drawn in the page's look by comments itself (C1 to C16, D1 to D7, A1 to A7, L1 to L3); the link pages are full bleed;
  - B1, another sort keeps the shown page; S1, the server copy says the section's heading and note even with no comment shown, and each comment's name, badge and date in one paragraph; D8, the kit's `TimeAgo` writes "March 3, 2026";
  - reactions 0.2.1, the comment's heart to match (C11);
  - `modules/comments/tests/e2e/boards.spec.ts` measures every item in both themes at 1440 and 390, against stand-in reads (`page.route`); it failed on every item first. Blog's e2e now waits for the copy's last line before it compares the page's words.
- **Hook 11 (#179, decision 0081):** `refs.py`'s `USES` and `kernel.refs.uses`; the web slot `refs.upload` (`RefUploadEntry`, `RefUploader`, `RefReadiness`).
- **Roster (the side lane, #181 and #182):** roster 0.1.1 is VM Website's board check of roster's admin (its D1 to D4 and K3 to K6); 0.1.2 gives `roster.public`'s `members`, `member`, `disciplines` and `page` for the site's own Collective, member pages and ring, and the editor's fieldset legends in the font's own line. No decision or migration numbers.
- **Step 3** stays "next": it closes once VM Website measures comments 0.1.1 and roster 0.1.1 exact against its boards.
- **Progress:** v1.0 is at 82% (51 of 62).

## Next

1. **Main lane:** `dev plans/2026-11-29-next-session-m4r-media-videos.md`: land #184 and this docs PR and republish the ledger, then media 0.2.0's videos, then featured 0.2.1 and media 0.2.1.
2. **Side lane:** finish M17 (`dev plans/2026-11-29-side-lane-m17-site-options.md`), then M18, discography 0.1.6, a single from a file (`dev plans/2026-11-29-side-lane-m18-singles.md`), the main lane's call so the two run side by side.
3. **VM Website** takes comments 0.1.1 and reactions 0.2.1 and measures its boards again (`design\generators\parity\`, `COMMENTS=1`); its smoke test can stop leaving comments' section out of its word comparison.

## Open questions for the owner

- The bucket's CORS at Cloudflare (contract §2 A), before media 0.2.0's first real upload.
- Removing the worktrees `discography-0-1-0` and `roster-contract-owner-a7eeaa` (a `node_modules` junction needs `cmd /c rmdir` first).
- Whether other dates follow TimeAgo's US order: blog's byline, campaigns', pages' and social's use the reader's own locale, and blog's server copy writes "28 November 2026".

## Notes

- **IDs:** this session used none. **The main lane has** decisions 0083, 0084 and 0086 to 0089; `media_0002`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`. **The side lane has** 0082 (M17), 0085 and 0077 to 0079; `featured_0002`, `discography_0003`, `kernel_0019`, `embeds_0001`.
- **Review bots:** cubic is out of its monthly quota until 18 December; CodeRabbit is sometimes rate-limited. Ask Codex again with `@codex review`.
- **Traps met:**
  - **A modal dialog's own max-width** is `calc(100% - 6px - 2em)`, so in 17px words a phone's dialog sat 20px in, not 16. `max-width: none` with the width set.
  - **A page's words against its copy:** a part drawn after the h1 (comments' section) races the comparison; wait for the copy's last line.
  - **`api:check` and the single-module schema check** fail here on line endings alone: an untouched module fails the same.
  - **A local branch named as an old one** (`fix/comments-boards`, #176's) already existed: pick a new name rather than reuse it.
- **Still true:** the full Python suite takes about 30 minutes and the whole e2e suite (167 tests) about 10; commit with `git commit -F <file>`; edit a step in `docs/progress.json` in place, one line; write patch scripts with the Write tool.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
