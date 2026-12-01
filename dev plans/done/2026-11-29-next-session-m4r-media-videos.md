# Next session, main lane (M4r): media 0.2.0, videos

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run.
- **Yours:** media, comments, the kit, the kernel apart from hook 12; featured once the side lane's featured 0.2.0 is on `main`.
- **The side lane's:** hook 12 and featured 0.2.0 (M17), then discography 0.1.6 (M18). Tell it before you edit the kernel's `__init__.py`, `modules.py`, `app.py`, the module schema, or SPEC 4 and 6 to 8.
- **VM Website:** send its newest Dev session each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.

## 3. State (verify it)

Checked 2026-11-29, about 20:10 Eastern (01:10 UTC on the 30th):
- **`main`:** d3d8d37 (#179), then this handoff's docs PR (`docs/m4q-handoff`).
- **Open:** #184 (`fix/comments-0-1-1-boards`, 13afda5), comments 0.1.1 and reactions 0.2.1. Local suites green (4,194 Python, 1,308 Vitest, all 167 e2e); CI and the bots pending at the push; Auto-fix off. Of the generated files it edits only step 3's line in `docs/progress.json`.
- **The side lane's:** #183 (hook 12, open); featured 0.2.0 on `feat/featured-named-players`, worktree `site-options-featured-players-b17bf6`.
- **Other worktrees:** `discography-0-1-0` (detached), `roster-contract-owner-a7eeaa` (landed as #182).
- **Progress:** 82% (51 of 62). Step 3 stays "next" until VM Website measures comments 0.1.1 and roster exact. The ledger waits for #184 on `main`.
- **Review bots:** cubic is out of quota until 18 December. Ask Codex again with `@codex review`.

## 4. The job, in order

1. **Land #184, then the docs PR,** by fast-forward once "CI result" is green on each head and the bots have no open findings; a branch behind `main` gets `main` merged, main's generated files made again, and its suites run. Tell VM Website when #184 lands, then republish the ledger (`dev plans/progress-ledger/README.md`).
2. **media 0.2.0, videos** (`dev plans/contracts/video-and-players.md` §2 D, §3, §7; decision 0083; `media_0002`, granting `media.video.*`; requires `embeds ^0.1`).
   - **The board:** VM Website's `design\site\AdminMedia.dc.html`, its Video tab and every state (generator `build_step1_admin.py`).
   - **Tests first:** §7's contract tests for each route, then the browser's codec check (fixture MP4s with `avc1` and `hev1`), first frame and `refs.upload` entry.
   - **New dev dependency:** `moto[server]` for the e2e bucket: `docs/TESTING.md` and the Stack.
3. **Then:** featured 0.2.1 (`featured_0003`, decision 0084) once featured 0.2.0 is in; media 0.2.1 (`useVideo`, §2 E); discography's "Link it" through `roster.profile`.
4. **Close out** past ~400K tokens: both lanes' prompts, the side lane's Result (M17 §9) in the handoff.

## 5. Ask the owner, don't decide

- Any change to the video contract beyond its "Changes after approval"; the bucket's CORS (§2 A) before the first real upload.
- Removing the `discography-0-1-0` and `roster-contract-owner-a7eeaa` worktrees.
- Whether other modules' dates follow TimeAgo's US order (blog's byline, campaigns', pages' and social's use the reader's locale; blog's server copy writes "28 November 2026").

## 6. Environment and traps

- **Full Python suite:** about 30 minutes. Merge `main` first, then in the background: `$env:PYTHONUTF8 = "1"; $env:MECHFRAME_REQUIRE_DB = "1"; .venv\Scripts\python.exe -m pytest -q`. Don't edit files while it runs.
- **E2E:** `npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`; all 167 take about 10 minutes.
- **A module to a board:** `modules/comments/tests/e2e/boards.spec.ts` is the pattern (memory `board-parity-e2e-pattern`).
- **Patch scripts:** write them with the Write tool, run with `python -I <file>`.
- `api:check` fails here on line endings alone; an untouched module fails the same.

## 7. IDs

- **Yours:** decisions 0083, 0084, 0086 to 0089; `media_0002`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`.
- **The side lane's:** 0082, 0085, 0077 to 0079; `featured_0002`, `discography_0003`, `kernel_0019`, `embeds_0001`.
- PR numbers come from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A signed upload link can't be taken back: land the PUT on a ticket's own key, copy it to the served key, check the copy (Codex on #178).
- Cloudflare R2 takes presigned PUT, GET, HEAD and DELETE, not presigned POST.
- A board's look as computed values in an e2e spec: colours through a probe, fixed sizes as numbers, font-bound heights as the font's own line.
- A modal `<dialog>` keeps the browser's `max-width: calc(100% - 6px - 2em)`, which grows with the words' size.
