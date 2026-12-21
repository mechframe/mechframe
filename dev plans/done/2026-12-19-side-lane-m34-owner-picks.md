# Side lane (M34): the owner's pick from M33's leftovers

Written 2026-12-19 by the main lane, from the verified state. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"); `discography-single-from-file-2fee24` was M33's and can be used again if `git status` is clean, on a new branch from `main`. The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **Never touch the main lane's files:** `kernel/backend/kernel/auth/`, `kernel/web/src/auth/`, `kernel/web/src/admin/SignInKeys.tsx` and `SettingsPage.tsx`, and `modules/roster/` (its invite button waits for the owner).
- **A fault's test is seen failing before its fix.**
- **What changes how a page looks lands only after VM Website measures it.** Ask once the bots' review is done, with the head and both widths.
- **A kernel contract change steps the dev build** (decision 0102; `0.1.0-dev.7` is next): agree the number with the main lane first.
- **One end-to-end run at a time:** tell the main lane before and after.

## 3. The state (verified 2026-12-19)

- `main` was 029a37dc (#277), then the docs PR that carries this file. No other PR was open. Kernel `0.1.0-dev.6`; community 0.4.1, shop 0.1.7, payments 0.1.6, campaigns 0.1.3.
- VM Website has deployed 071f9345, without #274 and #275. Check again: `gh pr list`, `git log --oneline -5 origin/main`.

## 4. The job: ask the owner first

Put these to the owner, each with its pros and cons and your pick, then build what they choose, one PR each:

1. **`request_news`'s race** (`modules/campaigns/backend/campaigns/service.py`): an address set aside while its sign-up is being written still gets a row. #272 fixed the same in `subscribe_proven` (the insert returns its id; set aside under the lock, the new row is deleted): follow it. Small, no look, no measure.
2. **A note behind a modal dialog:** the kit's dialogs sit in the browser's top layer, which no z-index reaches (`.mf-toasts`, `kernel/web/src/ui/`). It changes the kit, so VM Website measures it.
3. **A message missed** between a conversation's first read and the socket joining, till the next read (community).
4. **A Fire count of ten or more** comes one figure wider (reactions).
5. **"Community" at 390 px** (fault 5): it needs 420 to 451 px and has 350; wrapping it makes the page jump as a site's font loads. A design call.
6. **VM Website's CM39 and KS10**, only if it sends them as asks (its `docs/HANDOFF.md`, Dev 52).

## 5. Ask the owner, don't decide

- **Words:** `community.channel.manage`'s description on Roles doesn't mention pins.
- **Shop's prices** follow the reader's browser ("US$12.00" in a British one; `modules/shop/web/api.ts`). Dates are in US order everywhere.
- Any kernel contract, any wording, anything outward-facing.

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- `MECHFRAME_REQUIRE_DB=1` for every local pytest; end a background run in the tests' own exit code; never give pytest a computed path list that may be empty (it runs everything).
- A busy PC: Vitest with `--pool=threads`, `--maxWorkers=1` for `dms.test.tsx`. Specs from a throwaway config in `test-results/e2e-config/`, two workers, never beside pytest.
- Run each new test alone too, and see a regression test fail against the commit that had the bug.
- M33's other traps: `dev plans/done/2026-12-17-side-lane-m33-small-faults.md`, Result. Nobody wakes you when CI passes.

## 7. IDs

- **Yours:** decisions 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **The main lane's:** decisions 0091, 0112 to 0114; `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- PR numbers come from GitHub, read just before the push.

## 8. At the close

Fill in the Result below (what landed, the versions, what's left, IDs used) and tell the main lane. Promotion candidates go there too.

## Result

Written 2026-12-20 by the side lane ("AI DevKit Development 90 WT"), verified against GitHub.

**The owner's picks (2026-12-19):** build 1 to 4. For 5, a smaller heading where it doesn't fit. For CM39 and KS10, the × in code and the ring on the board, though see below. In section 5, prices in US format, and Roles' words naming the pins.

**Landed** (each a fast-forward, its branch deleted):
- #279: campaigns 0.1.4, `request_news`'s race, done as #272 did it (200713d4).
- #282: shop 0.1.8, prices in US format, `money()`'s `locale = "en-US"` (78ed0d7a).
- #281: community 0.4.2 (3e383bde). The server says `watching` once a watch is in place, and the page reads its messages again then (`readAllAgain` lets a first read on its way finish first). A replaced read reads no more pages and writes nothing, keeping track with `readTurn` rather than TanStack's signal. `community.channel.manage`'s words name the pins and no longer claim the settings.

**Open, waiting for VM Website's measure:**
- #283, the kit's notes over a modal dialog, head fac63011, all green. No kernel contract change. Each note has its own place, moved between the page's regions and the top dialog's in layout effects. The main lane carries the measure request: three checks at 1440 and 390 px, in both themes.
- #284, community 0.4.3: the Fire place two figures wide, and the heading's size `min(64px, (100vw - 40px) / 7.5)` below its room. "COMMUNITY" ran past the edge up to about 490 px in one fallback font, not just below 420 px. `boards.spec.ts`: 26 passed. It carries this Result.

**Not done:** CM39 and KS10, one item: the larger × in code and its ring on the board. VM Website's Dev 53 found its boards were the slip, and the owner had it redraw them, so nothing changes here and both are closed. KS11 (AdminAI's note edge, VM Website's find) is open and the owner's call.

**IDs used:** none. Decisions 0109 and 0110 and the migrations above are still free.

**Promotion candidates:**
1. TanStack Query 5: reading `context.signal` marks the whole query, not the read. A cancelled read's late look makes its successor cancel and roll back when the reader leaves. Count reads per query instead (`readTurn`).
2. TanStack Query 5: `invalidateQueries` on a query still fetching its first read folds into that read, whose answer may be from before. Wait on `query.promise`, then invalidate.
3. Moving React content into a modal dialog's top layer: a portal whose container changes is mounted again (timers, holds, element identity lost). Give each item a stable node, moved in layout effects; a layout cleanup runs before React removes the host node.
4. jsdom drops the focus from a moved or removed node with no blur, then fires one later when something else is focused. A "no blur" test must stop that later one too.
5. A flex item's box grows with its words, so measure a heading's overflow against its container's content box, not its own `clientWidth`.
