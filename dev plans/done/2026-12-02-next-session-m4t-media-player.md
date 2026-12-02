# Next session, main lane (M4t): media 0.2.1's player, then the e2e bucket

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`; MechFrame is a library of website modules an agent copies into a site, and nothing of it is deployed yet.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run. **Never switch the main checkout's branch for anyone else's work**, and expect nobody to switch it under yours: a session that needs another branch uses a worktree.
- **Yours:** media, featured, comments, the kit and the e2e harness; the kernel apart from what the side lane names.
- **The side lane's:** community's contract (M20; discography's M19 landed as #193). Tell it before you edit the kernel's `__init__.py`, `modules.py` or `app.py`, the module schema, or SPEC 4 and 6 to 8.
- **VM Website:** send its newest Dev session (Dev 36, or later) each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.
- **Ask the owner** before any change to the video contract beyond its "Changes after approval".

## 3. State (verify it)

Checked 2026-12-02, about 09:00 Eastern (14:00 UTC):
- **`main`:** 7f2dbc0 (#193, discography 0.1.8, over #194's handoff and #192's featured 0.2.1), or later.
- **Open:** nothing of the main lane's.
- **Progress:** 83% (52 of 62). Step 2b has media 0.2.1 and the e2e bucket left; Step 3 is done.
- **Bots:** Codex reviews on its own; CodeRabbit one review an hour; cubic is out until 18 December.

## 4. The job, in order

0. **Land the handoff's PR** if it isn't on `main`, by fast-forward once "CI result" is green on its head and no thread is open ("End to end" runs only for a PR that touches code, so a docs-only PR gets none). CI's Python job takes about 20 minutes: ask the owner for "land it" at the expected time.
1. **media 0.2.1, the player** (`dev plans/contracts/video-and-players.md` §2 E; patch bump, no dependent to widen):
   - `public.ts` gives `useVideo(video: PublicVideo | null, {onPlay?}) -> VideoControls`: the callback refs, the `<video>`'s props (`crossOrigin="anonymous"`, a hidden captions `<track>`), `state`, `toggle`, `position_ms`, `seek` and `seekProps`, `captions`, `cue`, `muted`, full screen, and `onPlay` at each start for `useExclusive` (`audio-player/web/hooks.ts`).
   - Read the keys and words from `audio-player/web/components/parts.tsx`'s `seekProps`, and the turns from `embeds/web/VideoPlaylist.tsx`; media must not require either.
   - Vitest: the controls, the cue (its tags removed), captions, full screen, the turns through `onPlay`. Then `tools.openapi` is unchanged; run `mechframe catalog` and `tools.host_variables` after the bump.
2. **The e2e bucket PR:** `moto[server]` in `requirements-dev.in` (re-pin with uv, `docs/COMMANDS.md`), `harness/e2e.py`'s storage on a `ThreadedMotoServer` (its env sets storage empty today), and every spec that assumed storage off. Then, in the browser: Upload a video on AdminMedia and in Players' Add video with a WebM stand-in, Upload a track, and `/featured.html` playing a video.
3. **Close out** past about 400K tokens: both lanes' prompts, the side lane's Result in the handoff, the ledger.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare before the first real upload.
- Removing the worktrees `discography-0-1-0`, `roster-contract-owner-a7eeaa` and `discography-single-from-file-2fee24`.
- Whether other modules' dates follow TimeAgo's US order.

## 6. Environment and traps

- **Suites (the owner, 2026-11-30 and 12-01):** no full local suite before a push. Run the changed modules' tests, `tests/` and `kernel/tests/contract/`, lint, types and Vitest; locally only the changed modules' e2e specs (`npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`, `TEST_DATABASE_URL` set). CI's full suite gates landing.
- **A version bump:** bump first, then `tools.openapi`, `mechframe catalog` (`$env:PYTHONPATH = "cli"`), `tools.host_variables`. `api:types` makes every `schema.ts` look modified: use `openapi-typescript <spec> -o <file> --default-non-nullable=false --check`.
- **Playwright's Chromium has no H.264:** use a WebM, or record one in the page with MediaRecorder.
- **Fake modules in Vitest** (`defineModule`) give only types of their own id; **an `aria-label` must hold the visible words**; open dialogs in the axe pass.

## 7. IDs and records

- **Yours:** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane's:** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`. PR numbers from GitHub just before each push.
- Evidence: `docs/HANDOFF.md` and the project's memory notes.

## 8. Candidates for `knowledge/`

- A button's accessible name must contain its visible words (WCAG 2.5.3); axe's `label-content-name-mismatch` finds it only when a spec opens the dialog.
- A web test double must answer what the server would after a write, once the page re-reads.
- One checkout, one writer: a second session's branch in the first's checkout moves its HEAD; use a worktree.

## 9. Result

2026-12-02, M4t (the main lane): both jobs landed.

- **#196, media 0.2.1** (9c094ac): `useVideo`, 34 Vitest tests, each of 14 mutants seen failing them; three CodeRabbit findings fixed in the same PR.
- **#197, the e2e bucket** (894fa5e): moto's bucket behind the site's own address (`BucketDoor`), `moto[server]` re-pinned (pip-audit clean), `tests/test_e2e_bucket.py`, the specs, media 0.2.2 (tile names axe found). Python 955 passed, 1 skipped, 19 xfailed.
- Suites: no full local suite, per the owner. CI took about 20 minutes for the Python job.
