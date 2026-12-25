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

*(To fill in.)*
