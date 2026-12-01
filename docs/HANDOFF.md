# Handoff

Overwritten every session. This one: 2026-11-30, about 15:30 to 19:45 Eastern, Claude Code on the owner's machine, session M4r, the main lane.
- **Landed:**
  - #184, comments 0.1.1 and reactions 0.2.1;
  - #185, M4q's handoff;
- **Landed later the same evening:** #188, media 0.2.0's videos (ecbb621), after three review rounds.
- **Landed the next morning:** #190, comments 0.1.2 (E2, E3), at 423e503, with CodeRabbit's fix (the note's Sign in declares its own underline). VM Website Dev 36 has been told and will measure E2 and E3.
- **Open:** this handoff, #189, which also carries the owner's suite rule and CI's `--durations=30`.
- **The side lane landed** #186 (featured 0.2.0, players the site names) and #187 (discography 0.1.6, a single from a file). Its M18 is done and its Result is in `dev plans/done/2026-11-29-side-lane-m18-singles.md` §9.
- **`main`** is 423e503 (#190). This handoff is its own PR, #189.

## State

- **media 0.2.0, videos (#188, decision 0083):**
  - Media's Video tab, drawn to VM Website's AdminMedia board, its Video states, all but Replace (the contract's non-goal).
  - An MP4 or WebM of up to 500 MB goes straight to the bucket through `kernel.uploads`, after the browser has read an MP4's `moov` box for its codecs (H.264 and AAC only), measured the file in a `<video>` and drawn its first frame to a WebP.
  - The server keeps that frame as the video's own poster, at the video's shape, never in Images.
  - A poster from Images is a `media_use` of that image. WebVTT captions are up to 1 MB, and a YouTube link is read through embeds.
  - A delete is held while hook 11's `USES` place the video.
  - The public read by ids, hook 11's `media.video`, "Upload a video" in `refs.upload`, and `useVideos` in `public.ts`.
  - `storage.head` and `uploads.finish` give back the file's name the ticket signed, so `Landed` gains `filename` (SPEC 6).
  - media requires `embeds ^0.1`. A 0.x caret stops at the next minor, so blog 0.1.10, discography 0.1.7, portfolio 0.1.1 and roster 0.1.3 take media `>=0.1.4 <0.3`.
  - Every recipe with media gains embeds: `mechframe new --recipe publication` had been refused while every test passed, and `cli/tests/test_recipe.py` now checks each recipe's built modules have what they require.
- **comments 0.1.2 (#190):** VM Website's take of 0.1.1 (Dev 35) closed everything but E2 and E3. 0.1.2 is the note's Sign in in the note's own colour, underlined 5 px below, and More comments in the 1.55 line, each checked in `boards.spec.ts` and seen failing first. The owner's calls keep E1, E4, A8 and A9 as built.
- **Step 3** closes once VM Website measures E2 and E3; roster's check passed (Dev 33). **Step 2b** has #178, #179, #183, #186, #187 and #188 in; featured 0.2.1 and media 0.2.1 are left.
- **Progress:** v1.0 is at 82% (51 of 62). The ledger is republished from `main` 3457ade.

- **Suites (the owner, 2026-11-30):** there is no full local suite before a push. Both lanes run the targeted set, and CI's free full suite is the gate (`CLAUDE.md`, "Two lanes"; knowledge decision 0009, rule 9). CI's pytest prints its 30 slowest tests (`--durations=30`). The first list (#189's run, 2026-12-01): the slowest took 24 s and the thirty sum to about 2.7 minutes of a 17-minute run, so no test is worth a `slow` mark. The time is the count, about 4,300 tests. The one lever left is running them in parallel (`pytest-xdist` with a database per worker), low priority now that the full suite runs in CI. End-to-end tests follow the same rule (the owner, 2026-12-01): the changed modules' specs locally, and the whole suite in CI on every PR that touches code (`e2e.yml`), gating landing beside "CI result". The site smoke run stays on `main`, weekly and by hand.

## Next

1. **Main lane:** `dev plans/2026-11-30-next-session-m4s-featured-picker.md`: featured 0.2.1 (the picker's uploads, kinds on items, `USES`, and VM Website's Players F1, F2 and F4), then media 0.2.1 (`useVideo`), then the e2e bucket PR.
2. **Side lane:** `dev plans/2026-11-30-side-lane-m19-link-it.md`: discography's "Link it" through `roster.profile`, in a worktree.
3. **VM Website** takes media 0.2.0 and comments 0.1.2, and measures Media's Video tab and comments' E2 and E3. The owner takes discography 0.1.6 with featured 0.2.1, so Admin › Music and Players are measured once.

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080) before the first real video upload: R2 › the public bucket › Settings › CORS policy, as the contract's §2 A gives it, with each site address that uploads.
- **Removing the worktrees** `discography-0-1-0`, `roster-contract-owner-a7eeaa` and `discography-single-from-file-2fee24` (each `node_modules` junction needs `cmd /c rmdir` first).
- **Dates:** whether other modules' dates follow TimeAgo's US order (blog's byline, campaigns', pages' and social's use the reader's locale; blog's server copy writes "28 November 2026").

## Notes

- **IDs:** this session used decision 0083 and `media_0002`. **The main lane has** 0084 and 0086 to 0089; `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`. **The side lane has** 0085 and 0078 and 0079; `kernel_0019`, `embeds_0001`, `discography_0004`.
- **The e2e bucket**, moved out of #188 (its PR body says why):
  - Turning storage on in `harness/e2e.py` changes every spec's world, since all of them run with storage off today.
  - Playwright's Chromium has no H.264, so the stand-in is a WebM, perhaps recorded in the page from a canvas with MediaRecorder.
  - `moto[server]` goes in `requirements-dev.in` and is re-pinned with uv (`docs/COMMANDS.md`).
  - Its §7 line also needs featured 0.2.1's Add video and media 0.2.1's player.
- **Review bots:** cubic is out of quota until 18 December, and CodeRabbit is often rate-limited. Ask Codex again with `@codex review`.
- **Traps met:**
  - **A 0.x minor bump** breaks every `^0.x` that requires the module: grep the manifests' `requires` and widen each in a patch.
  - **A recipe** is refused for a module's missing requirement only once all its modules are built, so no test had caught publication.
  - **The harness's `_test/reset`** clears no module's rows. A contract test must isolate by unique names, never expect an empty list.
  - **Bash heredocs and the Write tool decode backslash escapes:** build test bytes with `bytes([...])`, never `"\x.."` in a patch.
  - **`git checkout -b` onto an existing branch fails and leaves you where you were.** A merge then lands on the wrong branch, so check `git status -sb` before merging.
  - **`git status` shows `web/schema.ts` files modified with no diff** after `npm run api:types` (stat only). Delete each and `git checkout --` it.
- **Still true:** the full Python suite takes about 30 minutes and the whole e2e suite about 10. Write patch scripts with the Write tool, run them with `python -I`.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
