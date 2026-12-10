# Side lane (M27): community 0.2.1

Written 2026-12-07 by the main lane (M5a), from the verified state. You are the side lane (`CLAUDE.md`, "Two lanes"). The last side-lane prompt and its Result: `dev plans/2026-12-07-side-lane-account-pages-and-dms.md`.

- **Where:** a worktree under `.claude/worktrees/` (reuse one that's still there, detached), on a new branch from `main`, with the main checkout's `.venv` python and a `node_modules` junction (`cmd /c rmdir` it before `git worktree remove`).
- **The main lane** builds K2 step 9, outside sign-in (`dev plans/contracts/k2-oauth.md`), in the main checkout.
- **E2E** from the worktree with a throwaway config (`test-results/e2e-config/`, gitignored, `outputDir` in the scratchpad), deleted before lint. Tell the main lane before and after every run.

## The state (verified at M5a's close)

- **`main`:** the docs PR #234 on d639173 (#231, downloads 0.1.2) on f6e8411 (#232); your #233 (community 0.2.0) lands on green after merging `main`.
- **community** is at 0.2.0 once #233 lands (0.1.3 before); downloads 0.1.2 (#231) is in, and `modules/downloads/` is yours again.
- **#233 is in** (added by the side lane, in #233 itself; this line reaches `main` only with it): community 0.2.0 landed by fast-forward after merging #234, on the owner's "land when green" over VM Website's relayed hold, so VM Website measures it on `main`. Its Result is in `dev plans/2026-12-07-side-lane-account-pages-and-dms.md`; check `git log origin/main` for its head.

## The job

**community 0.2.1**, one PR:
1. **VM Website's measure of 0.2.0** (the 22 Messages states, Community's Person card and Unread messages, at 1440 and 390): its items come from VM Website's session (`ListAgents`, the newest "VM Website Dev"), each tested as `modules/community/tests/e2e/boards.spec.ts` measures. If none have come, ask it before building the rest.
2. **DM2:** an @mention in a channel message opens the member's card (the owner's answer, 2026-12-05). It needs each mention's account in the message's answer: write that under `dev plans/contracts/community-dms.md`'s "Changes after approval" first.
3. **CM3:** community's Artists as links to their pages, through hook 11's account pages (`kernel.refs.pages`, #229).

VM Website measures the PR before it lands, as with #231: send it the PR number and head at push, hold the landing for its word, then send it the sha.

## Files and IDs

- **Yours:** `modules/community/`, `modules/downloads/`; decisions 0079, 0092, 0097; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **The main lane's:** `kernel/backend/kernel/auth/`, `kernel/migrations/`, `harness/oauth_fake.py`, `harness/testing.py`, `kernel/web/src/auth/` and `account/`, SPEC 14, `requirements*`; `docs/HANDOFF.md`, `CLAUDE.md`'s state, the ledger. The kit and the rest of the kernel need the main lane's OK first, a kernel contract change the owner's.
- **Generated files:** take them from `main` and make them again after merging it, never by hand (`CLAUDE.md` lists them).

## Rules

- **The targeted set before a push:** the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes; reply on each thread and resolve it by its own id.
- **Landing:** merge `main`, run the targeted set, then one chain: fetch, the ancestor check, push to `main`, delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Questions for the owner** give each option's pros and cons (the owner, 2026-12-07).
- **Reporting:** in the PR and in a "Result" section you add here, never in `docs/HANDOFF.md`.

## Result

- **#233** had landed already (3953460, `main`'s head when this lane began).
- **community 0.2.1, #236** (branch `feat/community-021`): DM2, CM3 and VM Website's measure of 0.2.0, one PR.
  - **DM2:** an @mention in a channel message opens the member's card under the words, for a reader who may send a message. `MessageView.mentions` and the mention span's `data-account` are written under `dev plans/contracts/community-dms.md`'s "Changes after approval" first. The words are drawn as the page's own elements, not set as HTML.
  - **CM3:** a visitor's Artist names link their pages with no underline (0.2.0 had built the links, underlined).
  - **VM Website's measure** (VM Website Dev 45; its record is VM Website's `dev plans/2026-12-08-measure-community-020.md`): CM23 to CM26 and CM28 to CM35. CM28 hides who's online across a block, on the server and the page, its owner's answer, with a contract line. CM27 stays with the board (its owner's answer). VM Website's note on a feed keeping its scroll when the composer grows isn't built: a note, not a row.
  - **Checks:** each item seen failing first: two backend tests, two Vitest, and `boards.spec.ts`'s new Messages board check plus the @mention and Artist-link check, both themes at 1440 and 390; a mutant proved the card's place check bites. The targeted set green; community's e2e specs green, the main lane told before and after.
  - **The review (CodeRabbit):** a block or an unblock tells both sides' sockets to read the card again (`dm.card`); a thread root's mention opens the clicked copy's card alone; the inbox is one infinite query, so the socket's word reads every loaded page again, and More conversations waits for a read the socket began. Each seen failing first.
  - **Landed** on VM Website's word (Dev 45 measured d097c8a against canvas 160, everything closed, then re-measured 4f43291 after the review's first two fixes and 438ee4a after the third), after the main lane's #235, #237 and #238, merging `main` first. The rest is in `dev plans/2026-12-08-side-lane-m28-community-then-221.md`'s Result.
- **IDs used:** none (no decision or migration). Free still: decisions 0079, 0092 and 0097; migrations `community_0003`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **For the next side lane:** VM Website's feed-scroll note, if its owner wants it (a feed keeps its newest message in view as the composer grows, as the board's `column-reverse` feed does), in channels and conversations alike.
