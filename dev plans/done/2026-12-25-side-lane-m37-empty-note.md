# Side lane (M37): a failure's note with no words, Pillow 13.1, then the owner's pick

Written 2026-12-25 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"): `git worktree list` shows `discography-single-from-file-2fee24`, M36's, which can be used again once it's clean (`git fetch`, then `git switch -c <branch> origin/main` in it). The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **Never touch** `modules/payments/` or `modules/shop/` while Stripe is being set up on staging, unless the owner picks PY14 and PY15. Media and featured are free again.
- **A fault's test is seen failing before its fix.**
- **What changes how a page looks, or its words, lands only after VM Website measures it.**
- **A kernel contract change steps the build** (decision 0102; `0.1.0-dev.12` is next): agree it with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after. Tell it before you land, too.

## 3. The state (verified 2026-12-25)

- `main` is fa4524ae (#305), then the main lane's closing PR. Kernel `0.1.0-dev.11`; media 0.2.14, featured 0.2.7, downloads 0.1.9.
- No PR is open but that one. M36 landed #303 (KS14), #306 and #305 (KS15): its Result, with its traps, is `dev plans/done/2026-12-24-side-lane-m36-small-faults.md`.

## 4. The job, in order, one PR each

1. **KS16, a failure's note with no words.** VM Website's find: `C:\DEV\VM Website\dev plans\2026-12-25-premerge-media-304.md`, "KS16".
   - **The fault:** when the connection drops while an image goes up, Media's note is an empty red box with a Close. A page shows a problem's `detail`, and two problems the kernel's own client makes carry none: `kernel.unreachable` (the site couldn't be reached) and `kernel.unexpected_answer` (an answer that isn't a problem, as a host's 502 during a deploy).
   - **Where:** the line `error instanceof ApiProblem ? error.detail : "…"`, 15 times in 8 files: media's `AdminMedia.tsx` (4), `VideoTab.tsx` (3) and `ImagePicker.tsx` (2), downloads' `AdminDownloads.tsx` (2), featured's `PasteLinks.tsx` and `Players.tsx`, campaigns' `AdminEmail.tsx`, roster's `RosterAdmin.tsx`. Search again: other shapes of the same read may exist.
   - **The cure the sign-in pages have:** `said()` in `kernel/web/src/auth/words.ts` (the common problems' own words, else `detail`, else "That didn't work. Try again.").
   - **First** a web test that makes the client fail both ways and reads the note, seen failing. **Then put the choice to the owner, with pros and cons and your pick,** before you build: the client gives those two problems words of their own, so no module changes; or modules call one shared helper, which is a new thing a module may import from the kernel's web (a contract change, so the build steps). Use the words the sign-in pages already show, so no wording is new.
   - VM Website measures it.
2. **Pillow 13.1, once it's out** (planned for 2027-01-02): raise the floor in `requirements.in`, compile the pins again, remove CVE-2026-137940 from `tools/pip_audit_allow.json` (decision 0116). The entry ends 2027-01-15, and CI fails on every PR after that.
3. **Then the owner's pick.** Put these to them, each with pros and cons and your pick:
   - **PY14 and PY15,** VM Website's two finds in Connect Stripe's window: it doesn't say to choose Snapshot, though Stripe now recommends Thin, and nothing checks the refund permission as it connects (`C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, its end);
   - **Downloads' Add a file** doesn't ask before the tab closes while a file goes up, as Media and Music do;
   - **V8:** Media › Video's search hint is dimmer on the site than on the board;
   - anything VM Website sends as an ask.

The template's keep-alive was read in M36 and left: Railway's docs don't show the mismatch. Don't open it again without a fault.

## 5. Ask the owner, don't decide

- Any kernel contract, any wording, anything outward-facing, and anything from after v1.0 (the module roadmap).

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest; never give pytest a path list that may be empty (it runs everything).
- Vitest with `--pool=threads --maxWorkers=2`. Browser tests from a throwaway config in `test-results/e2e-config/`, its `outputDir` in the scratchpad, its `webServer` timeout 300 s; delete it before lint. Never beside pytest. The kit's spec runs on a static build, with no harness.
- After merging `main`: `npm.cmd run api:check`, `mechframe catalog --check` (`PYTHONPATH=cli`, `python -m mechframe`), and `--check` on `python -m tools.openapi`, `tools.themes`, `tools.event_schemas`, `tools.host_variables` and `tools.site_template`.
- A message to a VM Website session waits until the owner lets it through: tell the owner in the same turn.
- Nobody wakes you when CI passes (25 to 37 minutes): one `gh pr checks <n> --watch` in the background, or ask the owner to say "land".

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **The main lane's:** decisions 0091, 0118 to 0120; `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used, up to five promotion candidates) and tell the main lane.

## Result

**State, 2026-12-26, 2:45 AM Eastern.** `main` is 11f2d271. Landed, in this order, each by fast-forward on green CI with no review thread open:

- **#311** (5f949acf), downloads 0.1.10, the owner's pick: the browser asks before a tab closes while Add a file sends one, as in Media and Music.
  - `modules/downloads/web/tab.ts` is Media's `tabHold`, the same lines. The tab is held from Add the file until the bucket has the file, again while missing parts are sent, and let go when it ends, fails or is stopped.
  - Its tests were seen failing first, and its browser test fails with the old page. Web only: no migration.
  - A known limit, in its `MODULE.md`: an upload that fails after its page is left says nothing.
- **#309** (5bed2f64), KS16 and KS17: community 0.4.4, comments 0.1.6. The kernel stays `0.1.0-dev.11`.
  - **KS16:** the client gives its own two problems a sentence (`kernel/web/src/api/problem.ts`), the sign-in pages' words, which `auth/words.ts` now reads from there. 20 reads in 6 modules could show an empty note. The owner chose "In the client" over a shared helper.
  - **KS17, VM Website's find in its measure:** that sentence took the place of six lines modules had of their own, such as "Your message didn't send. Try again in a moment.", which two boards draw. The owner's answer, given there: "Keep the old lines". Five in community (`web/failure.ts`) and one in comments show their own again; a refusal the site words still shows the site's.
  - VM Website measured both as right: 35 of 35 empty notes have words, 98 of 98 other shots are the same, and 48 of 48 cases of the six lines read word for word.

- **#313** (11f2d271), V8, the search box's hint, the owner's pick over my advice to leave it.
  - The hint in the kit's `SearchBox` goes from `color.text-subtle` to `color.text-muted`, the magnifier's colour (`kernel/web/src/ui/kit.css`). It shows on Media › Files and Video, Blog, a post's related posts, Music › Tracks and Orders.
  - My advice rested on a wrong reading: I said VM Website's Orders and People boards draw the dimmer grey. Only Orders does, set to match the kit on 2026-12-06; Media, Blog, Tracks, People and Activity draw the brighter one.
  - Its test was seen failing first, in both themes. No version, no contract change and no generated file.
  - VM Website measured it as right at 11f2d271: the hint is its boards' on Media, Blog and Tracks, and nothing else on 49 pages moves. Orders' board goes back to `#A3ACC4`, in VM Website's repo, on the owner's word.
  - **A community test that failed by chance** is fixed in it, test only: `boards.spec.ts`, "nothing moves when the page's line comes". It measured before the session, or what fills the site's header, had been drawn, so a late button could push the chat down 76 px. It now waits for every other request first. The page still does that when the session is slow: #260's choice, so a stalled session can't hide an open channel.

**The owner's picks:** "In the client" (KS16); "Yes please" to Downloads' warning, then "Land it"; "Keep the old lines" (KS17, by way of VM Website); "Brighten it" (V8). PY14 and PY15 went to the main lane (#310).

**IDs used:** none. Decisions 0109 and 0110 and section 7's four migrations are still free.

**For the main lane:**
- `CLAUDE.md`'s module table has #309's and #311's versions (ec7f9f05). #313 has none.
- `docs/progress.json` has all three since the main lane's close (#314): #309 and #313 in step 4, community; #311 in step 5.

**For VM Website, taking `main`:** #313, the kernel's `web/src/ui/kit.css`; it has #309 to #312.

**Left:**
- **Pillow 13.1:** 13.0.0 was still the newest on PyPI on 2026-12-26. It's planned for 2027-01-02, and the allowlist's entry ends 2027-01-15 (decision 0116).
- **`tabHold` is in three modules now,** and the kernel's `ui/unsaved.ts` asks the same way. One copy in the kit would step the build. cubic noted on #311 that Chrome and Edge before 119 (October 2023) may not ask, since none of the four sets `returnValue`; left, so that all four stay alike.
- **A 404 or 405 from the API itself** still has an empty `detail`. No page was seen to show one.
- The worktree `discography-single-from-file-2fee24` is clean, for the next side lane.

**Traps met:**
- The Downloads link is in the admin's menu only while Marketplace is open: a browser test starts at `/admin/shop/products`.
- A script whose last line searches logs for failures exits 1 when there are none, and the run is reported as failed. End it with `|| echo "none"`.
- The targeted set in seven parallel parts took 8 minutes. Half of `kernel/tests/contract` was the slowest part, at 7 min 43 s; the other half took 1 min 43 s.
- CI's Python job took 30 to 32 minutes. One `gh pr checks <n> --watch` in the background was enough to land each PR as it went green.

**Promotion candidates:**
1. "Before a shared client's words change, list the lines they'd replace and look for each on the boards", for `verify-real-pass`.
2. "Before advising from another project's boards, read each board's value; don't carry one board's to the rest", for `verify-real-pass`.
3. "A check script's last command is its exit code: a search that finds no failures exits 1", for `windows-shell-and-tool-traps`.
