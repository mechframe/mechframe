# Side lane (M23): community 0.1.1, to VM Website's signed-in boards

Written 2026-12-04 by the main lane (M4w), after #214 landed. You are the side lane (`CLAUDE.md`, "Two lanes"). Start in a new worktree under `.claude/worktrees/` on a new branch from `main`, with the main checkout's `.venv` python and a `node_modules` junction. The main lane builds shop 0.1.0 in the main checkout. Tell it before and after every e2e run.

## First, ask the owner

VM Website's notes say the owner decides the take of community 0.1.0 now that #214 has landed. Before you build, ask the owner whether to build 0.1.1 now or to wait for VM Website's take of 0.1.0. Build only on their yes.

## The job

Community 0.1.1 is a patch to VM Website's boards of the signed-in screens. VM Website's Dev 40 drew them on 2026-12-04: canvas 149, the Community board's 23 states and AdminChannels. Read its record, `C:\DEV\VM Website\dev plans\2026-12-04-community-boards.md`, but never edit that repo.

- **The words, CW1 to CW4,** were confirmed by the owner on 2026-12-04: Too long, a visitor's thread foot, Timed out, and Locked while signed out. Use them as drawn.
- **The look:** the composer, picker, threads, typing, who's online, edit, delete and Report move from the kit's look to the boards. A thread opens in the people column's place, 380px wide, and takes the messages' place below 1100px. The record lists the rest.
- **What you start from:** community 0.1.0's Result section in `dev plans/2026-12-02-side-lane-community-build.md`, the contract's "Changes after approval" (`dev plans/contracts/community.md`) and `modules/community/MODULE.md`.
- **Board checks** follow comments' `boards.spec.ts` pattern, in both themes at 1440 and 390, each seen failing first. Use measures relative to the font: the harness has no Geist.
- **One PR,** with a CHANGELOG entry and a `module.json` bump to 0.1.1. Then send the PR's number and head to VM Website's newest Dev session, and the landing sha when it lands.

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
