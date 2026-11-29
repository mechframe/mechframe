# Handoff

Overwritten every session. This one: 2026-11-29, about 07:30 to 12:45 Eastern, Claude Code on the owner's machine, session M4p, the main lane.
- **The owner approved** `dev plans/contracts/video-and-players.md` (VM Website's asks C, P1 and P2) as recommended, all seven answers, and the side lane's split of its PRs.
- **Landed:** #178, the kernel's uploads straight to the bucket, after four review rounds (Codex three, CodeRabbit one).
- **Open:** #179, hook 11's uses and uploads, pushed after #178 landed; its local suites were green.
- **`main`** was c3c49e9 (#178) when this was written. This handoff is its own docs PR.
- **The side lane landed** #177, roster 0.1.0.

## State

- **The contract (decisions 0080 to 0084):** seven PRs.
  1. The kernel's uploads straight to the bucket (#178, decision 0080, amending 0054).
  2. Hook 11's uses and uploads (decision 0081).
  3. The site's options (hook 12, decision 0082): the side lane's.
  4. media 0.2.0, videos (0083).
  5. discography 0.1.6, a single from a file.
  6. featured: 0.2.0 is the players the site names (P2, the side lane's); 0.2.1 is the picker's uploads, kinds on items and `USES` (the main lane's, decision 0084).
  7. media 0.2.1, `useVideo`.
  - The contract's "Changes after approval" has #178's review change and the split.
- **#178, `kernel.uploads`:**
  - `begin` signs one browser PUT per ticket, fixing its type, length and `attachment`. The PUT lands on the ticket's own key, `<module>/uploads/<ticket id>`.
  - `finish` copies it to the module's key on the store's side and checks the copy (size, type, first 4 KB). A spent ticket stays until it expires, then `kernel.prune_uploads` deletes what its own key holds.
  - The holding key is Codex's finding on #178: a signed link can't be taken back.
  - Also new: `storage.signed_put`, `head`, `peek` and `copy`; `kernel_upload` (`kernel_0017`); `connect-src` for STORAGE_ENDPOINT_URL's origin while storage is set.
- **Hook 11's uses and uploads (#179, open):**
  - `refs.py`'s `USES`: a `refs.Pointer` answers `uses(db, type, ids)` with lists of `refs.Use(label, link)`, read through `kernel.refs.uses`.
  - The web slot `refs.upload`: an offer to make a module's own type from a file (`RefUploadEntry`, `RefUploader`, `RefReadiness`), drawn by the module that points. `defineModule` checks its type, permission and words.
- **Comments' board check is in** (VM Website Dev 30, 2026-11-29, on the owner's OK; VM Website's newest session is now Dev 32). It's comments 0.1.1, the next main lane's first job. The measurements are in VM Website's `dev plans/2026-11-29-take-175-comments.md`.
- **Roster (#177, the side lane, decision 0076, `roster_0001`):** a page per member, with their work through item references. A site holds at most 500 members. 83 Python tests (97% coverage), 19 Vitest, 2 e2e. Its Result is in `dev plans/done/2026-11-28-side-lane-m16-roster.md` §9.
- **Progress:** v1.0 is at 82% (51 of 62). Step 2b (this contract) is new. Step 3 stays "next" until VM Website's board checks of comments and roster pass, as steps 1 and 2 closed.

## Next

1. **Main lane:** `dev plans/2026-11-29-next-session-m4q-comments-videos.md`. First land what's open, then comments 0.1.1, then media 0.2.0.
2. **Side lane:** `dev plans/2026-11-29-side-lane-m17-site-options.md`. Hook 12, then featured 0.2.0, in a worktree, once PR 2 is on `main`.
3. **Later, the main lane:** discography's "Link it" for a credit through `roster.profile`. If wanted, a kernel admin route or link that takes either of two permissions (roster's guard finding, documented instead).

## Open questions for the owner

- The bucket's CORS at Cloudflare (contract §2 A), before media 0.2.0's first real upload.
- Removing the worktrees `discography-0-1-0` and `roster-contract-owner-a7eeaa` (its `node_modules` junction needs `cmd /c rmdir` first).

## Notes

- **IDs:**
  - **Used:** the main lane used decisions 0080 and 0081 and `kernel_0017`; the side lane used 0076 and `roster_0001`.
  - **The main lane has:** decisions 0083 to 0089; `media_0002`, `discography_0003`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`.
  - **The side lane has:** decisions 0082 and 0077 to 0079; `featured_0002`, `kernel_0019`, `embeds_0001`.
- **Review bots:** cubic is out of its monthly quota until 18 December, and CodeRabbit was rate-limited on #178. Ask Codex for a review of a fix commit with a PR comment, `@codex review`.
- **Traps met:**
  - **The Bash tool turns `\\` into `\` in a heredoc,** so a Python patch script's `b"\\x00"` became a real null byte. Write patch scripts with the Write tool and run them with `python -I <file>`.
  - **`pytest -q -q` prints no summary line.** Use one `-q` to read the counts.
  - **`black --check -q` prints nothing when it fails.** Read its exit code, or drop `-q` (#179 failed CI on one unformatted test file).
  - **A signed upload link stays good until it runs out.** Never let it point at a key the site serves.
  - **The full Python suite** now takes about 45 minutes on this PC.
- **Still true:**
  - On Windows, the generators rewrite some `schema.ts` files with CRLF only: `git checkout` them.
  - Commit with `git commit -F <file>`.
  - Edit a step in `docs/progress.json` in place, one line, never through `json.dumps`.
  - SameOriginWrites passes only `/api/<id>/webhooks/...` and the kernel's unsubscribe.
  - A module's first migration grants its `default_roles`.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
