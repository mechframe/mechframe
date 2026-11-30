# Side lane (M17): the site's options (hook 12), then players the site names (P2)

Start this in a **worktree** under `.claude/worktrees/`, on its own branch from `main` ("Two lanes" in `CLAUDE.md`). Read this file from the main checkout's `C:\DEV\AI-DevKit\dev plans\`, since the worktree's copy may be older. Follow it from section 4.

## 1. Your lane

You're the side lane (the project is in `CLAUDE.md`).
- The main lane does comments 0.1.1, then the rest of `dev plans/contracts/video-and-players.md` (asks C, P1 and P2, approved 2026-11-29).
- You take its PR 3 and featured's half of P2.

## 2. Yours, and not yours

- **Yours:**
  - **The site's options** (§2 C, hook 12, decision 0082):
    - `SITE_OPTIONS` in a module's `__init__.py`;
    - `create_app(..., options=)` and the worker's `assemble(..., options=)`;
    - `kernel.site_options(module_id)`;
    - the template's `app/site/options.py`, with `OPTIONS = {}`.
  - **featured 0.2.0, players the site names** (§2 G):
    - `featured.public.Players` and `Player`, and `shows_on` (`featured_0002`, which adds that column alone);
    - "Shows on [where]." on Players, and the facts in a named player's settings;
    - no New player or Remove while the site names any.
  - The contract's "Changes after approval" records this split.
- **Not yours:**
  - comments, media, discography and the kit;
  - featured's picker uploads, kinds on items and `USES`: the main lane's featured 0.2.1, after yours;
  - `docs/HANDOFF.md`, `CLAUDE.md`'s state sections and the published ledger. Your PRs still run `python -m tools.progress`.
- **Shared kernel files:** PR 3 edits the kernel's `__init__.py`, `modules.py` and `app.py`, and SPEC 4, 6 and 7. Tell the main lane (the newest "AI DevKit Development" session in the main checkout) before you start.
- **Generated files:** after merging `main`, take main's copies and make them again (`docs/COMMANDS.md`).

## 3. State (verify it)

Checked 2026-11-29, about 12:45 Eastern (17:45 UTC):
- **`main`:** c3c49e9 (#178), then the main lane's handoff PR.
- **The main lane's #179** (hook 11's uses and uploads) touches `modules.py`, `app.py`, `refs.py` and `kernel/web/src/slots/types.ts`. Start once it's on `main`.
- **Built:** roster 0.1.0 (#177, your last job), featured 0.1.0, discography 0.1.5.
- **Progress:** Step 2b, this contract, is "next". Your PRs add their numbers to its `prs`.

## 4. The job, in order

1. **Branch from `main` once #179 is on it.**
2. **PR 3, hook 12** (skill `mechframe-hook-designer`).
   - **Tests first:**
     - the start refuses an id that isn't installed, a module that takes no options, and a value of the wrong type;
     - `load_module` finds `SITE_OPTIONS` (check it with a mutant);
     - the template's site passes `OPTIONS` to both the app and the worker.
   - **Records:** SPEC 4, 6, 7 (the hooks index's row 12) and the change log; decision 0082; `module-contract-lint`'s line; `docs/SKILL-BACKLOG.md`.
3. **featured 0.2.0** (contract §2 G and §3).
   - **Rows:**
     - Players' reads and saves make a named player's row with `INSERT … ON CONFLICT DO NOTHING`.
     - A live read of a named player with no row answers empty and writes nothing.
     - The refusals are 409 `featured.site_names_players` and `featured.site_named`.
   - **Draw it** to VM Website's `AdminPlayers.dc.html` (canvas 125: "Spotlight settings" and the page's "Shows on" lines), from `design\generators\build_players_admin.py`.
   - **The harness** names one player through `options`.
   - **Done when** VM Website's three players (`spotlight`, `releases`, `videos`) can be named in the site's code and exist on a fresh database with no seed.
   - Run `tests/` and `kernel/tests/contract/` before you push.
4. **Report** in each PR and in section 9.

## 5. Ask the owner, don't decide

- Anything the contract's §8 didn't settle.

## 6. Environment and traps

- **"Two lanes" in `CLAUDE.md`:** the worktree, its `node_modules` junction, one e2e run and one full suite at a time.
- **The Bash tool turns a doubled backslash into one inside heredocs.** Write patch scripts with the Write tool.
- **Review bots:** cubic is out of quota until 18 December; ask Codex again with `@codex review`. Push each branch once, then fixes batched.

## 7. IDs

- **Yours:** decisions 0082 and 0077 to 0079; migrations `featured_0002`, `kernel_0019`, `embeds_0001`.
- **The main lane's:** 0083 to 0089; `media_0002`, `discography_0003`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`.
- PR numbers come from GitHub just before each push.

## 9. Result

2026-11-29, side lane M17 (worktree `site-options-featured-players-b17bf6`; branches `feat/site-options` and `feat/featured-named-players`).

- **Hook 12, the site's options** (PR #183, decision 0082): a module's `__init__.py`'s `SITE_OPTIONS` names the type it takes; the site's new `backend/app/site/options.py` gives `OPTIONS` by module id to `create_app`, `create_worker`, the seed and the owner's link; `kernel.site_options(id)` reads it. The start refuses an id that isn't installed, a module that takes none, a value of another type, and a `SITE_OPTIONS` that isn't a type. The harness has `harness/options.py` for its own app, worker and seed; `build_test_app(options=)` names none unless a suite passes them. SPEC 4, 6 and 7 and the change log. Codex and CodeRabbit both caught the site's own test requiring empty `OPTIONS`; the check moved to `tests/test_site_template.py`.
- **featured 0.2.0, players the site names** (PR #186, migration `featured_0002`): `featured.public.Players` and `Player`; rows made at Players' first read with `INSERT ... ON CONFLICT DO NOTHING`, the code's `accepts`, `kinds` and `shows_on` brought at each read, the name and Dashboard mark the owner's; the live read of a named player with no row is empty and writes nothing; 409 `featured.site_names_players` and `featured.site_named`; "Shows on [where]." and the named settings drawn to VM Website's AdminPlayers board; the harness names its Spotlight. CodeRabbit found the admin reads that make the named rows were against SPEC 7's "Nothing changes state on GET": decision 0077 adds that one exception (idempotent, audited, nothing in the request deciding what's written), and New player now waits for Players' list.
- **Gates run here:** for #183, `tests/` and `kernel/tests/contract/` (712 passed), the template suite (22), `cli/tests` (205), mutants on discovery, install and each of the template's four processes. For featured, its backend (74), contract (11) and Vitest (23) suites, mutants on the insert, the live fallback and both refusals, ESLint, tsc, ruff, black and mypy; `tests/` and `kernel/tests/contract/` (713 passed). No e2e from this lane: featured's spec still makes its own players (the test app names none).
- **For the main lane:** decisions 0078 and 0079 went unused and are free again. featured is yours again for 0.2.1, from #186's head. `featured_0003` is still free for kinds on items. `site_options` is process-wide, as every `install` is: a suite that builds a second app with other options puts them back with `kernel.options.install({})` at its end, as `test_named_players_contract.py` does. VM Website names its three in `app/site/options.py` (featured's MODULE.md, "Install notes") once it takes #183 with `mechframe upgrade kernel`.
- **Candidates for `knowledge/`:**
  - A pytest fixture that cleans up rows the test's own session has locked must clean up through that session (roll back, delete, commit). A second session waits on the first's locks forever, since the test's session closes only after the fixture's teardown.
  - `kernel.audit` refuses a details key containing `code`, `token`, `secret` or `password` as one of its underscore-separated parts: `by_site_code` is refused, `named_by_site` is not.
  - A test whose mutant leaves a process serving (a worker's `serve`) hangs rather than fails. Stub the serve in the test, so a wrong start returns at once.
