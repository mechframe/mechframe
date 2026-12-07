# Side lane (M25): downloads 0.1.1, then community 0.2.0, direct messages

Written 2026-12-05 by the main lane (M4y), after shop 0.1.1 (#222) and community 0.1.3 (#224, d363cd6) landed. You are the side lane (`CLAUDE.md`, "Two lanes").

- **Where:** a new worktree under `.claude/worktrees/`, with the main checkout's `.venv` python and a `node_modules` junction (`cmd /c rmdir` it before `git worktree remove`). Each job starts its own branch from `main`.
- **The main lane** takes VM Website's checks of shop 0.1.1 (as shop 0.1.2) and writes the v1.0 gate's evidence, in the main checkout.
- **E2E** runs your branch's code from the worktree: the repo's config ignores `.claude/`, so write a throwaway config inside it (`test-results/e2e-config/playwright.<id>.config.ts`, gitignored: `testDir` and `webServer.cwd` the worktree, `outputDir` the scratchpad, port 8781, the python path with forward slashes) and delete it before lint. Playwright empties its output folder before a run, so an `outputDir` in `test-results/` deletes the config. Tell the main lane before and after every run.

## The jobs, in order

1. **Done:** community 0.1.3 (#224, d363cd6), its number and sha sent to VM Website.
2. **downloads 0.1.1: fill the slot `shop.order.actions`** with `ResendLinks` (props `{orderId, number, status, delivers}`; `kernel/web/src/slots/types.ts`, decision 0089). shop's order panel draws it on a paid order with nothing to ship (`modules/shop/web/components/OrderPanel.tsx`, read only). Vitest through `OrderActionParts`; an e2e of Resend download links on Orders, `modules/downloads/tests/e2e/order-actions.spec.ts`, modeled on shop's `shop.spec.ts`. It pays through the Stripe fake, so it runs after payments': add that file to `MARKETPLACE` in `playwright.config.ts` (that line is yours) and run `--project=marketplace`. `downloads.spec.ts` stays in `chromium`.
3. **community 0.2.0, direct messages,** to its approved contract, `dev plans/contracts/community-dms.md` (built on `community.md`; decision 0085). Read its "Changes after approval" if any, then the plan it names, now `dev plans/done/2026-12-02-side-lane-m20-community-contract.md`. Tests first: the contract suite over HTTP, a real race where the contract has one, Vitest and e2e in both themes with axe.
   - **The boards are drawn:** `C:\DEV\VM Website\dev plans\2026-12-04-dm-boards.md` (read only) records `Messages.dc.html` (22 states) and `Community.dc.html`'s ways in (the Messages button and its unread mark; a member's card), with the owner's words (DW1 to DW12) and calls (DM1: an Artist's card links their roster page; DM2: an @mention opens the card). Canvas: https://claude.ai/artifact/W7EZQumtcK36K3xczG8mNH.
   - **Open design calls, asked before building** (each may change a seam, so the owner's): an inbox-wide `unread` kept live by `dm.new`/`dm.read`; DM1's member-page lookup, through roster's `public` or a hook; the Online list carrying accounts, not names alone.

## Files and IDs

- **Yours:** `modules/community/`, `modules/downloads/`; decisions 0090 and 0092 (and 0079); migrations `community_0002` and `community_0003`, `downloads_0002`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **The main lane's:** `modules/shop`, `modules/payments`; `docs/HANDOFF.md`, `CLAUDE.md`, `AGENTS.md` and the ledger; decisions 0091 and 0093; migrations `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`.
- **The kit and the kernel** (`kernel/`) need the main lane's OK first, and a kernel contract change the owner's. Your two kernel asks (`auth.user.verified` with the address; a listener's oldest queued job) are in the handoff's open questions.
- **Generated files:** take them from `main` and make them again after merging it, never by hand. `CLAUDE.md` lists them.

## Rules

- **The targeted set before a push:** the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes; reply on each thread and resolve it by its own id.
- **Landing:** merge `main` into the branch, run the targeted set, then one chain: fetch, the ancestor check, push to `main`, then delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Reporting:** in each PR and in a "Result" section you add here, never in `docs/HANDOFF.md`.

## Result

- **downloads 0.1.1 (#225, M25):** `ResendLinks` fills `shop.order.actions` for `downloads.access.manage` (the part takes the kernel's `OrderActionPartProps`); Vitest through `OrderActionParts` (seen failing first; a mutant without the permission caught); `order-actions.spec.ts` in the `marketplace` project, both themes with axe, 2 passed locally. MODULE.md gains "Source and license" (the main lane's ask, SPEC 17's eighth), so its gate check lands after this.
- **For community 0.2.0, from the main lane's gate evidence (2026-12-06):** JSON-LD on community's public pages (SPEC 16's Public pages row); a member's 403 on all five admin writes, not only `GET /admin/channels`; axe on `/community`'s first view (no channel); and `tests/backend/test_live.py::test_who_is_online_goes_out_when_it_changes_and_expires`, which failed once under heavy CPU (the Online member gone after `later.by(seconds=76)`, line 632).
