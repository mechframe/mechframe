# Next session, main lane (M4s): featured 0.2.1, the picker's uploads

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run.
- **Yours:** featured, media, comments, the kit, and the kernel apart from what the side lane names.
- **The side lane's (M19):** discography's "Link it", contract first. Tell it before you edit the kernel's `__init__.py`, `modules.py` or `app.py`, the module schema, or SPEC 4 and 6 to 8.
- **VM Website:** send its newest Dev session (Dev 35 or later) each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.

## 3. State (verify it)

Checked 2026-11-30, about 19:45 Eastern (00:45 UTC on 1 December):
- **`main`:** ecbb621 (#188, media 0.2.0).
- **Open:** #190 (`fix/comments-0-1-2-boards`), comments 0.1.2, its full suite green before the push and CI pending. #189 (`docs/m4r-handoff`), this handoff, if it isn't on `main` yet. Auto-fix is on for both.
- **On `main` since M4q:** featured 0.2.0 (#186) and discography 0.1.6 (#187), the side lane's, and media 0.2.0 (#188). Not on `main` yet: comments 0.1.2 (#190).
- **Progress:** 82% (51 of 62). Step 3 closes once VM Website measures comments' E2 and E3. Step 2b has featured 0.2.1 and media 0.2.1 left.
- **Review bots:** cubic is out of quota until 18 December. Ask Codex again with `@codex review`.

## 4. The job, in order

0. **Land #190** (comments 0.1.2), and #189 (this handoff) if it isn't on `main`, each by fast-forward once "CI result" is green on its head and no thread is open. Tell VM Website when #190 lands. If #189's CI printed its 30 slowest tests (`--durations=30`) and the owner hasn't picked yet, report them, so the owner can choose which to mark `slow`.
1. **featured 0.2.1** (`dev plans/contracts/video-and-players.md` §2 G, the main lane's half; decision 0084; `featured_0003`):
   - **Kinds on items:** `RefIn.kind` and `RefShown.kind`, checked against the slot's kinds as a link's is; the placement check allows `kind` on an item.
   - **The picker** draws the `refs.upload` entries of the type it adds, for a person holding the entry's permission and `featured.placement.manage`: the button and hint at its top, a row per file ("40% of 12 MB. It's added to the list and to Music when it's in.", progress, Cancel), then the thing made added to the list, its line from `readiness` until that answers null.
     - media's entry: "Upload a video", one file, no `readiness`.
     - discography's: "Upload a track", several files; `FullTrack.release_status` and `publish_when_ready` drive its readiness.
     - `modules/discography/tests/web/singles.test.ts` has a fake XMLHttpRequest to borrow.
   - **`refs.py`'s `USES`:** every placement of an item, whatever its dates, as `Use("<player label> player", "/admin/featured?slot=<key>")`. Media's delete then holds, and its "Used in" lists them.
   - **VM Website's Players board check (Dev 35, F1, F2 and F4):**
     - F1: `.mf-featured-strip` at 16 px, line height normal.
     - F2: `.mf-featured-shows`, `.mf-featured-intro`, a row's line and the settings' fact values at 14 px, line height normal (the admin look's list).
     - F4: the dialog's foot 33 px under "Its card shows what plays now."
     - F3 is the kit's 8 px icon gap; the board moves to the kit.
     - Measure in an e2e board spec as `modules/comments/tests/e2e/boards.spec.ts` does (memory `board-parity-e2e-pattern`).
2. **media 0.2.1:** `public.ts`'s `useVideo` (§2 E): the controls, `cue`, captions, full screen and the turns through `onPlay`, with Vitest.
3. **The e2e bucket PR:** `moto[server]` in `requirements-dev.in` (re-pin with uv), the e2e harness's storage on a ThreadedMotoServer, and every spec that assumed storage off. Then Upload a video on AdminMedia and in Players' Add video with a WebM stand-in (Playwright's Chromium has no H.264), Upload a track, and `/featured.html` playing a video.
4. **Close out** past ~400K tokens: both lanes' prompts, the side lane's Result in the handoff, and the ledger.

## 5. Ask the owner, don't decide

- Any change to the video contract beyond its "Changes after approval".
- The bucket's CORS at Cloudflare (§2 A) before the first real upload.
- Removing the worktrees `discography-0-1-0`, `roster-contract-owner-a7eeaa` and `discography-single-from-file-2fee24`.
- Whether other modules' dates follow TimeAgo's US order.

## 6. Environment and traps

- **Suites (the owner, 2026-11-30):** no full local suite before a push. Run the changed modules' tests, `tests/` and `kernel/tests/contract/`, with lint, types and Vitest; CI's full suite is the gate. If the other lane lands mid-work, merge and run the targeted set again.
- **E2E:** `npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`.
- **A version bump:** grep every manifest's `requires` for the module. A 0.x minor bump needs each dependent widened in a patch. Then `tools.openapi`, `mechframe catalog` (`$env:PYTHONPATH = "cli"`) and `tools.host_variables`; a summary change makes HOST-VARIABLES stale too.
- **Patch scripts:** Write tool, then `python -I <file>`. Heredocs decode backslashes.
- **Line endings:** `npm run api:types` leaves every `schema.ts` looking modified with no diff; delete each and `git checkout --` it.

## 7. IDs

- **Yours:** decisions 0084 and 0086 to 0089; `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`.
- **The side lane's:** 0085, 0078 and 0079; `discography_0004`, `kernel_0019`, `embeds_0001`.
- PR numbers come from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A 0.x caret stops at the next minor: a module's 0.x minor bump must widen every dependent's range in the same PR.
- An e2e browser that's open-source Chromium can't play H.264: test video uploads with WebM, or record one in the page with MediaRecorder.
- A test harness's reset that keeps module rows: contract tests isolate by unique names, never by an empty list.
