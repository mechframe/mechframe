# Side lane (M36): the date icon, the template's keep-alive, then the owner's pick

Written 2026-12-24 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"); `discography-single-from-file-2fee24` is clean, detached at a34fac4e, and can be used again: `git switch -c <branch> origin/main` in it. The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **Never touch the main lane's files:** `modules/media/`, `modules/discography/`, `modules/featured/` (its #300) and `modules/payments/` while Stripe is being set up, unless the owner picks 4's first item.
- **A fault's test is seen failing before its fix.**
- **What changes how a page looks lands only after VM Website measures it.**
- **A kernel contract change steps the build** (decision 0102; `0.1.0-dev.12` is next): agree it with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state (verified 2026-12-24)

- `main` is 6016368f (#299), then the main lane's docs PR. Kernel `0.1.0-dev.11`; community 0.4.3, shop 0.1.9, downloads 0.1.9.
- Open: the main lane's #300 only. Yours: none; M35 landed everything (`dev plans/done/2026-12-21-side-lane-m35-land-and-pick.md`, its Result).

## 4. The job, in order, one PR each

1. **KS14, the date fields' calendar icon is nearly black in dark themes** (blog, campaigns, discography, featured, pages, portfolio and social use native `datetime-local` inputs). The kit sets no `color-scheme` but the QR code's (`kernel/web/src/ui/kit.css`), so the browser draws its light icon. VM Website's note: its `dev plans/2026-12-23-premerge-f7-294.md`, "KS14". Setting it for the whole page also turns the scrollbars dark, so **show the owner a before and after first**, with the narrower choice (the date fields alone). Then build the pick; VM Website measures it.
2. **The template's keep-alive.** `templates/site/Dockerfile` leaves uvicorn's 5-second default. If the host's edge keeps a connection open longer, a request can meet a closing one and fail. No fault has been seen from it: read Railway's docs and uvicorn's first, and change it only if they show the mismatch.
3. **Pillow 13.1, once it's out** (planned for 2027-01-02): raise the floor in `requirements.in`, compile the pins again, remove CVE-2026-137940 from `tools/pip_audit_allow.json` (decision 0116). The entry ends 2027-01-15, and CI fails on every PR after that.
4. **Then the owner's pick.** Put these to them, each with pros and cons and your pick:
   - **PY14 and PY15,** VM Website's two finds in Connect Stripe's window: it doesn't say to choose Snapshot, though Stripe now recommends Thin, and nothing checks the refund permission as it connects (`C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, its end);
   - **Downloads' Add a file** doesn't ask before the tab closes while a file goes up, as Media and Music now do. The owner was offered it once and didn't answer;
   - **V8:** Media › Video's search hint is dimmer on the site than on the board. After #300 lands;
   - anything VM Website sends as an ask.

## 5. Ask the owner, don't decide

- Any kernel contract, any wording, anything outward-facing, and anything from after v1.0 (the module roadmap).

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest; never give pytest a path list that may be empty (it runs everything).
- Vitest with `--pool=threads --maxWorkers=2`. Browser tests from a throwaway config in `test-results/e2e-config/`, its `outputDir` in the scratchpad, its `webServer` timeout 300 s; delete it before lint. Never beside pytest.
- After merging `main`: `npm.cmd run api:check`, `mechframe catalog --check` (`PYTHONPATH=cli`, `python -m mechframe`), and `--check` on `python -m tools.openapi`, `tools.themes`, `tools.event_schemas`, `tools.host_variables` and `tools.site_template`. CI's fonts are wider than this PC's.
- CSS: search for a class name before you use it. Lint reads "#300" in a TypeScript string as a color.
- Nobody wakes you when CI passes (25 to 38 minutes): ask the owner to say "land".

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. (`discography_0004` went to #297.)
- **The main lane's:** decisions 0091, 0118 to 0120; `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used, up to five promotion candidates) and tell the main lane.

## Result

**State, 2026-12-25, Eastern.** Landed, in this order, each by fast-forward on green CI with no review thread open:

- **#303** (1923e765), KS14: a date field's calendar icon in a dark theme.
  - The owner's pick from the before and after: "Date fields alone", not the whole page in the dark scheme (`dev plans/2026-12-25-ks14-date-icon/before-after.png`).
  - The kit's date, time, month and week fields take their `color-scheme` from the theme's optional token `ext.color-scheme` (`themes/README.md`). Vibrant Mindz names `dark`. `tests/test_themes.py` holds it, and the kit's spec holds Chromium's icon to 3:1 on the field's fill.
  - VM Website measured it at 1923e765: the icon goes from 1.06:1 to 19.74:1 in all seven of its date fields, and 98 of 98 other shots are the same. The measure is on the PR.
  - What comes with it, fine by the site: the colours of the part of the date being typed, the calendar button's focus ring (now visible), and Chrome's pop-up calendar, dark on a device in dark mode.
- **#306** (ea71921e): the worker test that failed #303's CI at random (`assert 2 == 1`).
  - `kernel/tests/test_worker.py`'s `test_the_web_process_runs_none_when_not_asked` asked how many jobs the site's worker ran. It now asks after its own job.
  - The cause: the suite shares one database, a site's worker runs the kernel's jobs too, and an earlier test had left one queued and retrying on a timer.
  - Seen failing first, every time, with such a job left on purpose. The test keeps that job in and removes it after.
  - Test only: nothing a site runs changed. The owner: "land it".
- **#305** (fa4524ae), KS15, the owner's pick: the kit's note and a word wider than it.
  - The fault: a file's name with no space in it ran out of the note and the window, and took the note's Close with it, where no pointer could press it.
  - The fix: one rule in `kernel/web/src/ui/kit.css`, `.mf-toast-text { min-width: 0; overflow-wrap: anywhere; }`. The note grows by a line and keeps its width, its place and its Close.
  - Its test was seen failing first. cubic asked that it prove the word breaks, so it counts the lines the name is on; that was seen failing on a build without the rule.
  - VM Website measured it at fc5923df, 32 pairs at four widths: right, nothing to change. The measure is on the PR, and the picture is `dev plans/2026-12-25-ks15-note-long-word/before-after.png`.
  - It landed after the main lane's #304, so it took `main` twice. Neither merge changed what was measured.

No kernel contract changed: the kernel stays `0.1.0-dev.11`. No module's version, no decision and no migration.

**Job 2, the template's keep-alive: read, and left as it is.**
- uvicorn's `--timeout-keep-alive` is 5 seconds unless set.
- Railway's docs (Networking, Specs & Limits) say only that idle HTTP/1.1 connections are closed after 60 seconds between requests. They don't say which side of the edge that is, or what an app's own keep-alive should be.
- So the docs don't show the mismatch, and no fault has been seen from it. If a site ever logs a 502 on a request that reused a connection, this is the first place to look.

**Job 3, Pillow 13.1: not out.** 13.0.0 was the newest on PyPI on 2026-12-25. It's planned for 2027-01-02, and the allowlist's entry ends 2027-01-15 (decision 0116): CI fails on every PR after that.

**The owner's picks, 2026-12-25:** "Date fields alone" for KS14; then "KS15, the note"; then "Fix the flaky test".

**IDs used:** none. Decisions 0109 and 0110 and section 7's four migrations are still free.

**For the main lane:**
- #305 isn't yet in `CLAUDE.md`, `AGENTS.md`, `docs/progress.json` or the ledger as landed. #303 and #306 are, since #304.
- KS16 is yours to put to the owner: the kernel's own problems `kernel.unreachable` and `kernel.unexpected_answer` carry no `detail`, so a page that shows `error.detail` draws an empty red note. VM Website found it while measuring #304. This lane didn't start it.

**For VM Website, taking `main`:**
- Its `design/theme/vibrant-mindz/tokens.json` takes the theme's new token, `ext.color-scheme`, with `kit.css` and the theme's `tokens.css`.
- Not seen for KS14: Safari, Edge, a Windows really in light mode, Firefox's pop-up, and `date`, `time`, `month` and `week` fields (the site has none).
- Not shot for KS15: a failure's note, a note inside an open dialog, any browser but Chromium. The break falls wherever the line ends ("…final.mp / 4 is in the library.").

**Left:**
- Pillow 13.1, when it ships.
- Section 4's picks the owner didn't take: Downloads' Add a file (offered again, not taken), PY14 and PY15, and V8.
- Not traced: which test leaves the export job that #306's test met.
- The worktree `discography-single-from-file-2fee24` is left clean and detached at `main` once this PR lands, for the next side lane.

**Traps met:**
- A count of what a site's worker ran takes in the kernel's jobs other tests left in the one database. Ask after the test's own job, or take the kernel's jobs off the worker as `kernel/tests/test_events.py`'s `_site` does.
- Two lanes pushed in the same minute, and landing is by fast-forward: the second merged `main` and waited for CI again, about 45 minutes. Agree the order before either pushes, and hold the second's push until the first is in.
- VM Website's sessions roll over, several in a day. List the sessions before each send, and write each ask to work cold.
- On the kit's page, a new button's name that holds an old one's name breaks every test that finds the old one by name.
- ESLint leaves `**/dist/**` alone, so a throwaway Playwright config under `test-results/e2e-config/dist/` can be there while lint runs. Delete it all the same.
- The kit's spec needs no harness: build the harness's web to the scratchpad and serve it with `vite preview`. It doesn't take the one end-to-end slot.
- Railway's `fetch-docs` tool failed all session. Its `search-docs` and a plain fetch of the page worked.
- CodeRabbit was at its free review limit all day and reviewed none of the three. cubic reviewed each, and Codex found nothing in any.

**Promotion candidates:**
1. "A test asks after its own job, never how many a shared worker ran", for `verify-real-pass`.
2. "Try a long word with no space, a file's name, in every box that shows someone's words", for `verify-real-pass`.
3. "With fast-forward landing and two open PRs, agree the order before either pushes", for `git-and-ci-traps`.
4. "Another project's sessions roll over: list them before each send, and write the ask to work cold", for `knowledge/owner.md`.
5. "Railway closes idle HTTP/1.1 connections after 60 seconds, and its docs don't say what an app's keep-alive should be", for `railway-deploy-playbook`.
