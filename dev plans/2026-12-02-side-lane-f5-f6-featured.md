# Side lane (F5 and F6): featured's Players against VM Website's board

Start in a worktree of `C:\DEV\AI-DevKit` (under `.claude/worktrees/`), on its own branch from `main`. The project is in `CLAUDE.md` ("Two lanes"): you are the side lane; the main lane works in the main checkout. Tell it before and after every e2e run (one at a time: `harness.e2e` remakes `mechframe_e2e`).

## The job

VM Website measured featured 0.2.1's Players (Admin › Homepage › Players) against its board (`AdminPlayers.dc.html`) at 1440 and 390 and sent two items, with the owner's calls (their record: `C:\DEV\VM Website\dev plans\2026-12-02-board-calls.md`; never edit that folder):

- **F5, the YouTube mark's box.** A video row's mark (`.mf-featured-mark`, `components/PlacementRow.tsx`) draws 80 x 46: its 1 px border sits outside a 78 x 44 content-box, so the row is 71 px against the board's 69, and its words 2 px right. The board draws 78 x 44 with the border inside: make it `border-box`.
- **F6, corners and fill.** featured's covers, posters and the mark take `--mf-radius-md` (12 px); the board draws all three at 8 px: use `--mf-radius-sm`, which is 8 px in both themes (`--mf-radius-8` exists only in Vibrant Mindz, the board's theme, so it would be invalid under Machined Light). The mark's fill is the kit's well (`--mf-color-well`); the board's is night (#070A16, `--mf-color-palette-night`, a Vibrant Mindz token only): write `var(--mf-color-palette-night, var(--mf-color-well))`, so Machined Light keeps its well. The board's, all three.

One PR: featured 0.2.2 (patch), `modules/featured/CHANGELOG.md`, then the version bump's regenerated files (`tools.openapi`, `mechframe catalog` with `PYTHONPATH=cli`, `tools.host_variables`; take them from `main` after merging). **Tests first:** measure each in the e2e browser before changing CSS (`modules/featured/tests/e2e/boards.spec.ts` is the pattern: computed sizes and radii, the row's height; no Geist in the harness, so assert token values, not text positions), see them fail, fix, then mutate each fix once.

## Files

- **Yours:** `modules/featured/` (its web components and CSS, the boards spec, `module.json`, `CHANGELOG.md`) and the regenerated files above. **Not yours:** media, the kernel, SPEC, `docs/HANDOFF.md`, `CLAUDE.md`/`AGENTS.md`, the ledger.
- **IDs:** no decision or migration needed. (Yours if one is: decisions 0085, 0079.)

## Rules

- Suites: the changed module's tests, `tests/`, `kernel/tests/contract/`, lint, types, Vitest, featured's e2e specs locally; CI's full suite gates landing. PR number from GitHub just before the push; send it to VM Website's newest Dev session at the push and the landing.
- Landing is one chain: fetch, ancestor check, push to main, and only then delete the branches (never a `;` before the cleanup). Ask the main lane before landing if it is waiting on CI.
- Report in the PR and in a "Result" section here; the main lane writes the handoff.

## Result (side lane, 2026-12-02)

- **#208, featured 0.2.2** (branch `claude/featured-f5-f6-players-44be67`): F5 and F6 in `featured.css`. `.mf-featured-cover--none, .mf-featured-mark` are `border-box` and filled `var(--mf-color-palette-night, var(--mf-color-well))`; `.mf-featured-cover` and `.mf-featured-mark` take `--mf-radius-sm`. The empty picture shares the mark's rule and the board draws it the same (78 x 44, night, border inside), so it took both.
- **Tests first:** a second test in `modules/featured/tests/e2e/boards.spec.ts` (a video player stood in: a link, a poster, no poster, a cover), both themes at 1440 and 390. Before the fix it read VM Website's numbers (the mark 80 x 46 at 12 px, the row 71, the fill `rgb(4, 6, 13)`); after it, featured's 9 specs pass. Five mutants (no border-box, covers at md, the mark at md, night without its fallback, the well only), each caught.
- **Local:** featured's tests, `tests/` and `kernel/tests/contract/` (837 passed), Vitest (1438), ruff, black, mypy, ESLint, tsc. The regenerated files changed only the version; `api:check` differs from main on line endings alone.
- **For the main lane:** CLAUDE.md's module table still says featured 0.2.1; fold 0.2.2 in at the handoff once #208 lands.
