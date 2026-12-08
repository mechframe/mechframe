# Next session, main lane (M5b): K2 step 9, outside sign-in

Written 2026-12-07 at M5a's close, from the verified state. Start in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of it is deployed. The first real site, Vibrant Mindz, is built in its own session (`C:\DEV\VM Website`): read it, never edit it.

## 2. Rules beyond the CLAUDE.md files

- **Auth is a seam:** build only what `dev plans/contracts/k2-oauth.md` (approved 2026-12-07) says; anything it doesn't cover goes under its "Changes after approval" and to the owner first.
- **No real provider in any suite:** the harness's `test` provider (`harness/oauth_fake.py`) with its own keys and JWKS. Never make a Google Cloud app, never type or ask for a client secret in chat: the owner saves keys in admin Settings.
- **Tests first:** the 11 OAuth contract cases lose `@not_built` one at a time, each seen failing; then `kernel/tests/test_oauth.py` (contract §7). Run skill `auth-threat-model-checklist` before the push, and `alembic-migration-safety` for the migration.
- **E2E** with `--workers=2`; tell the side lane before and after (one `mechframe_e2e`).
- **The freeze is the owner's word** (decision 0091 and SPEC's change log).

## 3. The state (verified at the close)

- **`main`:** the docs PR #234 on d639173 (#231, downloads 0.1.2) on f6e8411 (#232, decision 0093). The checkout is on `main`, clean.
- **Open PRs:** the side lane's #233 (community 0.2.0) if it hasn't landed: it's the side lane's to land.
- **Progress:** 85% (53 of 62). K2 step 9 is "Next".
- **Deployed:** nothing of MechFrame's. **Half-done:** nothing of the main lane's.

## 4. The job, in order

1. **K2 step 9's backend, one PR:** the files in contract §4, with Authlib added to `requirements.in` and compiled with hashes as `requirements.txt`'s header says (and `docs/TESTING.md`, `CLAUDE.md`'s Stack), migration `kernel_0018_oauth_state.py`, decision record 0095, and Authlib's calls through an httpx transport the tests replace, as payments' Stripe calls. The web's buttons and Connected accounts card wait for VM Website's boards: ask its newest "VM Website Dev" session (`ListAgents`) whether they're drawn; if so, the web goes in the same PR, else a second.
2. **Then ask the owner** about K2 step 11 (deletion with grace, data export, abuse protection, the remaining security mails; before the site's launch) and step 10's invites (timing open): a contract each, only on their word.

## 5. Ask the owner, don't decide

`docs/HANDOFF.md`'s open questions: the freeze, steps 10 and 11, the side lane's two kernel asks, a public `is_live`, two kernel contracts from #221, guest erasure, Stripe's test keys and webhook, the bucket's CORS, clean-up, wording. Every question gives each option's pros and cons (the owner, 2026-12-07).

## 6. Environment and traps

- **Commands:** `CLAUDE.md`, `docs/COMMANDS.md`. Another PR without leaving your branch: a scratch worktree plus a `node_modules` junction (`cmd /c rmdir` it first when removing).
- **Other projects' builds starve the e2e server** (start past 120 s): check CPU by process first.
- Edit `docs/progress.json` as text, never `json.dump`. `npm run api:check` fails locally on CRLF alone. mypy project-wide only.

## 7. IDs and evidence

- **Main lane:** decisions 0091 (the freeze's), 0095, 0096; migrations `kernel_0018`, `kernel_0021`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** `modules/community/`, not to be touched here; decisions 0079, 0092, 0097; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- Memory: `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\MEMORY.md`.

## 8. Promotion candidates

- Every question for the owner gives each option's pros and cons (the owner, 2026-12-07): for `knowledge/owner.md`.
- A site option that drops a module's slot entries where the kernel puts site and modules together, warning when the module draws none.
- Measure a heading's line against a probe of the same words in the same font when the harness lacks the board's font.
