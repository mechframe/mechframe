# Side lane (M33): the small faults

Written 2026-12-17 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"); `discography-single-from-file-2fee24` is clean and can be used again, on a new branch from `main`. The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **Never touch the main lane's files:** `kernel/web/src/auth/`, the auth frame's styles, `kernel/web/src/slots/sidebar.ts`. In `kernel/web/src/ui/kit.css` yours is `.mf-toasts` only.
- **A fault's test is seen failing before its fix.**
- **What changes how a page looks lands only after VM Website measures it.** Ask once the bots' review is done, with the head and both widths.
- **A kernel contract change steps the dev build** (decision 0102; `0.1.0-dev.4` is next). These faults shouldn't need one. If one does, agree the number with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state (verified 2026-12-17)

- `main` was dbe37026 (#263), then the docs PR that carries this file. No other PR was open. Community is 0.4.0, the kernel `0.1.0-dev.3`.
- VM Website has deployed 020b457b. Check again: `gh pr list`, `git log --oneline -5 origin/main`.

## 4. The job: the owner's pick, 2026-12-17

**PR 1, community 0.4.1** (and reactions, if its row is where the third belongs):

1. **Messages doesn't stay at its newest** as the foot grows. `Conversation.tsx` follows on a new message only; a channel's `useStickToEnd` (`pages/Community.tsx`) also watches its size. Share that one, don't write a third.
2. **A reply heard while a thread is first being read is lost** till the thread is read again: `live.ts` puts it in the thread's query only when there's one already (`setQueryData<ThreadView>`, `now ? … : now`). A channel's page keeps what it hears meanwhile (`remember`).
3. **Reactions' counts come after their messages** and push the icons beside them (VM Website's CM38, a shift of 0.002 to 0.08; `2026-12-16-premerge-pins-261.md` in its `dev plans`). `ReactionParts` draws nothing till the row and its counts are in.
4. **Initials in Machined Light are short of contrast** (`.mf-community-initials`, the canvas colour on the accent).
5. **"Community" is wide at 390 px** in the fallback font. Last, and only if it's small.

**PR 2, the kernel's kit:** its notes (`.mf-toasts`, z-index 10) sit under a site's sticky header. VM Website already lifts its own to 70 (its 7ab0740, over a header at 50 and a dialog at 60): tell it when ours is in, so it can drop that.

**Then** ask the owner for the next job, each option with its pros and cons. Candidates:

- the site template's CI takes Postgres as a plain `services:` image, which Docker Hub's refusals stop, and its ESLint has no date rule (decision 0107);
- the two questions below.

## 5. Ask the owner, don't decide

- **Words:** `community.channel.manage`'s description on Roles doesn't mention pins.
- **Shop's prices** follow the reader's browser ("US$12.00" in a British one; `modules/shop/web/api.ts`). Dates are in US order everywhere.
- Any kernel contract, any wording, anything outward-facing.

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest, and end a background run in the tests' own exit code.
- A busy PC: Vitest with `--pool=threads`, and `--maxWorkers=1` for `dms.test.tsx`. Specs from a throwaway config in `test-results/e2e-config/`, two workers, never beside pytest.
- CI's font is wider than Geist: measure a head against its words, not a fixed height.
- A red "Initialize containers" is the image store, not the code. Nobody wakes you when CI passes.
- M32's other traps: `dev plans/done/2026-12-12-side-lane-m32-owner-picks.md`, Result.

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **The main lane's:** decisions 0091, 0103, 0104, 0111 to 0114; `kernel_0023`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used) and tell the main lane. Promotion candidates go there too.

## Result
