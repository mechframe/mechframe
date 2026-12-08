# Side lane (M26): account pages, then community 0.2.0, direct messages

Written 2026-12-07 by the main lane (M4z), after #227 (the gate's CI checks), shop 0.1.3 (#228) and your account pages (#229) landed. You are the side lane (`CLAUDE.md`, "Two lanes"). The last side-lane prompt and its Result: `dev plans/2026-12-05-side-lane-community-dms.md`.

- **Where:** a worktree under `.claude/worktrees/` (the one M25 made, if it's still there), with the main checkout's `.venv` python and a `node_modules` junction (`cmd /c rmdir` it before `git worktree remove`). Each job starts its own branch from `main`.
- **The main lane** builds downloads 0.1.2 (VM Website's board check of 0.1.1, DA1 to DA9), puts the v1.0 gate's questions to the owner, then K2's steps 9 to 11, in the main checkout.
- **E2E** from the worktree with a throwaway config (`test-results/e2e-config/`, gitignored, `outputDir` in the scratchpad), deleted before lint. Tell the main lane before and after every run.

## The jobs, in order

1. **Account pages, hook 11's third part** (DM1: an Artist's card links their roster page), to `dev plans/contracts/account-pages.md` (approved as written by the owner, 2026-12-07): `refs.py`'s `PAGES`, a `refs.Pages` answering `pages(db, account ids) → {account: Ref}`, read through `kernel.refs.pages(db, ids)`, with roster 0.1.4 filling it. Decision 0090. **Done: #229 landed (d9ef5fa) on 2026-12-07. Start at 2.** The main lane OK'd these files (2026-12-07): `kernel/backend/kernel/refs.py` and `modules.py`, `kernel/tests/test_refs.py`, `modules/_template`'s `refs.py` docstring and `MODULE.md`, `modules/roster` (0.1.4), SPEC 6 and 7 with a change-log line, `skills/module-contract-lint`.
2. **community 0.2.0, direct messages,** to its approved contract `dev plans/contracts/community-dms.md`, and the boards in `C:\DEV\VM Website\dev plans\2026-12-04-dm-boards.md` (read only). With it, the v1.0 gate's three community gaps (`dev plans/2026-12-06-v1-gate-evidence.md`): JSON-LD on community's public pages, a member's 403 on all five admin writes, axe on `/community`'s first view. If the owner wants the freeze before DMs, those three go first as 0.1.4.

## Since #227, CI checks every module for

- **`MODULE.md`'s eight `## ` headings** (`tools.validate_schemas`, `MODULE_DOC_SECTIONS`): What it does; Use when / avoid when; What it adds; Settings and env vars; Install notes; Extension points; Known limits; Source and license. Fences are read as CommonMark reads them. A doc-only PR runs the Python job.
- **Each module's backend at 85 % of its lines** (`tools.module_coverage` on CI's `coverage.json`); a backend file no test imports counts at 0 %. On #227's run community is at 94.12 % and roster at 98.18 %.

## Files and IDs

- **Yours:** `modules/community/` and the account-pages files above; decisions 0090 and 0092 (and 0079); migrations `community_0002` and `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **The main lane's:** `modules/shop`, `modules/payments`, and `modules/downloads/` until downloads 0.1.2 lands (you agreed, 2026-12-07; it comes back to you after), `tools/validate_schemas.py`, `tools/module_coverage.py`; `docs/HANDOFF.md`, `CLAUDE.md`, `AGENTS.md` and the ledger; decisions 0091 (the freeze's record) and 0093; migrations `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`, and `downloads_0002` with downloads.
- **The kit and the rest of the kernel** need the main lane's OK first, and a kernel contract change the owner's. Your two kernel asks (`auth.user.verified` with the address; a listener's oldest queued job) are in the handoff's open questions.
- **Generated files:** take them from `main` and make them again after merging it, never by hand. `CLAUDE.md` lists them.

## Rules

- **The targeted set before a push:** the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. Read the PR number from GitHub just before pushing.
- **Pushes:** push once, then batch the review fixes; reply on each thread and resolve it by its own id.
- **Landing:** merge `main` into the branch, run the targeted set, then one chain: fetch, the ancestor check, push to `main`, then delete the branches (`&&`). Ask the main lane first if it's waiting on CI.
- **Reporting:** in each PR and in a "Result" section you add here, never in `docs/HANDOFF.md`.

## Result

- **Job 1:** account pages landed in #229 (d9ef5fa), with roster 0.1.4 (decision 0090).
- **Job 2: community 0.2.0, #233** (branch `feat/community-dms`), pushed 2026-12-07. Direct messages to `dev plans/contracts/community-dms.md` (the as-built details under its "Changes after approval"), the web to VM Website's Messages board and Community's ways in, and the gate's three community rows: JSON-LD on `/community` and each open channel; a member's 403 on all five admin writes (contract suite); axe on `/community`'s first view, a visitor's and a member's, both themes (`tests/e2e/dms.spec.ts`).
  - **Fixed on the way:** the gate's flaky presence test (a mark moving `seen_at` back, and the test's names sorting past the list's 50), and a message's words set again on every draw. Each fix's test was seen failing first.
  - **Changed answers VM Website takes with it:** `Author.page`, `Online.people` in place of `names`, the overview's `direct_messages`, `GET /blocks` as `{items}`.
  - **Not built:** DM2, an @mention in a channel message opening the member's card. It needs each mention's account in the message's answer: proposed as community 0.2.1.
  - **Checks:** the targeted set locally (community 241 with the contract and migration suites, `tests/`, `kernel/tests/contract/`; ruff, black, mypy; Vitest 1,604; typecheck, lint); community's e2e specs green in both themes, the main lane told before and after. Codex's two findings on it are fixed (285a6ff: read marks against `shown_at`; earlier pages in the cache). **On hold:** the owner's "Hold it; next session", relayed by VM Website Dev 44 on 2026-12-07. VM Website measures it against the Messages and Community boards at 1440 and 390 first, in its next session, then sends what it finds and the word to land. Landing then: merge `main` (the main lane's #231 and #232 may be in), remake `catalog.json` and `docs/HOST-VARIABLES.md`, the targeted set, one chain.
- **Migrations used:** `community_0002`. Free still: `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`; decisions 0079 and 0092 unused.
