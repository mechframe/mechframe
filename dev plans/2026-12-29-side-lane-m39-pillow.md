# Side lane (M39): Pillow 13.1, then the owner's pick

Written 2026-12-29 by the main lane, from the side lane's report. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"): `discography-single-from-file-2fee24` can be used again once #320 has landed and it's clean (`git fetch`, then `git switch -c <branch> origin/main` in it).

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **The main lane owns `modules/licensing/`** (0.1.1, its staff pages). ReportLab, its PDF maker, needs Pillow: after a Pillow change, run `modules/licensing/tests` too.
- **Staging's Stripe takes real money:** never place an order or a refund there, and never open the shop.
- A fault's test is seen failing before its fix. What changes how a page looks, or its words, lands only after VM Website measures it.
- A kernel contract change steps the build (`0.1.0-dev.12` is next): agree it with the main lane first.
- One end-to-end run at a time: tell the main lane before and after, and before you land.

## 3. The state (2026-12-29, about noon Eastern: check it first)

- `main` is 13bfc460 (#318). Open: #319 (the main lane's licensing and the handoff) and **#320** (yours: payments 0.1.10, branch `fix/roles-order-words`, f7f1fa54), measured right by VM Website and waiting for CI and reviews.
- M38's Result is in `dev plans/2026-12-26-side-lane-m38-live-words-pillow.md` once #320 is in.

## 4. The job, in order, one PR each

1. **Land #320** if it's still open, by fast-forward on green CI with no thread open. If #319 landed first, merge `main` and make `catalog.json` and `docs/HOST-VARIABLES.md` again. Then move M38's file to `dev plans/done/`, in your next PR.
2. **Pillow 13.1, once it's out** (planned for 2027-01-02; 13.0.0 was the newest on 2026-12-29): raise the floor in `requirements.in`, compile the pins again, and remove CVE-2026-137940 from `tools/pip_audit_allow.json` (decision 0116). **The entry ends 2027-01-15, and CI fails on every PR after that:** if 13.1 is late, ask the owner before then.
3. **Then the owner's pick,** each with pros and cons and yours: one copy of `tabHold` in the kit; an answer for a 404 or 405 from the API itself; the discography web test that failed once beside other suites ("asks before the tab closes between two songs…", cause not proven); anything VM Website sends.

## 5. Ask the owner, don't decide

- Any kernel contract, any wording, anything outward-facing (a public GitHub reply included, unless Auto-fix is on for that PR), and anything from after v1.0.

## 6. Environment and traps

- M38's sections 6 and Result hold the worktree, Vitest and browser-test set-up, and the `--check` list after merging `main`: read them there.
- Batch review fixes: each push starts CI and the bots again.

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. **The main lane's:** in its prompt. PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used, up to five promotion candidates) and tell the main lane.

## Result

(to write)
