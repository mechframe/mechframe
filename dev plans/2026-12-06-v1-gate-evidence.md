# The v1.0 gate: the evidence (2026-12-06)

The gate (SPEC 19, decision 0005): SPEC freezes as v1.0 once blog, chat (community) and payments are extracted against it and pass the quality gate (SPEC 16, decision 0015), the fixes folded back. Checked on `main` at `37f05f8` (#223's docs on `d363cd6`, the last code: #224), on the owner's machine against the local Postgres 16, at about 5:50 PM Eastern (22:50 UTC); CI's numbers are from the last full runs on that code, `d363cd6`. Session M4z, the main lane.

**Result: not yet.** Every row passes when measured but two, both among the gaps below: community's Public pages (no JSON-LD) and payments' Docs (no "Source and license"). VM Website runs all three modules exact to their boards. But SPEC 16 asks that a module pass every row **in CI**, and two rows aren't checked there: CI's coverage leaves the modules out, and nothing checks `MODULE.md`'s sections. Five smaller gaps follow (below). None is a change to the spec: each brings the repo up to it. Freezing is the owner's call once they're closed.

## The runs

| Check | Result |
| --- | --- |
| CI on `d363cd6` (#224's PR, run 47668830887) | Python 3.12 and 3.13: **4,700 passed, 5 skipped, 19 xfailed**; coverage **97.56 %** of 15,356 statements, but of the kernel, harness, tools and CLI only (`pyproject.toml`'s `[tool.coverage.run] source`). Web: Vitest **1,581 passed** in 94 files, lines **88.36 %**; lint, typecheck, `api:check`, build; gitleaks, pip-audit ("No known vulnerabilities found") and `tools.npm_audit` clean |
| E2E on `d363cd6` (run 47668830929, Linux) | Playwright **207 passed** in 6.3 min. Main's own pushes since were docs only, so their runs skipped Playwright |
| The three modules' own Python tests, local, with coverage of their backends | **239 passed** in 3 min 34 s (`MECHFRAME_REQUIRE_DB=1`, none skipped). Lines: **blog 96.85 %** (1,107 of 1,143), **community 93.47 %** (1,590 of 1,701), **payments 94.02 %** (833 of 886); with branches 95.48, 91.10 and 92.51 % |
| Their Vitest, local, with coverage of their web | 5 files, **132 passed**. Lines: blog's web 92.94 % (its pages 84.04 %), community's 87.76 %, payments' 80.83 % |
| `module-contract-lint`, local | `tools.validate_schemas`: 30 files, 0 problems; ruff and Black clean on all three; mypy strict, project-wide, 374 files, no issues |
| VM Website's take and measures | It runs blog 0.1.10, community 0.1.3 and payments 0.1.4. Community 0.1.3 (Dev 42, `de40d57`, deployed 2026-12-06): exact against canvas 154 at 1440 and 390, signed out, signed in and AdminChannels, but CA5 (0.2.0's) and sub-pixel ends. AdminPayments against canvas 148 (Dev 41, #217): PY10 to PY13 closed |

The 5 CI skips are the live R2 tests (no buckets yet). The 19 strict expected failures are K2's steps 9 to 11, OAuth, invites and API keys, abuse protection, deletion and export, built when the site needs them (decision 0029).

## The rows (SPEC 16)

| Row | blog 0.1.10 | community 0.1.3 | payments 0.1.4 |
| --- | --- | --- | --- |
| Backend tests | **pass:** 96.85 %; signed out 401 and a member 403 on every admin route (`test_blog_contract.py`'s and `test_covers_contract.py`'s parametrized lists) | **pass, a gap:** 93.47 %; signed out 401 on every route that isn't public; a member's 403 asserted on `GET /admin/channels` only, not on the five admin writes | **pass, a gap:** 94.02 %; 401 and 403 on the page, the keys and the check; `PUT /admin/payments/settings` not asserted |
| Contract tests | **pass:** two files, HTTP only, no import of `blog` | **pass:** two files, the socket's included | **pass:** one file; webhooks signed through `harness/stripe_fake.py` |
| Migrations | **pass:** `tests/test_migrations.py`: up, down, up on an empty database and with a row in every table; each revision down and back; models match | same | same |
| Front end | **pass:** 3 files, 42 tests; its 4 pages and 3 widgets rendered | **pass:** 72 tests; its 2 pages and 3 widgets (Composer, Message, Report) rendered | **pass:** 12 tests; its one page |
| End to end | **pass:** `blog.spec.ts`: the board, the editor, the blog and a post, in both themes; the cover drawn | **pass:** `community.spec.ts`, three browsers, live; `boards.spec.ts` at 1440 and 390 | **pass:** `payments.spec.ts`: the page and its dialog, connected and not |
| Types and lint | **pass** | **pass** | **pass** |
| Accessibility | **pass:** axe, nothing serious or critical, on all 4 pages in both themes | **pass, a gap:** a channel and Channels in both themes; `/community` itself (no channel named) is drawn by `boards.spec.ts` but never put to axe | **pass:** the page and the dialog in both themes |
| Public pages | **pass:** the server copy's tests; the crawler's copy matches the page in e2e; JSON-LD `Blog` and `BlogPosting`; title, description, canonical | **fail:** title, description, one `h1` and canonical (the kernel's head), the server copy tested (`test_crawlers_read_channels_and_cards_and_no_members_words`), but **no JSON-LD** on `/community` or a channel | not applicable: no public page of its own |
| Security | **pass:** auth not touched; gitleaks, pip-audit, npm audit clean | same | same, and the keys need a recent sign-in (`auth.step_up_required`) |
| Tokens | **pass:** ESLint's colour rule; no literal in `web/` | **pass** | **pass** |
| Docs | **pass by hand:** `module.json` validates; `MODULE.md` has all 8 sections | **pass by hand:** all 8 | **fail:** `MODULE.md` has no "Source and license" |

## What's missing

**Two rows aren't checked in CI**, for every module, not only these three:

1. **Coverage of the modules.** CI's `--cov-fail-under=85` measures `kernel/backend/kernel`, `harness`, `tools` and `cli/mechframe`; no module's backend is in `source`. The three pass when measured (above), but nothing would stop one falling under 85 %.
2. **`MODULE.md`'s sections.** SPEC 16's Docs row names `mechframe check`; neither it nor `tools.validate_schemas` reads `MODULE.md` (K5's evidence named this gap for the first module). Four modules miss sections now: payments, shop and downloads "Source and license"; social five of eight.

**Five smaller gaps:**

3. community's pages carry no JSON-LD (the Public pages row).
4. community: a member's 403 on each admin write, not only the list.
5. community: axe on `/community`'s first view.
6. payments: 401 and 403 on `PUT /admin/payments/settings`.
7. payments' `MODULE.md`: "Source and license" (part of 2).

## Who closes what

| Gap | Lane | Where |
| --- | --- | --- |
| 1, 2, 6, 7; social's and shop's sections | main | One PR (`fix/v1-gate-checks`): the modules' backends in coverage (`pyproject.toml`), each held to 85 % by `tools.module_coverage` in CI; the sections checked by `tools.validate_schemas`; payments 0.1.5, shop 0.1.2 and social 0.1.1. VM Website's take of shop 0.1.1 becomes 0.1.3 |
| downloads' "Source and license" | side | downloads 0.1.1 (#225, 6899d1b), landed |
| 3, 4, 5 | side | community's files are the side lane's: folded into 0.2.0 with direct messages, or a 0.1.4 first (below) |

The check in 2 fails CI until every module has its sections, so the PR lands after downloads 0.1.1. Locally, under the PR's coverage settings, the three modules' own tests measure blog 96.85 %, community 93.47 % and payments 94.02 % of their backends' lines, and `tools.module_coverage` passes them; CI's run measures every module.

## For the owner

- **The freeze**, once the gaps are closed and CI is green on them: blog, community and payments move from `experimental` to `stable`, a decision record (0091, the main lane's, kept for it) and SPEC's change-log line "v1.0". Only on your word.
- **The 19 auth contract tests for K2's steps 9 to 11** stay strict expected failures at v1.0 (decision 0029)? SPEC 16 asks for 14.13's tests only where auth is touched, and none of the three touches it.
- **A Stripe test order on staging** isn't a SPEC 16 row: the webhooks are proven against the fake. Is it wanted before the freeze (test keys and the webhook endpoint, both yours)?
- **Community's three gaps: wait for 0.2.0, or a 0.1.4 first?** The side lane folds them into 0.2.0 with direct messages unless you want the freeze not to wait for DMs.
- **`mechframe check` and `MODULE.md`.** SPEC 16's Docs row names `mechframe check`, but section 12's list of what check reports doesn't include it, so this PR checks the repo's modules in CI (`tools.validate_schemas`) and leaves check alone. Should check also name a copied `MODULE.md` missing a section, reported like an edit, not failing the site? That's a line in section 12 and a decision record (0093; 0091 is the freeze's), on your word.

### The owner's answers (2026-12-07, session M5a)

- **K2's 19 auth contract tests** stay strict expected failures at v1.0 ("Stay xfail at v1.0"): SPEC 16 asks for 14.13's tests only where auth is touched. Step 9's contract is approved (`dev plans/contracts/k2-oauth.md`).
- **A Stripe test-mode order on staging** comes before the site's launch, not the freeze: payments' own "Run a test order" step.
- **Community's three gaps** go in community 0.2.0 with direct messages (the side lane's #233), not a 0.1.4 first.
- **The Docs row** is reworded to name CI's `tools.validate_schemas` (decision 0094); `mechframe check` stays as it is.
- **The freeze** (decision 0091) is still on the owner's word, once #233 is in and CI is green on it.

### Since then (2026-12-26, session M5j)

- **#233 is in** and CI is green on `main` (11f2d271): the freeze waits only for the owner's word.
- **The order on staging:** still to do. The owner connected Stripe on 2026-12-26 and has placed no order yet (the owner, 2026-12-27). The site's key is a live one, so it will be a real order, not the test-mode one asked for above. The launch uses another Stripe account, which needs the same check again.

## Run again (2026-12-27, session M5k)

**Result: every row passes, in CI.** The owner said "Yes, freeze now" on it (decision 0091).

Read from CI's own full runs on `11f2d271` (#313), `main`'s last code: `deb50ccc`, today's `main`, adds documents only. Nothing was run again locally. The versions then: blog 0.1.12, community 0.4.4, payments 0.1.7. The freeze's PR changes only their status and version.

| Check | Result |
| --- | --- |
| CI (run 51917083504, the push to `main`) | Python 3.12 and 3.13: **5,464 passed, 6 skipped, 3 xfailed**; coverage 95.77 %, the modules' backends included. Web: Vitest **2,021 passed** in 108 files, lines 90.37 %. Ruff, Black, mypy strict (388 files), ESLint, tsc, the build and gitleaks clean; `tools.validate_schemas` 50 files, 0 problems |
| pip-audit | Clean but for Pillow's CVE-2026-137940, allowed until 2027-01-15 (decision 0116) |
| E2E on the PR's head, the same commit (run 51913014577) | Playwright **316 passed**, 1 skipped (`auth-boards.spec.ts`'s SI22 at 390, the kernel's) |
| Each module's backend (`tools.module_coverage`; the floor is 85 %) | **blog 97.53 %** (1,107 of 1,135), **community 95.61 %** (2,504 of 2,619; 95.57 % on 3.13), **payments 95.15 %** (882 of 927) |
| Each module's web, lines | blog 92.94 %, its components 96.18 % and its pages 84.04 %; community 91.9 % and its pages 91.72 %; payments 87.5 %, its one page 80.83 %. SPEC 16 sets no floor per module here: its bar is a component test for every page and widget |

The 6 skips are the live R2 tests. The 3 expected failures are K2's API keys, down from 19: sign-in with outside accounts, invites, deletion and export are built.

**The seven gaps of 2026-12-06:**

| Gap | Now |
| --- | --- |
| 1. Coverage of the modules | In CI since #227: `tools.module_coverage` holds each to 85 % |
| 2. `MODULE.md`'s sections | In CI since #227: `tools.validate_schemas`; the three have all eight |
| 3. community's JSON-LD | `test_crawlers_read_json_ld_on_the_page_and_each_open_channel` (#233) |
| 4. A member's 403 on each admin write | `test_a_member_is_refused_every_admin_write`, the five of them |
| 5. axe on `/community`'s first view | `dms.spec.ts`, a visitor's and a member's, in both themes |
| 6. 401 and 403 on `PUT /admin/payments/settings` | `test_only_the_owner_reaches_payments`, all five admin routes |
| 7. payments' "Source and license" | There since 0.1.5 |

**What's new since then, against the rows:**

- **community 0.2.0 to 0.4.4** (direct messages, unread counts, pins): 16 more routes. Each new part has contract tests over HTTP; the migrations `community_0002` to `0004` go up, down and up, empty and seeded, each revision on its own too; Messages, a conversation, Pins and the member's card are drawn by component tests; and `/community/messages` and a conversation are in Playwright, with axe in both themes.
- **blog 0.1.11 and 0.1.12:** accounts read through `kernel.people`, and US dates. No route is new.
- **payments 0.1.5 to 0.1.7:** `payments.public.end`, and Connect Stripe's refund check. No route is new, and every Stripe call is against the harness's fake.
- **No contract test imports its module** (searched).

**Not a row, and still unproven:** no real order or refund has been placed on staging (the owner, 2026-12-27). It comes before the site's launch.
