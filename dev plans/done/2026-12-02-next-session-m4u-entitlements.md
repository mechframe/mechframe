# Next session, main lane (M4u): what VM Website sends, then hook 9 (entitlements) toward step 5

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`; MechFrame is a library of website modules an agent copies into a site, and nothing of it is deployed yet.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run. **Never switch the main checkout's branch for anyone else's work**; fix a PR from its own branch only with a clean tree (a switch carried uncommitted work along and nothing broke, but a running e2e could have).
- **Yours:** media, featured, comments, the kit, the e2e harness, the kernel apart from what the side lane names. **The side lane's:** community's contract (M20, in its worktree, no PR yet; its prompt `dev plans/2026-12-02-side-lane-m20-community-contract.md` stands). Tell it before you edit the kernel's `__init__.py`, `modules.py`, `app.py`, the module schema, or SPEC 4 and 6 to 8.
- **VM Website:** send its newest Dev session (Dev 36, or later) each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.
- **Don't poll CI yourself** (the app's rule): Auto-fix wakes you on failures and comments, not on success. When the last job runs, give the owner the finish time in Eastern and ask for "land it". (This session waited with a background `gh run list` loop twice; that's the thing not to do.)

## 3. State (verify it)

Checked 2026-12-02, about 13:00 Eastern (18:00 UTC):
- **`main`:** 894fa5e (#197), then this handoff's docs PR (`docs/m4t-handoff`): land it first if it's open, by CI result alone.
- **Open:** nothing of the main lane's. **Worktrees:** the side lane's `roster-contract-owner-a7eeaa` (branch `claude/community-contract-owner-5461fa`), and three old ones the owner may remove (section 5).
- **Versions:** media 0.2.2, featured 0.2.1, discography 0.1.8, comments 0.1.3, roster 0.1.3, blog 0.1.10, reactions 0.2.1.
- **Step 2b** has every PR in (#178, #179, #183, #186, #187, #188, #192, #196, #197). Left: the owner's CORS and a staging upload (contract §7 Live) and VM Website's measures. Progress 83% (52 of 62).

## 4. The job, in order

1. **Land the handoff PR**, then republish the ledger (`dev plans/progress-ledger/README.md`).
2. **Ask what VM Website's Dev 36 found** in #196, #197 and the Players and Media states (`SendMessage` to its session, or read its newest `dev plans\*take*` file in `C:\DEV\VM Website`): fix what's ours, one PR, tests first.
3. **Ask the owner which is next** (all three are theirs): (a) **hook 9, entitlements** (skill `mechframe-hook-designer`; push plan "Later": it lands just before step 5), then step 5's contract (payments, shop, downloads), which I recommend while the owner reads community's contract; (b) build **community** once the owner approves its contract; (c) something from VM Website.
4. Whatever is chosen: **contract first** (`_templates/feature-CONTRACT.md`, decision 0008) for the owner, then PRs, each `module-contract-lint`ed, tests first.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare (decision 0080) before the first real upload, and a ~400 MB staging upload.
- Removing the worktrees `discography-0-1-0`, `discography-single-from-file-2fee24` and `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first).
- Whether other modules' dates follow TimeAgo's US order; which of 4.3's jobs is next.

## 6. Environment and traps

- **Suites (the owner, 2026-11-30 and 12-01):** no full local suite before a push. Changed modules' tests, `tests/` and `kernel/tests/contract/` (about 18 minutes), lint, types, Vitest; locally only the changed modules' e2e specs (`npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`). CI's full suite gates landing.
- **The e2e server has a bucket now** (moto behind the site's own address, `harness.e2e`'s `BucketDoor`): the kernel's CSP allows connect, images and media only from an https origin or the page's own. Helpers `recordWebm`, `drawPng`, `silentWav` are in `kernel/tests/e2e/support.ts`. Media keeps one image for the same bytes: a spec needs bytes of its own.
- **Lint and a11y:** destructure a hook's controls (`react-hooks/refs` reads `controls.videoRef` as a ref read in render). A button's accessible name must hold its visible words in their order, with the space a flex column doesn't draw (`{" "}`).
- **Tools:** the Bash tool turns `\\` into `\` in heredocs (a regex in a template literal lost its backslashes): use the Write or Edit tool. moto answers an anonymous HEAD 403 where GET works. A version bump: bump, then `tools.openapi`, `mechframe catalog` (`PYTHONPATH=cli`), `tools.host_variables`.

## 7. IDs

- **Yours:** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane's:** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`. PR numbers from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A CSP that allows only https or same-origin means a plain-http test bucket must be reached at the site's own address.
- A real-browser spec finds names Vitest can't (`label-content-name-mismatch`): run axe where a list's buttons are on screen.
- A content-deduplicating store makes "upload and look for my file name" collide: give each test bytes of its own, from enough randomness.

## 9. Result

2026-12-02, M4u (the main lane): the owner picked hook 9, entitlements.

- **#200, hook 9** (dec50f2): the contract approved as recommended, then built with tests first and 26 mutants; CodeRabbit's four findings fixed in the same PR, Codex clear. SPEC 5, 6, 7 and 14.8; decision 0052's item 12.
- **Carried over:** VM Website's Dev 36 sent its measures of media's Video tab as the session closed (V1 Replace for a video, V2 a 2 px gap, V3 a 1 px text shift): the next prompt's second job.
- Suites: no full local suite, per the owner. Targeted: 953 Python tests, 1417 Vitest. CI took about 20 minutes (Python job 19:32, e2e 6:17).
