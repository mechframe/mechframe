# Side lane (M23): community 0.1.2, to VM Website's boards

Written 2026-12-04 by the main lane (M4w), after #214 landed. You are the side lane (`CLAUDE.md`, "Two lanes"). Start in a new worktree under `.claude/worktrees/` on a new branch from `main`, with the main checkout's `.venv` python and a `node_modules` junction. The main lane builds shop 0.1.0 in the main checkout. Tell it before and after every e2e run.

## The job, on the owner's word

VM Website's Dev 40 took community 0.1.0 at ab6eb63 and asked for its board patch on the owner's "Send it". VM Website calls it 0.1.1, but #217 took that number for a fix to a picked mention's caret (keep it), so this is **0.1.2**. Tell VM Website the number at the push. The owner keeps VM Website's stand-in at `/community` until this lands. Read VM Website's two records, and never edit that repo:

- **`C:\DEV\VM Website\dev plans\2026-12-04-take-community-010.md`:** what it measured at 1440 against canvas 149. CM1 to CM6 are the guest Community page: the heading and its buttons, the channels' marks, the people column, the #announcements line, a visitor's foot and the server copy's lead. CA1 to CA5 are AdminChannels: two columns with Edit as a standing card, the board's rows, View Community's icon, the settings' widths and the Badges chip, and no Direct messages, which is 0.2.0's. Its parity helper is `design/generators/parity/community.mjs` (`COMMUNITY=1`).
- **`C:\DEV\VM Website\dev plans\2026-12-04-community-boards.md`:** the signed-in states, the Community board's 23 states on canvas 149. The words CW1 to CW4 were confirmed by the owner on 2026-12-04; use them as drawn. The composer, picker, threads, typing, who's online, edit, delete and Report move from the kit's look to the boards. A thread opens in the people column's place, 380px wide, and takes the messages' place below 1100px. VM Website measures 390 and each state after this lands.

**Start from** 0.1.1's caret fix, community 0.1.0's Result section in `dev plans/2026-12-02-side-lane-community-build.md`, the contract's "Changes after approval" (`dev plans/contracts/community.md`) and `modules/community/MODULE.md`.

**Board checks** follow comments' `boards.spec.ts` pattern, in both themes at 1440 and 390, each seen failing first. Use measures relative to the font: the harness has no Geist. **One PR,** with a CHANGELOG entry and a `module.json` bump to 0.1.2. Send its number and head to VM Website's newest Dev session at the push, and the landing sha when it lands.

## Files and IDs

- **Yours:**
  - `modules/community/`, and community's rows in `SPEC.md`;
  - decisions 0079 and 0090, if the patch needs one;
  - migrations `community_0002` and `kernel_0020`.
- **The main lane's:**
  - `modules/payments`, `shop` and `downloads`;
  - `docs/HANDOFF.md`, `CLAUDE.md` and `AGENTS.md`, and the ledger;
  - decisions 0087 to 0089;
  - migrations `shop_0001`, `downloads_0001` and `kernel_0018`.
- **A kit change** (`kernel/web/src/ui/`) needs the main lane's OK first. Shop may touch the kit too.
- **Generated files** are taken from `main` and made again after merging it, never merged by hand. `CLAUDE.md` lists them.

## Open, not yours to decide

A public `is_live` for modules is a kernel contract change, and it's waiting on the owner (`docs/HANDOFF.md`). Leave community's socket check as it is.

## Rules

- **Pushing:** run the targeted set before the push, not the full suite: community's tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Get the PR number from GitHub just before pushing. Push once, then push review fixes batched: the review bots' quota is shared.
- **Landing:** one chain: fetch, the ancestor check, push to main, and only then delete the branches (`&&`, never `;`). Ask the main lane before landing if it's waiting on CI.
- **Reporting:** in the PR and in this file's "Result" section, which you add. The main lane writes the handoff.

## Result (2026-12-04, side lane, AI DevKit Development 72 WT)

- **PR #218**, branch `fix/community-0.1.2`, community 0.1.2: CM1 to CM6, CA1 to CA5 and the Community board's signed-in states with CW1 to CW4 as drawn. CHANGELOG and `MODULE.md` say what changed; the contract's "Changes after approval" has its line.
- **One shape change:** the overview (`GET /api/community`) gains `timed_out_until`, so CW3 shows the time-out's end in the composer's place; a send that meets a time-out begun meanwhile (`kernel.timed_out`) says the same. A time-out shows before an unconfirmed address. The server copy's description is the board's lead (CM6). The page runs full bleed.
- **Channels:** Edit channel is a card always shown beside the list, for the row chosen (the first at the start); New channel puts a blank one there and asks before a changed draft goes. Rows have a grip the arrow keys move (no Move or Edit buttons). Badges are chips with Add a role (not the owner's role, not one chosen).
- **Second accent:** `--mf-color-accent-2` isn't a kernel token, so the page falls back to the theme's link colour (Machined Light has none).
- **Checks:** `tests/e2e/boards.spec.ts`, 8 board checks (both themes, 1440 and 390), each seen failing first, then green with `community.spec.ts` (10 of 10); Vitest 59; community's backend, `tests/`, the contract suite (817 passed), ruff, black, mypy, lint and types clean. No ID claimed: no decision, no migration.
- **For the owner (not decided here):** CM3's Artists aren't links: there's no way yet to find a person's page from their account (roster's refs are by profile; hook 10 isn't built). "Only the collective posts here." and the Badges hint's "the Artists" are the board's Vibrant Mindz words, drawn as is in every theme.
- **For VM Website:** measure 0.1.2 at 390 and each signed-in state against canvas 149.
