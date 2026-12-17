# Side lane (M32): the owner picks the next job

Written 2026-12-12 at the side lane's M31 close. Check section 3 first. **Start it in a worktree** under `.claude/worktrees/` (`CLAUDE.md`, "Two lanes"). The main lane runs beside you in the main checkout.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **One PR at a time:** merge `main`, run the targeted set, push once, land by fast-forward once "CI result" and "End to end (Playwright, Chromium)" are green and no bot finding is open, delete the branch, tell the main lane. Don't wait for a rate-limited CodeRabbit.
- **Never touch** `docs/HANDOFF.md`, `CLAUDE.md`'s "Current state" or "Last Completed Task", `docs/progress.json` or the ledger. Report in your PR and in this file's Result.
- **A kernel contract change steps the kernel's dev build** (decision 0102), with rows in `tests/test_kernel_requires.py`. Agree the number with the main lane first.
- **A module never names a kernel table** (decision 0105): `kernel.people`, or another public part. `tests/test_private_tables.py` fails it.
- **One end-to-end run at a time:** ask the main lane before, tell it after.

## 3. The state: check it, don't trust it

- **Account reads** (decision 0105): #252 is on `main` at f9f97f3c, and #254 at f70924be (landed 2026-12-12, 20:12 UTC). Both branches are deleted.
- **The main lane's #253** (invites, decision 0099) is on `main` at f56da782, and the kernel is `0.1.0-dev.3`. The next change to its contract takes dev.4.
- **No other PR was open** at this close but this file's own.
- **Check it:** `gh pr list --state all --limit 5`, and `git log --oneline -5 origin/main`.
- **The worktree** `discography-single-from-file-2fee24` was this lane's. Reuse it on a new branch from `main`.

## 4. The job, in order

1. **Finish any landing** section 3 finds.
2. **Ask the owner for the next job,** with each option's pros and cons. Nothing is approved yet. Candidates, the side lane's pick first:
   - **Shaky end-to-end tests:** 8 of community's 18 specs timed out in a busy parallel run (2026-12-12). `modules/community/tests/e2e/boards.spec.ts` also reads a style once, straight after a hover, at two places (1002 and 1112), and the first missed once in twelve local runs, at 390px in machined-light. Wait for the style (`expect.poll` or `toHaveCSS`), confirm the timeouts are load, then fix or quarantine. Test work only.
   - **A gap in community** (its `MODULE.md`, Known limits): unread counts in channels, or pins. It needs a contract and VM Website's boards.
   - **The wording items** in `docs/HANDOFF.md`'s open questions. Small; they need the owner's words.
3. **Write its contract first** if it touches a seam, for the owner's approval.

## 5. Ask the owner, don't decide

Any kernel contract, any wording, and anything outward-facing.

## 6. Environment and traps

- The worktree uses the main checkout's `.venv` python and a junction to its `node_modules`; `cmd /c rmdir` the junction before `git worktree remove`.
- **`MECHFRAME_REQUIRE_DB=1`** for every local pytest: without it a busy PC skips the database tests and still exits 0.
- Run a worktree's specs with a throwaway config in `test-results/e2e-config/`, two workers, its `outputDir` in the scratchpad; build first, delete the config before lint. Never beside a pytest run: the PC overloads.
- `npm.cmd run api:types` rewrites every module's `schema.ts` with other line endings: stage only those whose content changed.
- Auto-fix wakes a session for failures and comments, not for green. Stay on the PR's branch while one is open.

## 7. IDs

- **Side lane:** has decisions 0106 to 0110; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`. Tell the main lane before using a kernel migration.
- **Main lane:** has decisions 0091, 0103, 0104 and 0111 to 0114, and holds `kernel_0023` for step 9's web.

## 8. Promotion candidates (the owner approves)

- A skipped test exits 0: require the database in local runs, and read the skipped count.
- A style read once after a hover is a race: hover again inside `toPass`. Late answers move the page from under the pointer, so polling the style alone never sees it (corrected 2026-12-16).

## Result

**Closed 2026-12-17.** The owner gets both lanes' next prompts from the main lane's agent, so this lane wrote none: what they need is here.

The owner took all three of section 4's candidates, in order ("Let's do them all but do them in order", 2026-12-12), and pinned messages after them ("yes to Messages", 2026-12-14).

- **#257** (f2f385cd): community's browser tests hold on a busy PC.
- **#259** (48e39469): community 0.3.0, unread counts and the "New" line (decision 0106, `community_0003`).
- **#260** (a80ffd8e): community 0.3.1 and others, words that fit any site, and US dates (decision 0107). It changes SPEC section 8 and its change log.
- **#261** (f596ae62): community 0.4.0, pinned messages (decision 0108, `community_0004`), measured clean by VM Website at 273d483f. With it:
  - a channel no longer stops short of its newest message as the bar under it grows (there since #260);
  - the kernel's kit: a failure's note alone sits 16 px from the top, not 24. No contract change, so the kernel stays `0.1.0-dev.3`;
  - CI starts its database with `python -m tools.ci_postgres`, from Docker Hub or else Docker's copy on Amazon. Docker Hub refused GitHub's machines for over half an hour on 2026-12-16.
- **#262** (020b457b): portfolio 0.1.3, VM Website's PF1 to PF3, measured clean at that head.

**State, read 2026-12-17, 8:29 AM Eastern:** `main` was at 020b457b, this file's own docs PR after it. No other PR was open, and no branch of this lane's is left. VM Website has both commits to take (f596ae62, 020b457b) and nothing of its is waiting here.

**For the main lane:**

- **Not in `docs/progress.json`, `CLAUDE.md` or the ledger yet:** #257 and #259 to #262, decisions 0106 to 0108, and these versions: community 0.4.0, portfolio 0.1.3, blog 0.1.12, media 0.2.8, pages 0.1.3, campaigns 0.1.2, social 0.1.2. The kernel is still `0.1.0-dev.3`.
- **IDs this lane has left:** decisions 0109 and 0110; migrations `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`. It used 0106 to 0108, `community_0003` and `community_0004`, so `community_0005` is the next there and nobody's yet.
- **The two jobs put to the owner** at this close, not answered yet: the sign-in pages (your `2026-12-12-next-session-m5f-signin-pages.md`, this lane's pick), or a batch of the faults below. They share no file but the kernel's kit, if the notes' z-index is taken.
- **Also asked and not answered** (2026-12-16): whether to try one MechFrame job in a cloud session, for its tests' sake. A cloud session has only what's in the repo, so it would need the rules from `C:\DEV` written there first.
- **PF4**, VM Website's request (2026-12-14): the kernel's `ADMIN_SECTIONS` could order Marketplace's and Collective's pages, as it does Community's and Content's. Without it they come in module order (Downloads, Payments, Products, Orders; Portfolio, Members). The boards have Products, Orders, Downloads, Payments; and Members, Portfolio. The site sets it through `mountApp({ adminSections })`, so nothing waits on it.
- The site template's CI still takes Postgres as a plain `services:` image, which Docker Hub's refusals stop, and its `eslint.config.js` has no date rule.

**Seen and left alone,** each the owner's to pick. The faults a member would notice, first:

- A conversation in Messages doesn't follow its end as its foot grows, as a channel now does (`useStickToEnd` in `pages/Community.tsx`; `Conversation.tsx` has its own, simpler, way).
- A reply heard while a thread is first being read is dropped till the thread is read again.
- Reactions' counts come after their messages and push the icons beside them (VM Website's CM38, a shift of 0.002 to 0.08).
- The kit's notes (`.mf-toasts`, z-index 10) sit under a site's own sticky header.
- Initials in Machined Light are short of contrast, and "Community" is wide at 390 px in the fallback font.

Words and choices:

- Roles' words for `community.channel.manage` don't mention pins.
- Shop's prices follow the reader's browser ("US$12.00" in a British one).

**Traps met:**

- On a busy PC Vitest's fork workers don't start: `--pool=threads`, and `--maxWorkers=1` for `dms.test.tsx`.
- CI's font is wider than Geist: a board test that measures a head against a fixed height fails there when its words wrap. Measure it against its words.
- A red "Initialize containers" is the image store, not the code: read the job's log before touching anything.
- A list that covers the page must take what's under it out of the keyboard's way too (`inert`).
