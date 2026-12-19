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

**State, 2026-12-18, Eastern.** The owner picked the site template's CI as this lane's next job ("Site template's CI", 2026-12-17), then shop's reads ("Shop reads SP10–SP12", 2026-12-17) and SP13 ("SP13's stock hold", 2026-12-18). Landed, in order:

- **#268** (43f90030): the kit's notes (`.mf-toasts`, z-index 10 to 1000) open over a site's header. VM Website measured it clean at a39b9d6e and can drop its own rule (`site/frame.css`). No contract change: the kernel stays `0.1.0-dev.3`.
- **#269** (fa4ff726): a new site's CI starts its own Postgres (`backend/tests/ci_postgres.py`: Docker Hub, or else Docker's copy on Amazon), and its ESLint refuses a date in the visitor's order. With it:
  - `e2e.yml`'s site smoke starts its database with the template's script, so that copy is run for real. The fallback to Amazon has only ever run against a stand-in.
  - The date rule, in both configs, lets a count follow the browser (`harness/web/src/lint.test.ts` holds it).
  - Shop's contract tests find an order by its id: the orders search finds its number in an address or a title too, and that failed one CI run by chance.
- **#267**, community 0.4.1, section 4's faults 1 to 4, carries this Result. VM Website measured it clean at d927a3d9 (its `2026-12-17-premerge-265-267-268.md`) but for the initials' colour, the owner's pick. Found on the way and fixed there: an open thread's reply count didn't go up, and a message heard while a conversation was first being read was lost.
- **#273** (9f9310ee), shop 0.1.6, VM Website's SP10 to SP12 (`dev plans/contracts/shop-public-reads.md`): `shop.public.products()` lists live products for a site's own server copy and sitemap; `GET /api/shop/categories` and `useCategories()` give the categories that have one; a card gains `price_varies`, for "From", and `updated_at`. Nothing looks different.
- **#274** (66b173ff), shop 0.1.7 and payments 0.1.6, SP13 (`dev plans/contracts/shop-stock-hold.md`, the owner's two answers of 2026-12-18): a buyer who takes Stripe's Back link asks for the checkout to end (`payments.public.end`, `POST /api/shop/checkout/end`, `useBackFromCheckout()`), and the stock comes back once Stripe has ended the page. While Stripe refuses (paid meanwhile) or can't be reached, the order and its hold stay. The browser keeps the key either way, so the next checkout tries to end that one first, in a transaction of its own. A quote line's `held` says what other people's checkouts hold. Its review closed 23 threads (the contract's §8 lists what changed), each fix with a test seen failing first (§6). Nothing looks different.

**IDs used:** none. Decisions 0109 and 0110 and section 7's five migrations are free.

**For the main lane:** #267 to #269, #273 and #274 (community 0.4.1, shop 0.1.6 and 0.1.7, payments 0.1.6) aren't in `docs/progress.json`, `CLAUDE.md` or the ledger.

**For VM Website, taking shop 0.1.7:** its cart page calls `useBackFromCheckout()`. Where a line's `available` is 0 and its `held` above 0, so every one left is in someone else's checkout, the site draws the owner's words, "Someone is checking out the last one. If they don't buy it, it's back within half an hour.", rather than "Sold out".

**Left, each the owner's to pick:**

- **The held words** (CodeRabbit on #276): they promise half an hour, while a checkout holds for 31 minutes and the stock comes back only when Stripe's notice does; and they say "the last one" when other checkouts may hold more than one. Keep them, or reword.

- **Fault 5, "Community" at 390 px:** it needs 420 px (Machined Light's fallback) to 451 (Arial) and has 350. Wrapping it makes the page jump as a site's own font loads, so it wasn't small.
- **Section 5's two questions,** Roles' words on pins and shop's prices, put to the owner on 2026-12-17 and not answered.
- A note shown while one of the kit's modal dialogs is open sits behind it: the dialog is in the browser's top layer, which no z-index reaches.
- A message sent between a conversation's first read being answered and the socket joining can still be missed till the next read.
- A Fire count of ten or more is still one figure wider when it comes.

**Not explained:** community's "nothing moves when the page's line comes" failed once on the owner's PC (Machined Light, 560 px, a member): the harness's header took a second row after the first measure. It passed in 24 later tries, and delaying the session, the pages menu or the site's name didn't bring it back. Keep the trace if it returns.

**Traps met:**

- A browser test that compares whole pixels fails by 1 px in CI's font: allow a pixel.
- `gh pr create` can fail with GitHub's GraphQL error while its REST API works: `gh api repos/<repo>/pulls`.
- A PR that changes a workflow runs Python 3.13 in CI as well as 3.12.
- esquery's `:has(> A > B)` matches nothing, with no error: write `:has(> A:has(B))`, and test a lint rule on code it must refuse.
- A test that leans on what an earlier test left (here, a module's memory) passes in its file and fails alone: run each new test alone too (cubic on #274).
- See a regression test fail against the commit that had the bug, not against a later merge that had already fixed it.
- Stripe ends a session at its deadline before its notice arrives, and then refuses to expire it: read the session back before calling the refusal a failure.

**Promotion candidates:** the esquery trap and "run each new test alone", for `verify-real-pass`; and "make the suspected cause happen on purpose before naming it", for `DEBUG_PROTOCOL.md`: three plausible causes of the one unexplained failure were each ruled out that way.
