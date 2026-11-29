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

(The side lane writes this.)
