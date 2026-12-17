# Main lane (M5f): the sign-in pages to their boards, then Google sign-in's web

Written 2026-12-12 at M5e's close, brought up to date 2026-12-17. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-17-side-lane-m33-small-faults.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Contract first** for anything that changes a seam (a route's body, `defineSite`, a table), its choices put to the owner, each option with its pros and cons.
- **Auth work starts from the contract tests** (SPEC 14.13) and takes the `auth-threat-model-checklist` skill.
- **A PR drawn to VM Website's boards lands only after VM Website measures it.** Send it the number and head once the bots' review is done, and ask for both widths.
- **A change to the kernel's contract steps the dev build** (decision 0102): `0.1.0-dev.4` is next, with a row in `tests/test_kernel_requires.py`'s `ADDED` when modules may call what it adds.
- **The side lane** has `modules/community/`, `modules/reactions/` and `kit.css`'s `.mf-toasts`.

## 3. The state (verified 2026-12-17)

- **`main`:** dbe37026 (#263), then the docs PR that carries this file. Kernel `0.1.0-dev.3`. v1.0 is at 88% (55 of 62). No other PR open, nothing half-done.
- **Deployed:** nothing of ours. VM Website has `main` at 020b457b, all but social, and waits for the sign-in pages.

## 4. The job, in order

1. **The sign-in pages' look,** a PR of its own: SI1 to SI11 and SI21 in `C:\DEV\VM Website\dev plans\2026-12-12-ask-signin-invites.md`, part 2. It covers the whole auth frame, the invite's page too. First, because step 9's button sits on these pages, so they're measured once.
   - SI2 is a slip: the page is 80 px in at 1440, not 40. Which values become every site's default is ours: say which in the PR.
   - **SI5's room is for a link that stands alone:** "Sign out of it first" (`Landings.tsx`, Auth's screen 18) shares `mf-text-link` but sits in its sentence, and `inline-block` with padding drops its line off the board.
   - **With it, PF4:** `ADMIN_SECTIONS` (`kernel/web/src/slots/sidebar.ts`) gives Marketplace's pages in the boards' order (Products, Orders, Downloads, Payments) and Collective's (Members, Portfolio), as it does Content's.
2. **At the same time, one contract** for what goes past today's seams, as a docs PR for the owner:
   - a site's own mark, art, words and footer on the sign-in pages (SI12 to SI15), beside `accountPages` in `defineSite`;
   - a Name and a news box on Create an account (SI16, SI17), past `{email, password}`: the answer stays the same for an address that has an account, and never renames it;
   - KS1 and KS2 (below), as changes to `dev plans/contracts/k2-oauth.md`.
3. **K2 step 9's web:** Continue with Google and the Connected accounts card, to `C:\DEV\VM Website\dev plans\2026-12-12-k2-signin-boards.md` (boards `design/site/Auth.dc.html` and `Account.dc.html` there). The backend is in (#235). Its asks: KS3 (on to `/account` after `?link=google`), KS4 (a toast), KS5 (no Connect before the email is confirmed), KS8 (Google's own G).
4. **Then** Google on staging with the owner's keys, and roster's "Invite an artist" opening `/admin/people/invites?role=…`.

## 5. Ask the owner, don't decide

- **KS1:** Google on `/sign-up` too. The approved contract names the sign-in page only; VM Website relays it as the owner's pick.
- **KS2:** a page instead of raw JSON when a browser meets a refusal at `/oauth/{provider}/start` or `/callback`. It changes the backend, and the contract suite holds the 400.
- **Leaning `CLAUDE.md`:** it's about 170 lines, over the workspace's 150.
- `docs/HANDOFF.md`'s open questions. The freeze (decision 0091) is on the owner's word.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes has the traps.
- Run pytest in the background with `code=$?; echo "exit $code"; exit $code`, and check a new list with `--collect-only -q`: one wrong path runs no tests, and the task still says it completed. Set `MECHFRAME_REQUIRE_DB=1`.
- Nobody wakes you when CI passes: about 35 minutes for a full run. Ask the owner to say "land".

## 7. IDs

- **Main lane:** decisions 0091 (the freeze's), 0103, 0104, 0111 to 0114; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decisions 0109 and 0110; its migrations are in its prompt.
- Next PR number: GitHub's highest plus one, read just before the push.

## 8. Promotion candidates (the owner approves)

- A background test run must end in the tests' own exit code (`windows-shell-and-tool-traps` or `verify-real-pass`).
- Lock order: take the row others read first (the role) before the rows it changes (the accounts), or two writers deadlock (a Postgres lesson).
- M32's, in its Result's file, section 8.
