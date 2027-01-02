# Skill backlog

The owner's rule (2026-11-12): keep a running list of skill ideas and build them all together at the end, unless one is needed to keep the project moving. Add every new idea here as it comes up, with the date and whether it blocks anything.

## Built

Account copies are saved by the owner from the review cards Claude proposes; `skills/` holds the MechFrame-specific ones in the repo too.

| Skill | Built | Where |
| --- | --- | --- |
| `mechframe-module-extractor` | 2026-11-12 | `skills/` and the owner's account |
| `mechframe-site-picker` | 2026-11-12 | `skills/` and the owner's account |
| `beat-license-generator` | 2026-11-12 | `skills/` and the owner's account |
| `printful-v2-adapter` | 2026-11-12 | `skills/` and the owner's account |
| `alembic-multi-module-migrations` | 2026-11-12 | `skills/` and the owner's account |
| `module-contract-lint` | 2026-11-12 | `skills/` and the owner's account; absorbs `fastapi-route-audit` |
| `server-copy-for-crawlers` | 2026-11-12 | The owner's account |
| `auth-threat-model-checklist` | 2026-11-12 | The owner's account |
| `spec-to-kickoff` | 2026-11-12 | The owner's account |
| `supabase-rls-to-fastapi` | 2026-11-12 | The owner's account |
| `doc-and-repo-spec-sync` | 2026-11-12 | The owner's account |
| `pytest-throwaway-postgres` | 2026-11-12 | The owner's account |
| `conditional-settings-saves` | 2026-11-12 | The owner's account |
| `path-filtered-ci` | 2026-11-12 | The owner's account |
| `remote-device-git-sync` | 2026-11-12 | The owner's account |
| `mechframe-hook-designer` | 2026-11-13 | `skills/` and the owner's account |

**Updated 2026-11-12:** the account copy of `mechframe-module-extractor` now uses `backend/<id_>/` (the id with hyphens turned into underscores) and decision 0009's fixed names.

**To carry into the account copy at the next batch (2026-11-13):** `mechframe-module-extractor` no longer names the retired Spec doc (decision 0017); `skills/` already has the change. When the roadmap hooks land, `module-contract-lint` and `mechframe-module-extractor` gain a row or step for each (`mechframe-hook-designer` step 4), and their account copies need the same edits. Landed so far: content lifecycle (#97), taxonomy (#98), search index (#99), seed data (#102), bot check (#103), consent categories (#107), export and erase (#109) and dashboard cards (#110): `module-contract-lint`'s section 8 rows, the extractor's step 7 bullet, and `mechframe-hook-designer`'s batch table. Recovery (decision 0126, hook 13) and mail watch (decision 0128, hook 14) add a row and a sentence each to the first two.

**Item references (hook 11, #153, decision 0072):** only `module-contract-lint`'s hooks section has it so far (CubicDev on #153). `mechframe-module-extractor`'s step for filling `refs.py` and `mechframe-hook-designer`'s batch table wait for the next skill batch, with the account copies of all three.

**Hook 11's uses and uploads (decision 0081):** `module-contract-lint`'s item-references line now covers `refs.py`'s `USES` and the web's `refs.upload`. Its account copy needs the same edit at the next batch, with the extractor's step for `refs.py`.

**Hook 12, the site's options (decision 0082):** `module-contract-lint`'s hooks section has its line. Its account copy needs the same edit at the next batch, with `mechframe-hook-designer`'s batch table (hook 12's row) and its note that `load_module` is where modules are found now (the harness's `discover` calls it), and `mechframe-module-extractor`'s step for a choice the site's code makes.

**Hook 9, entitlements (decision 0052, #200):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it, and `mechframe-hook-designer`'s batch table has hook 9's row. Their account copies need the same edits at the next batch, and the backlog's `entitlements-gating` skill pairs with it (a source that grants by role, purchase, tier or invite, and a lock that checks once).

**Hook 11's account pages (decision 0090):** `module-contract-lint`'s item-references line covers `refs.py`'s `PAGES`. Its account copy needs the same edit at the next batch, with `mechframe-module-extractor`'s step for `refs.py` (a module with a page per person gives `PAGES`).

**Hook 16, proof of a sale (decision 0153):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 16's row).

**Hook 17, where an old address went (decision 0154):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 17's row).

**Hook 19, a file a module makes (decision 0161):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 19's row).

**Hook 18, a rehearsal (decision 0165):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 18's row).

**Hook 20, an error in a visitor's browser (decision 0166):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 20's row).

**Hook 21, people in a test copy (decision 0168):** `module-contract-lint`'s hooks section and `mechframe-module-extractor`'s step have it. Their account copies need the same edits at the next batch, with `mechframe-hook-designer`'s batch table (hook 21's row).

## Waiting to be built

| Skill | What it would do | Raised | Blocks anything? |
| --- | --- | --- | --- |
| `mechframe-auth-contract-tests` | Turns SPEC.md 14.13 into a ready pytest and httpx suite any site can run | 2026-11-12 | No. Waits until K2 makes the suite in `kernel/tests/contract/` pass, so the skill packages tested code |
| `contract-test-mutant-check` | Proves a test suite can fail: plants one mutant per rule (a dropped index, a removed check, a skipped guard), runs the suite against each, and lists the mutants nothing caught. The audit did this by hand for the migration snapshot (11 of 11 unseen) and the contract suite | 2026-11-12 | No |
| `fastapi-route-introspection` | Walks a FastAPI 0.16x app's routes through `iter_route_contexts`, full paths and templates included, for audits, rate-limit keys and access logs; covers the traps (included routers kept whole, mounts, websockets) | 2026-11-12 | No |
| `bundled-data-licence-audit` | Checks each bundled third-party dataset's own terms against NOTICE (a collection's licence isn't its files'), pins the source commit and blob ids, and makes the rebuild byte-for-byte reproducible | 2026-11-12 | No |
| `review-bot-triage` | Reads the review bots' comments on merged PRs (Codex, CodeRabbit), reproduces each claim with a failing test, and turns the real ones into follow-up PRs. Four of four were real in this audit | 2026-11-12 | No |
| `postgres-catalog-snapshot` | A pg_catalog snapshot (columns, indexes, constraints, types, functions, sequences, triggers, rows) for migration round trips, with its mutant controls | 2026-11-12 | No. Could fold into `alembic-multi-module-migrations` |
| `repo-hygiene-sweep` | One pass over a GitHub repo's housekeeping, asking before each outward step: rewrite only the commits stamped with the wrong author address (a bounded `filter-branch` range, trees checked identical, gitleaks on the new history) before any ruleset exists; delete merged branches; pin actions to commit SHAs with a weekly grouped Dependabot; then a `main` ruleset (required check kept up to date, no force push, no deletion, no bypass, and no PR rule when the merge button would stamp the wrong author). Ends with the reset commands for old clones. Done by hand on 2026-11-13 (PRs #26 and #27) | 2026-11-13 | No |
| `booking-availability-engine` | Availability rules, buffers, time zones and DST, double-booking locks, with a test matrix | 2026-11-13 | No. For the `booking` module (wave 3b of the build plan) |
| `license-key-server` | Signed keys checkable offline (Ed25519), activation limits, revocation, client snippets for JUCE and Avalonia | 2026-11-13 | No. For the `license-keys` module (wave 4) |
| `wordpress-to-mechframe-migrator` | WXR and WooCommerce parsing, media re-hosted to R2, a redirect map, post-move checks | 2026-11-13 | No. For the `migrate` module (wave 3a); the Vibrant Mindz site is built new and doesn't need it |
| `entitlements-gating` | One access check across roles, purchases, membership tiers and invites, with contract tests | 2026-11-13 | No. Pairs with the entitlements hook and `memberships` (wave 2a) |
| `consent-gated-scripts` | Consent categories, pairing with the CSP rule, Google Consent Mode v2 | 2026-11-13 | No. Pairs with the consent hook and `consent` (wave 1) |
| `module-idea-scorer` | Scores a new module idea for reuse and effort against `catalog.json` and the list of sites | 2026-11-13 | No |
| `picks-to-build-plan` | Turns a Must / Want / Later picks table into dependency-ordered waves, each proven on a real site: flags a Must that needs a Later, hooks the Musts imply, and the large modules where the time goes. Done by hand on 2026-11-13 for the module roadmap | 2026-11-13 | No |
| `claude-project-handoff` | Exports a claude.ai project (its docs, picks, account skills and decisions) into a local repo's `docs/private/`, scrubs drafts for a public repo, and writes the Claude Code prompt that lands them. Done by hand on 2026-11-13 for this session | 2026-11-13 | No |
| `allergen-line-check` | Reads a dish's parts and versions beside its allergen line and lists what the line leaves out (the nine major US allergens, the named nut, shared kitchens), for the person who signs it off to answer; it never writes the line or calls a dish safe | 2026-12-29 | No. Pairs with `dishes` |
| `render-pack-to-options` | Turns a folder of see-through renders, with their second frames, into a site's `Options(renders=...)`: reads each file's size, pairs `x` with `x-blink`, refuses a pair of two sizes, and asks for each alt text | 2026-12-29 | No. Pairs with `dishes` |
| `site-drawn-module-pages` | Draws a module's pages in the site's own look when the module brings only reads: the routes, the draft's mark and noindex, the server copy started from the module's own page, and the sitemap line that's easy to miss | 2026-12-29 | No. For `dishes`, `shop` and `downloads` |
| `where-did-my-email-go` | Walks one missing email from a person's address to an answer: the Email log's row, its reason in plain words, what to check at the mail server or Resend for each reason (DNS records, the key, a full mailbox, a block list), and whether to try it again or have them ask for a new one | 2026-12-30 | No. Pairs with `mail-log` |
| `silent-skip-hunt` | Reads a codebase for every place that decides not to do something and says nothing (an early `return` before a send, a charge or a save), and lists each with who would wonder about it and the one line that would tell them | 2026-12-30 | No. Done by hand for the newsletter's five |
| `restore-drill` | Plans and runs a site's first restore from its own copy into an empty database beside the live one: checks the variables, runs `python -m backups`, starts the site on it, walks a short list of what to look at, and writes down how long it took and what a person had to do. The first drill is when a backup becomes real | 2026-12-29 | No. Pairs with `backups` |
| `radio-group-by-props` | Turns any design's buttons and panel into a radio group a keyboard and a screen reader can use, from a hook that draws nothing: one Tab stop, arrows round the ends, Home and End, a polite live panel that stays while its insides change, with the tests that prove it | 2026-12-29 | No. Done by hand for swap-picker's `useSwapPicker` |
| `undo-for-any-editor` | Adds undo to an app that writes over and deletes for good: finds every save and delete of each thing, picks what a version must and must never hold (sign-offs, stock, prices, what was already sent), and what a delete has to put off until the thing is really let go, then writes the round-trip test first | 2026-12-30 | No. Pairs with hook 15 (decision 0134) |
| `point-of-no-return-hunt` | Reads a codebase for every step nobody can take back (a delete, an overwrite, a send, a charge), says what stands between a person and doing it by accident, and lists the ones with nothing | 2026-12-30 | No. Done by hand for the twelve editors' delete dialogs |
| `plan-code-for-agent-tools` | Gives any tool an AI may call to change something a plan first: a dry run, a code made from the arguments, the state and the plan, and a second call that writes only while the same dry run comes out. With the tests that prove a stale, a made-up and a borrowed code are refused | 2026-12-30 | No. Done by hand in `mechframe mcp` (decision 0145) |
| `fresh-agent-trial` | Tries a tool, a guide or an MCP server on an AI that knows nothing about it: a clean folder, a three-line brief, that server alone, then what it stumbled on, each with the words that would have helped | 2026-12-30 | No. Done by hand for `mechframe mcp` |
| `partial-failure-sweep` | Reads a web app for every place a second step can fail after a first one worked (the next page of a list, a save that meets someone else's, one of two reads on a page), makes each fail in a test, and checks that what was there stays and the note names what failed, not the whole page | 2026-12-30 | No. Done by hand for the lists' next pages |
| `mail-to-strangers-check` | Before an app emails people who never signed up for it: is it off to start with, who may switch it on, what happens to the backlog the moment it is, the postal address and one-click stop, what a bounce does, what a restored copy forgets, and the test that proves nothing goes while it's off | 2026-12-30 | No. Done by hand for `review-requests` |
| `site-as-visitor-audit` | Adds a "how does every page look from outside" check to any web app: reads each public page through the app's own renderer, never over the network, names what a search engine or a shared link will miss, worst first, and links each to where it's fixed | 2026-12-30 | No. Done by hand for `seo` |
| `share-picture-from-title` | Draws a 1200 × 630 share picture from a page's title on the server, with no AI and no browser: line breaks by real letter widths, the site's own colours checked for contrast, titles its typeface can't write refused | 2026-12-30 | No. Done by hand for `seo` |
| `ask-strangers-safely` | Finds every place an app fetches an address a person typed (a preview, a webhook, an import, a link checker) and puts one guard in front: the name looked up once, private addresses refused however they're written, the connection made to the address that was checked, each move checked again. With the tests that try to get past it | 2026-12-30 | No. Done by hand as `kernel.outside` (decision 0150) |
| `checker-nobody-ignores` | For anything that reports faults by itself (links, uptime, security, data): lists what could be a false alarm, says which findings need a second look or a wait before they count, gives "can't tell" a place of its own and a way to say one is fine, and tests that a good thing is never called broken | 2026-12-30 | No. Done by hand for `link-check` |
| `chargeback-ready-shop` | Readies any shop on Stripe for a bank taking a payment back: hears the dispute notices in any order, closes what was bought without ending it, blocks the double refund, gathers the proof per reason, and stages it as a draft a person sends. With the test cards that start one | 2026-12-30 | No. Done by hand for `chargebacks` (decision 0153) |
| `one-shot-form-guard` | For any form an outsider reads once and can't be corrected (a bank, a court, a grant, a tax office): fills it from what the system recorded, shows each part as it will be sent, keeps what's missing for the person alone, and leaves the last press to them, with a test that nothing ever sends it | 2026-12-30 | No. Done by hand for `chargebacks` |
| `real-finger-tests` | Proving a touch gesture in a browser test: touches sent through Chromium itself (CDP `Input.dispatchTouchEvent`), so its scrolling, `touch-action` and `pointercancel` are the real ones, where a made-up event passes on code no finger can work | 2026-12-31 | No. Done by hand for `SortList` |
| `move-a-site-no-lost-links` | Moves any site to new addresses without losing its links: every address the old one had (its sitemap, the web archive, the search console's export, the server's log), each matched to where it is now, the ones with no match for a person to say, a list ready to paste, and a check after the switch that each one lands in one move | 2026-12-31 | No. `redirects` takes the list it makes |
| `press-what-is-wrong` | Adds a "press what's wrong" mode to any web app: a pane over the page so nothing under it hears the press, the thing picked by mouse, finger or keys, a selector that finds it again from ids that last, never what's typed in a field, and the tests that prove a link, a disabled button and a player from another site are picked and not pressed | 2026-12-31 | No. Done by hand for `snag-list` |
| `snag-to-fix` | Works through a site's snag list with an agent: reads the list as text, finds each spot's code from its selector and words, opens the page at the width it was seen, proves the fault with a picture before and after, and marks it fixed for a person to look at, never done | 2026-12-31 | No. Pairs with `snag-list`, and `site-remote` later |
| `feed-doctor` | Reads any RSS, Atom or podcast feed the way readers do and says what's wrong with it in plain words: ids that change, dates that don't parse, addresses that only work on the site, characters XML can't hold, a cover Apple won't take; then writes the fixed one | 2026-12-31 | No. `feeds`' tests check their own |
| `open-hours-right-everywhere` | Checks that a business's hours say the same thing wherever people read them: its site, the JSON-LD on it, its Google, Apple and Facebook listings, and its voicemail; lists what differs, with the holidays ahead that none of them answer, and the words to paste into each | 2026-12-31 | No. `hours` does the site's half |
| `dry-run-for-real` | Adds a way to try any app's form, checkout or sign-up for real with nothing kept: the same service the real one calls, in a transaction that's always rolled back, with a list of what a rollback can't undo (mail sent at once, files, other companies, sequences) and a test that proves each is undone | 2027-01-01 | No. Done by hand for hook 18 (decision 0165) |
| `quiet-alarm-rules` | Goes through any alert, monitor or notification and says which would cry wolf: no second look, no check of its own connection first, one email for each of fifty things, no word when it's over, a limit that's always crossed; then writes the better rule and the test for it | 2027-01-01 | No. Done by hand for `site-watch` |
| `browser-errors-at-home` | Gives any web app its own list of the errors visitors' browsers hit, with no outside service: what to catch, what to leave out (extensions, old tabs, dropped connections, crawlers), hidden source maps read on the server alone, one row an error by its line's words rather than its number, and a test that breaks the built app on purpose | 2027-01-01 | No. Done by hand for hook 20 (decision 0166) |
| `nothing-that-says-who` | Goes through any log, error report or analytics event for what could lead to a person: an address with an id in it, words in quotes, a token, a browser's full name, a time beside a place; then gives the shape to keep instead and a test that sends each one and looks for it in the database | 2027-01-01 | No. Done by hand for `error-desk` |
| `safe-copy-of-production` | Makes a copy of any app's live database that's safe to hand to a developer: each column given a stand-in by name, one that nobody named stops it, people made up beside the live database before anything leaves, the same person the same stand-in everywhere, and a mark in the data that turns mail, charges and posts off | 2027-01-02 | No. Done by hand for hook 21 (decision 0168) |
| `what-leaves-this-app` | Lists everything an app does to the outside (mail, charges, posts, webhooks, files, mailboxes it empties), where each is in the code, and whether a staging copy started with the live variables would do it too; then adds one switch and a test for each | 2027-01-02 | No. Done by hand for `test-copy` |
| `print-sheet-that-lines-up` | Any run of small printed things, cards, tags, tickets or labels, as a PDF for a sheet people can buy (its real measurements, crosses to cut by, a page printed first and laid over the sheet), each with its own number and QR code, and one QR code read back from a picture of the page before hundreds are printed | 2026-12-31 | No. Done by hand for `download-codes` |

## Dropped

| Skill | Why | Date |
| --- | --- | --- |
| `mechframe-module-contract` | `modules/_template/`, `mechframe-module-extractor` and `module-contract-lint` cover it | 2026-11-12 |
| `fastapi-route-audit` | Folded into `module-contract-lint` | 2026-11-12 |
