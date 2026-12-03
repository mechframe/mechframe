# Side lane (M21): community 0.1.0, the channels

Start in a worktree of `C:\DEV\AI-DevKit` (under `.claude/worktrees/`), on its own branch from `main`. The project is in `CLAUDE.md` ("Two lanes"): you are the side lane; the main lane is building payments, then shop and downloads, in the main checkout. Tell it before and after every e2e run (one at a time: `harness.e2e` remakes `mechframe_e2e`).

## The job

Build community 0.1.0 to `dev plans/contracts/community.md` (decision 0085, approved 2026-12-02, each question answered; read §8 and "Changes after approval" first). What it waited on: hook 9 (#200), the kernel's Moderation queue (#202, #204, #205), both on `main`, and VM Website's drawings.

1. **First, the drawings.** The owner's §8, 10 answer: VM Website draws the new screens first (threads, who's online, typing, the mention picker, editing) and confirms the words of the rest. At M4v's close none were in `C:\DEV\VM Website\dev plans\` (read it, never edit it). Ask VM Website's newest Dev session where they stand.
2. **The backend doesn't wait:** models and migration `community_0001`, the routes, `live.py` (a socket fanned out by Postgres `LISTEN`/`NOTIFY`), `text.py`, `announce.py`, the moderation hooks and the kernel's `moderation.FILTER_REASONS` change (the main lane's OK is in §2), refs, server copy, events, privacy and seed. Contract and service tests first, a mutant check.
3. **The web** follows the boards that exist (Community, AdminChannels, AdminModeration). If the new screens aren't drawn when the backend is done, ask the owner: build them to the contract's words now and match the boards in a patch, or wait.
4. One PR, community 0.1.0, `module-contract-lint`ed; SPEC's rows (2's Realtime, 6's moderation line, the change log) and decision 0085's record with it.

## Files

- **Yours:** `modules/community/`, the kernel's `moderation.py` (`FILTER_REASONS` only), SPEC's rows above, `docs/decisions/0085-community.md`, and the regenerated files.
- **Not yours:** `modules/payments`, `shop`, `downloads`, `harness/stripe_fake.py`, `harness/e2e.py` (the main lane adds the fake Stripe page there: if the socket needs the e2e server changed, tell the main lane first), `requirements*.in`/`.txt` (`uvicorn[standard]` already brings websockets; ask before adding any package), `docs/HANDOFF.md`, `CLAUDE.md`/`AGENTS.md`, the ledger.
- **Generated files** are taken from `main` and made again after merging it, never merged by hand (`CLAUDE.md`, "Two lanes"); `docs/progress.json` too.
- **IDs:** decisions 0085 (this one) and 0079; migrations `community_0001`, `discography_0004`, `embeds_0001`, `kernel_0020`. The main lane has 0086 to 0089 and `payments_0001`, `shop_0001`, `downloads_0001`, `kernel_0018`.

## Rules

- Suites: the changed module's tests, `tests/`, `kernel/tests/contract/`, lint, types, Vitest, community's e2e specs locally with `--workers=2`; CI's full suite and e2e gate landing. The PR number comes from GitHub just before the push; send it to VM Website's newest Dev session at the push and the landing.
- Landing is one chain: fetch, ancestor check, push to main, and only then delete the branches. Ask the main lane before landing if it is waiting on CI.
- Report in the PR and in a "Result" section here; the main lane writes the handoff.
- Traps: `CLAUDE.md`'s Gotchas, the memory notes (`C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\MEMORY.md`), and "Race tests that really race" for the slow mode and the 15-minute edit window.
