# MechFrame progress

Generated from `docs/progress.json` by `python -m tools.progress`: edit the JSON, then run the tool. `tests/test_progress.py` fails when this page is stale. The same data feeds the [visual progress ledger](https://claude.ai/artifact/48auLkb7Ajmyn2SNAni9rm).

Updated 2026-12-30, `main` at `f9de81f2`. Progress counts steps, not effort: each row below is one step, whatever its size.

## Overall

| Milestone | Done | In review | Next | To do | Waiting | Later | Progress |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| MechFrame v1.0 | 58 | 0 | 1 | 1 | 0 | 2 | █████████░ 93% (58 of 62) |
| After v1.0 | 28 | 2 | 0 | 133 | 0 | 3 | █░░░░░░░░░ 16% (28 of 166) |
| Everything | 86 | 2 | 1 | 134 | 0 | 5 | ███░░░░░░░ 37% (86 of 228) |

## MechFrame v1.0

The kernel, the CLI and the first validation modules, frozen once blog, chat and payments pass the quality gate on the Vibrant Mindz build (SPEC 19).

### Spec v0.1 · 1 of 1 done

The contract every module, the kernel and the CLI follow.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Spec v0.1 written, the owner's answers applied | Done |  | [0001](decisions/0001-backend-python-fastapi.md), [0002](decisions/0002-copy-in-modules.md), [0003](decisions/0003-homemade-auth.md) |  |

### K0: repo foundation · 3 of 3 done · gate passed

Python, the harness, Alembic, the web workspace and CI.

Gate: pytest, npm test and the schema checks pass; CI green.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Python environment, harness, Alembic, web workspace, CI | Done | [#340](https://github.com/mechframe/mechframe/pull/340), [#356](https://github.com/mechframe/mechframe/pull/356) |  | CI's Python tests run as two jobs side by side (#340), and a check that never ran no longer counts as passed, but for a Mac when GitHub has none free (#356) |
| The audit's fixes and the review bots' follow-ups | Done |  |  | PRs #1 to #24 |
| The owner's follow-ups: history rewrite, ruleset on main, pinned actions | Done |  |  | PRs #25 to #31 |

### K1: kernel core · 3 of 3 done · gate passed

The database, settings, module switches, crypto, errors, rate limits, access marks and the app factory.

Gate: Tests for each piece, secret refusal, CSP headers, a switched-off module answering 404, the migration round trip.

Done: `Database, settings and module switches`, `Crypto, errors, rate limits and access marks`, `The app factory, security headers and CSP`.

### K2: auth · 11 of 11 done · gate not passed yet

The complete auth system of SPEC 14, test-first.

Gate: Every 14.13 contract test passes; each sign-in method works by hand; brand check, gitleaks and pip-audit clean.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| 1. The contract suite, written first | Done |  |  | 175 pass, the 11 OAuth cases and unlinking's step-up among them (step 9), deletion's 5 (step 11) and the invites' (step 10); 3 wait on API keys, after v1.0 |
| 2. Accounts, roles and per-resource overrides | Done | [#36](https://github.com/mechframe/mechframe/pull/36), [#56](https://github.com/mechframe/mechframe/pull/56) | [0031](decisions/0031-moderation-permission.md) |  |
| 3. Passwords | Done | [#7](https://github.com/mechframe/mechframe/pull/7), [#10](https://github.com/mechframe/mechframe/pull/10) |  |  |
| 4. Sessions | Done | [#32](https://github.com/mechframe/mechframe/pull/32), [#33](https://github.com/mechframe/mechframe/pull/33) |  | The device list's three routes were never built, and no contract test calls them (found 2026-11-18): they moved to K4's step "Auth and account screens, with the device routes" |
| 5. Sign-in codes and magic links | Done | [#42](https://github.com/mechframe/mechframe/pull/42), [#362](https://github.com/mechframe/mechframe/pull/362) | [0021](decisions/0021-codes-and-links.md), [0147](decisions/0147-link-tokens-after-the-hash.md) | The one-time code in an emailed link stays in the browser, out of servers' logs (#362) |
| 6. Reset, verification and email change | Done | [#39](https://github.com/mechframe/mechframe/pull/39), [#43](https://github.com/mechframe/mechframe/pull/43), [#44](https://github.com/mechframe/mechframe/pull/44), [#45](https://github.com/mechframe/mechframe/pull/45), [#46](https://github.com/mechframe/mechframe/pull/46), [#362](https://github.com/mechframe/mechframe/pull/362) | [0020](decisions/0020-sign-up-defaults.md), [0022](decisions/0022-password-resets.md), [0023](decisions/0023-verification-resend.md), [0024](decisions/0024-email-change.md), [0025](decisions/0025-password-change.md), [0147](decisions/0147-link-tokens-after-the-hash.md) | Its links keep their codes out of servers' logs too (#362) |
| 7. Second factors and step-up | Done | [#38](https://github.com/mechframe/mechframe/pull/38), [#47](https://github.com/mechframe/mechframe/pull/47), [#48](https://github.com/mechframe/mechframe/pull/48), [#52](https://github.com/mechframe/mechframe/pull/52) | [0019](decisions/0019-sign-in-limits-as-tiers.md), [0026](decisions/0026-totp-setup-and-confirm.md), [0027](decisions/0027-totp-removal-and-recovery-codes.md) |  |
| 8. Passkeys, and the undo link for an added factor | Done | [#50](https://github.com/mechframe/mechframe/pull/50), [#54](https://github.com/mechframe/mechframe/pull/54), [#361](https://github.com/mechframe/mechframe/pull/361) | [0028](decisions/0028-passkeys.md), [0030](decisions/0030-second-factor-undo.md) | A passkey the browser refuses at once says so, with what may be in the way (#361) |
| 9. OAuth and OpenID Connect | Done | [#235](https://github.com/mechframe/mechframe/pull/235), [#265](https://github.com/mechframe/mechframe/pull/265), [#266](https://github.com/mechframe/mechframe/pull/266), [#270](https://github.com/mechframe/mechframe/pull/270), [#271](https://github.com/mechframe/mechframe/pull/271), [#272](https://github.com/mechframe/mechframe/pull/272), [#275](https://github.com/mechframe/mechframe/pull/275), [#280](https://github.com/mechframe/mechframe/pull/280), [#285](https://github.com/mechframe/mechframe/pull/285), [#286](https://github.com/mechframe/mechframe/pull/286), [#287](https://github.com/mechframe/mechframe/pull/287) | [0095](decisions/0095-outside-sign-in.md), [0112](decisions/0112-sign-in-with-discord.md), [0113](decisions/0113-sign-in-with-github.md), [0114](decisions/0114-apple-and-microsoft-set-aside.md) | Before the site's launch at step 5. Contract approved 2026-12-07 (dev plans/contracts/k2-oauth.md): Google first, then Apple, Microsoft, GitHub and Discord one small PR each; keys in admin Settings with host variables as the fallback; VM Website draws the sign-in buttons and the Connected accounts card first, while the backend is built. The backend is in (#235, decision 0095): Authlib with PKCE and the nonce, the ID token checked by joserfc, the state a keyed single-use row bound to the browser, the fake test provider in the harness, the 11 contract cases passing; an address the provider hasn't verified makes no account (the threat review, SPEC 14.3). The pages its button sits on are drawn to VM Website's Auth board first (#265), and a contract for what goes past their seams was approved on 2026-12-17 (#266): a site's own parts (#270), a Name and a news box with Send it again (#271), and the web with KS1 to KS5 and KS8 (#272): the button on both pages, Connected accounts, and a page in place of JSON for a browser refused. The owner's page for the keys, Settings › Sign-in, follows Settings › AI's key card, since no board draws it (#275). Discord, the owner's pick to follow Google (2026-12-19), is read from its /users/@me, since its ID token's claims aren't documented, its address counted only when Discord marks it verified (#280). GitHub, the owner's next pick (2026-12-20), is an OAuth app read from /user, its address only the verified primary one of /user/emails (#285). Apple and Microsoft are set aside by the owner (2026-12-20, decision 0114, #286), their setup the cost. Discord's button is its Blurple with its own mark, VM Website's KS12, measured by it (#287, decision 0112 amended). All three signed in and connected on staging with the owner's keys (M5h, 2026-12), VM Website's check of Google's and Discord's pages finding no fault; GitHub's keys were then cleared there, the owner's call |
| 10. Invites | Done | [#251](https://github.com/mechframe/mechframe/pull/251), [#253](https://github.com/mechframe/mechframe/pull/253), [#362](https://github.com/mechframe/mechframe/pull/362) | [0099](decisions/0099-invites.md), [0147](decisions/0147-link-tokens-after-the-hash.md) | Contract approved 2026-12-12, all recommended (dev plans/contracts/k2-invites-and-keys.md, part A): staff give an address a role by a single-use 7-day link in the site's mail, in every sign-up mode, from People's Invites tab; the invitee picks a password at /auth/invite; an invite's link keeps its code out of servers' logs (#362) |
| 11. Abuse protection, deletion and data export | Done | [#239](https://github.com/mechframe/mechframe/pull/239), [#241](https://github.com/mechframe/mechframe/pull/241) | [0096](decisions/0096-account-deletion.md) | Contract approved 2026-12-10, all recommended (dev plans/contracts/k2-lifecycle.md). Deletion built: step-up, the last owner refused, 14 days a sign-in cancels, then the hourly kernel.delete_accounts; abuse protection, the export and the security mails were built already (the contract's census). VM Website measures the account page's dialog |

### K3: kernel services · 10 of 11 done · gate passed

Everything else modules rely on, in the order the site's modules use it.

Gate: Tests for each service; an event delivered once to a handler safe to run twice; a job surviving a worker restart. Checked on the nine services built; retention and the AI client are outside it (the owner, 2026-11-17).

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Storage | Done | [#58](https://github.com/mechframe/mechframe/pull/58) | [0032](decisions/0032-kernel-storage.md) |  |
| Email: templates, SMTP first, Resend where SMTP is blocked | Done | [#59](https://github.com/mechframe/mechframe/pull/59) | [0033](decisions/0033-kernel-email.md) |  |
| The kernel's own mails as templates a site can reword | Done | [#60](https://github.com/mechframe/mechframe/pull/60) | [0033](decisions/0033-kernel-email.md) |  |
| Jobs: the Postgres queue, the scheduler, mail retries | Done | [#63](https://github.com/mechframe/mechframe/pull/63), [#296](https://github.com/mechframe/mechframe/pull/296) | [0035](decisions/0035-kernel-jobs.md) | A worker claims only as many jobs as it asked for (#296) |
| Events: emitted in the caller's transaction, delivered as jobs, dead letters | Done | [#65](https://github.com/mechframe/mechframe/pull/65) | [0036](decisions/0036-kernel-events.md) |  |
| Audit: one append-only log for every module, auth's widened | Done | [#67](https://github.com/mechframe/mechframe/pull/67) | [0037](decisions/0037-kernel-audit.md) |  |
| Notifications, with per-person preferences and one-click unsubscribe | Done | [#69](https://github.com/mechframe/mechframe/pull/69) | [0038](decisions/0038-kernel-notifications.md) |  |
| Moderation: reports, the staff queue, filters and actions | Done | [#56](https://github.com/mechframe/mechframe/pull/56), [#71](https://github.com/mechframe/mechframe/pull/71) | [0031](decisions/0031-moderation-permission.md), [0039](decisions/0039-kernel-moderation.md) |  |
| Public rendering: head tags, server copy, sitemap, robots, llms.txt | Done | [#73](https://github.com/mechframe/mechframe/pull/73) | [0041](decisions/0041-public-rendering.md) |  |
| Retention | Later |  |  | Outside K3's gate (the owner, 2026-11-17); its tests come with it |
| The AI client | Done | [#135](https://github.com/mechframe/mechframe/pull/135) | [0058](decisions/0058-ai-writing-help.md) | ai.client(db), the key saved in Settings → AI or the host's, the writing rules and styles, and Write with AI in every editor (#135) |

### Rename to MechFrame · 2 of 2 done

AI DevKit became MechFrame once K3 was done (decision 0034).

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| One PR: prose, packages, cookies, variables, skills and links say MechFrame | Done | [#76](https://github.com/mechframe/mechframe/pull/76) | [0034](decisions/0034-rename-to-mechframe.md) |  |
| The owner moves the repo to github.com/mechframe/mechframe and installs the review bots there | Done |  | [0034](decisions/0034-rename-to-mechframe.md) | 2026-11-18: transferred; Codex, CodeRabbit and cubic review there |

### K4: web kernel · 8 of 9 done · gate passed

The front-end half of the kernel.

Gate: Component tests, axe with no serious violations, Playwright runs of every sign-in method. Checked against the contract's §7 on main after #89 (dev plans/2026-11-20-k4-gate-evidence.md).

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| The typed client: every answer typed, the committed specs, api and its hooks | Done | [#78](https://github.com/mechframe/mechframe/pull/78) | [0042](decisions/0042-web-kernel.md) |  |
| The app shell: router, useSession, guards, slots, the kernel's pages, server copy, Playwright | Done | [#79](https://github.com/mechframe/mechframe/pull/79) | [0042](decisions/0042-web-kernel.md) |  |
| Themes: Machined Light and Vibrant Mindz on the kernel's tokens | Done | [#80](https://github.com/mechframe/mechframe/pull/80), [#322](https://github.com/mechframe/mechframe/pull/322) | [0042](decisions/0042-web-kernel.md) | new-release, a light, flat theme of bright color blocks, is the third (#322) |
| UI kit, moved to React 19 and tokens | Done | [#82](https://github.com/mechframe/mechframe/pull/82), [#101](https://github.com/mechframe/mechframe/pull/101), [#303](https://github.com/mechframe/mechframe/pull/303), [#305](https://github.com/mechframe/mechframe/pull/305), [#359](https://github.com/mechframe/mechframe/pull/359) | [0042](decisions/0042-web-kernel.md) | A date field's icon is drawn for a dark theme (#303), a note breaks a word wider than it is (#305), and nine small faults in lists, settings, dialogs and themes are fixed (#359) |
| Auth and account screens, with the device routes | Done | [#83](https://github.com/mechframe/mechframe/pull/83) | [0042](decisions/0042-web-kernel.md), [0043](decisions/0043-sign-in-and-account-screens.md) |  |
| Admin shell: sidebar, top bar, Dashboard and Activity | Done | [#84](https://github.com/mechframe/mechframe/pull/84), [#361](https://github.com/mechframe/mechframe/pull/361), [#363](https://github.com/mechframe/mechframe/pull/363), [#369](https://github.com/mechframe/mechframe/pull/369) | [0042](decisions/0042-web-kernel.md), [0044](decisions/0044-admin-shell.md) | Every dialog that asks has its buttons at the right, the way back first (#361, #363), and on a phone a note's button stands under its words, with nine small faults fixed (#369) |
| Admin people and roles, with role editing | Done | [#85](https://github.com/mechframe/mechframe/pull/85), [#88](https://github.com/mechframe/mechframe/pull/88), [#89](https://github.com/mechframe/mechframe/pull/89), [#370](https://github.com/mechframe/mechframe/pull/370), [#372](https://github.com/mechframe/mechframe/pull/372) | [0042](decisions/0042-web-kernel.md), [0045](decisions/0045-people-and-roles.md) | The People page opens with who still has setting up to do: staff without a second factor, sent a reminder only on a press, and people who never confirmed their email (#370, the owner's pick of 2026-12-30), and filters its list by All, Staff, each role the site made itself, and Members (#372, the owner's pick of 2026-12-31) |
| Admin settings: Site, Features and System | Done | [#87](https://github.com/mechframe/mechframe/pull/87) | [0042](decisions/0042-web-kernel.md), [0046](decisions/0046-settings-features-system.md) |  |
| Depth theme | Later |  |  | The owner, 2026-11-18: when a site wants it |

### K5: CLI and site template · 5 of 5 done · gate passed

mechframe works end to end.

Gate: mechframe new test-site builds, migrates and passes its tests; mechframe check passes on it. Checked against the contract's §7 on main at b543642, alone and with the fixture modules added (dev plans/2026-11-20-k5-gate-evidence.md).

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| The mechframe commands and lock files | Done | [#91](https://github.com/mechframe/mechframe/pull/91), [#92](https://github.com/mechframe/mechframe/pull/92), [#94](https://github.com/mechframe/mechframe/pull/94), [#95](https://github.com/mechframe/mechframe/pull/95) | [0047](decisions/0047-cli-and-site-template.md), [0048](decisions/0048-site-pages-and-template.md), [0050](decisions/0050-add-and-remove.md), [0051](decisions/0051-create-owner.md) | check and the lock in #91; new (kernel only) in #92; add, remove and new --recipe in #94; create-owner in #95; diff and upgrade wait for a module's second version (the owner, 2026-11-20) |
| templates/site, made from the harness | Done | [#92](https://github.com/mechframe/mechframe/pull/92), [#269](https://github.com/mechframe/mechframe/pull/269), [#328](https://github.com/mechframe/mechframe/pull/328) | [0047](decisions/0047-cli-and-site-template.md), [0048](decisions/0048-site-pages-and-template.md) | the site's own pages (create_app(site=), defineSite), kernel.load_module, the site's tests and CI, tools/site_smoke.py; the site's CI starts its own Postgres, from Docker Hub or else Docker's copy on Amazon, and its ESLint refuses a date in the visitor's order (#269, the side lane's); a new site's type check passes without PYTHONPATH (#328) |
| The start command and .env.example for a host's edge | Done | [#92](https://github.com/mechframe/mechframe/pull/92) | [0048](decisions/0048-site-pages-and-template.md) | the Dockerfile's start command reads the proxy's headers; .railway/railway.ts (Railway as code) in place of railway.toml, checked live on a throwaway project |
| mechframe catalog | Done | [#91](https://github.com/mechframe/mechframe/pull/91) | [0047](decisions/0047-cli-and-site-template.md) |  |
| SPEC 10's confirmation before a destructive migration | Done | [#93](https://github.com/mechframe/mechframe/pull/93) | [0049](decisions/0049-destructive-migrations-wait.md) | kernel.migrate: once its branch holds data, an upgrade stops before a revision marked destructive = True until --confirm-destructive names it; the owner, 2026-11-20: before any module with migrations |

### Contract hooks · 9 of 10 done

The ten hooks the Must modules need (decision 0018), in the shapes and order of decision 0052 (dev plans/contracts/hooks.md): 1 to 8 before Vibrant Mindz's step 1 and its blog, entitlements before step 5, and profile tabs before wave 2b, which may be after v1.0 freezes (the owner, 2026-11-21).

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Content lifecycle | Done | [#97](https://github.com/mechframe/mechframe/pull/97) | [0052](decisions/0052-the-contract-hooks.md) | kernel.lifecycle: the Publishable mixin, publish, schedule and unpublish, visible, and the kernel's kernel.publish_due job |
| Taxonomy | Done | [#98](https://github.com/mechframe/mechframe/pull/98) | [0052](decisions/0052-the-contract-hooks.md) | kernel.taxonomy: vocabularies in module.json, the kernel's term tables (kernel_0013), tag, terms_for, tagged and untag_all, the public terms list and the admin's term routes |
| Search index | Done | [#99](https://github.com/mechframe/mechframe/pull/99) | [0052](decisions/0052-the-contract-hooks.md) | kernel.search: search.py's SEARCH and content_types[].search, the kernel table kernel_search_document (kernel_0014), the kernel hearing kernel.content.*, the kernel.search_reindex job, and GET /api/kernel/search |
| Seed data | Done | [#102](https://github.com/mechframe/mechframe/pull/102) | [0052](decisions/0052-the-contract-hooks.md) |  |
| Bot check | Done | [#103](https://github.com/mechframe/mechframe/pull/103) | [0052](decisions/0052-the-contract-hooks.md) |  |
| Consent categories | Done | [#107](https://github.com/mechframe/mechframe/pull/107) | [0052](decisions/0052-the-contract-hooks.md) |  |
| Export and erase | Done | [#109](https://github.com/mechframe/mechframe/pull/109) | [0052](decisions/0052-the-contract-hooks.md) |  |
| Dashboard cards | Done | [#110](https://github.com/mechframe/mechframe/pull/110) | [0052](decisions/0052-the-contract-hooks.md) |  |
| Entitlements | Done | [#200](https://github.com/mechframe/mechframe/pull/200) | [0052](decisions/0052-the-contract-hooks.md) | kernel.entitlements: entitlements.py's GRANTS and module.json's grants, require_access, check, granted and subject_of, GET /api/kernel/access and useAccess; no table (the contract is dev plans/contracts/entitlements.md) |
| Profile tabs | To do |  |  | Waits until just before wave 2b, its profiles module (the owner, 2026-11-21) |

### Vibrant Mindz site, to launch · 6 of 7 done · gate passed

The first real site, built from the modules; it doubles as the spec's validation (docs/plans/vibrant-mindz-backend/KICKOFF.md).

Gate: v1.0 is frozen when blog, chat (community) and payments pass the quality gate.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Step 0: scaffold, moderation permission, custom roles | Done | [#55](https://github.com/mechframe/mechframe/pull/55), [#56](https://github.com/mechframe/mechframe/pull/56) | [0029](decisions/0029-vibrant-mindz-order.md), [0031](decisions/0031-moderation-permission.md) |  |
| Step 1: media, pages, blog, embeds, contact, campaigns | Done | [#116](https://github.com/mechframe/mechframe/pull/116), [#118](https://github.com/mechframe/mechframe/pull/118), [#119](https://github.com/mechframe/mechframe/pull/119), [#121](https://github.com/mechframe/mechframe/pull/121), [#123](https://github.com/mechframe/mechframe/pull/123), [#125](https://github.com/mechframe/mechframe/pull/125), [#126](https://github.com/mechframe/mechframe/pull/126), [#127](https://github.com/mechframe/mechframe/pull/127), [#128](https://github.com/mechframe/mechframe/pull/128), [#129](https://github.com/mechframe/mechframe/pull/129), [#131](https://github.com/mechframe/mechframe/pull/131), [#132](https://github.com/mechframe/mechframe/pull/132), [#134](https://github.com/mechframe/mechframe/pull/134), [#135](https://github.com/mechframe/mechframe/pull/135), [#138](https://github.com/mechframe/mechframe/pull/138), [#139](https://github.com/mechframe/mechframe/pull/139), [#140](https://github.com/mechframe/mechframe/pull/140), [#141](https://github.com/mechframe/mechframe/pull/141), [#143](https://github.com/mechframe/mechframe/pull/143), [#144](https://github.com/mechframe/mechframe/pull/144), [#147](https://github.com/mechframe/mechframe/pull/147), [#148](https://github.com/mechframe/mechframe/pull/148), [#152](https://github.com/mechframe/mechframe/pull/152), [#155](https://github.com/mechframe/mechframe/pull/155), [#156](https://github.com/mechframe/mechframe/pull/156), [#158](https://github.com/mechframe/mechframe/pull/158), [#160](https://github.com/mechframe/mechframe/pull/160), [#161](https://github.com/mechframe/mechframe/pull/161), [#165](https://github.com/mechframe/mechframe/pull/165), [#168](https://github.com/mechframe/mechframe/pull/168), [#279](https://github.com/mechframe/mechframe/pull/279), [#321](https://github.com/mechframe/mechframe/pull/321), [#385](https://github.com/mechframe/mechframe/pull/385) | [0040](decisions/0040-admin-shell-design.md), [0054](decisions/0054-route-body-limits.md), [0055](decisions/0055-markdown-editor.md), [0056](decisions/0056-loaded-links-and-the-footer-menu.md), [0057](decisions/0057-module-public-imports.md), [0058](decisions/0058-ai-writing-help.md), [0059](decisions/0059-notify-holders.md), [0060](decisions/0060-text-slots.md), [0061](decisions/0061-the-accounts-name.md), [0062](decisions/0062-queue-message-public.md), [0063](decisions/0063-the-signed-out-session-read.md), [0064](decisions/0064-the-ais-model-from-anthropics-list.md), [0065](decisions/0065-generated-covers.md), [0066](decisions/0066-the-footer-waits-for-the-page.md), [0067](decisions/0067-social-posting.md) | media landed (#116); the kernel's Markdown and its editor for pages and blog (#118); media and the admin kit drawn to the boards (#119), and again in round 2, the admin's labels in the boards' normal line height (#126), and in round 3, the kit's alert with its what at the boards' 16px and the alt box with no resize handle (#131), and in round 4, the admin shell's sidebar links, bell, View site and Menu where the boards draw them, with Content's pages in the boards' order (#140); pages, its menus loaded into nav.public and the new nav.footer (#121), and its page read in public.ts for a site's own page at /:address, an Updated line under each page's title, and the editor's crossed saves closed as blog's were (pages 0.1.1, #138); blog, with its categories, covers, related posts and board, and a module's web reaching another's public.ts as @/modules/<id>/public (#123, decision 0057), and its public surface for a site's own Blog and Post pages (#128), which a site's mypy now follows from its own code (#132); contact, its form, its Inbox and the kernel's notify_holders telling the Inbox's readers (#125, decision 0059), and its reads and send in public.ts for a site's own form (#129); embeds, its players behind a consent facade in every Prose, the Embed button in every editor and the YouTube playlist player, through the kit's two new text slots (#127, decision 0060); blog's AI writing help, the kernel's Write with AI in every editor with Settings → AI and Writing, and blog 0.1.2 handing it its fields (#135, decision 0058); blog 0.1.3, the post's summary in blog.post.published (v2) for campaigns' email, and the editor's crossed saves closed as pages' were (#143); campaigns, the newsletter: sign-ups confirmed by email from a site's own sections, contact's news box and blog's Email it to subscribers, sends at a pace with one-click unsubscribe through the kernel's email.queue_message, and bounces set aside from the mailbox over IMAP or Resend's webhook (#134, decision 0062); the account's name, set on a new Profile page or by staff in People, and found by People's search (#139, decision 0061); the session read answering a signed-out visitor 200 with no user, so a public page logs no 401 (#141, decision 0063); the AI's model picked in Settings → AI from Anthropic's newest Opus, Sonnet and Haiku, read each time the page opens and saved only through its own route (#144, decision 0064); generated covers, drawn by the AI from the post editor in one of four styles, cleaned to an allowlist by the kernel's new kernel.svg and kept in the media library as a PNG (blog 0.1.4, media 0.1.4, #147, decision 0065); the site frame's footer waiting for the page, so a first load never moves it (#148, decision 0066); social posting, a published post shared to the site's channels through Buffer from its editor's Share card, any module's public thing named by its content type and id through the kernel's server_copy.preview and the new content.share slot (social 0.1.0, blog 0.1.5, #152, decision 0067); Settings → AI's Model row drawn to its board, a form of its own under a rule, where the model comes from said first, the state's sentence in the hint's place and Try again on the label's line (#155); the admin's form parts drawn to the boards, VM Website's 22 lines: a field's hint under its control, the boards' select chevron, small buttons in settings forms and dialogs, ruled switch rows, a form card at 760px and the rest, in the admin only (contact 0.1.2, #156, decision 0040 amended); then the admin's lists and dashboard: 12px pills and column heads, a table's rowHeader column naming each row at 600, and a dashboard card's link and figure in the font's own line (#158, decision 0040 amended again); embeds 0.1.1, the playlist's Previous button showing the words of its name (#160); blog 0.1.6, /blog holding back on a first load until its posts and categories answer, so its footer stays put (#161); the kit's last differences from the boards, VM Website Dev 22's R and K items: card and page titles and a field's error in the font's own line, a card's text at 16px, a dialog 16px from the window's edges, every note radius 12 on the ground the boards give it, a long accordion description beside its title, Writing's styles at 390, the kit's new QuietLink, the Newsletter section's parts 18px apart and its Set aside buttons named by their words (campaigns 0.1.1), and blog's Draw a cover drawn to the AdminPost board: its switch rows, its failure line and Change it (blog 0.1.7) (#165, decision 0040 amended a third time); and VM Website's board check of #165, the last of step 1's four tests (Dev 25, against canvas 121): the boards hold, with its two asks done here, a dialog's title and the AI's problem line in the font's own line (#168, decision 0040 amended a fourth time); then, once step 1 was done: campaigns 0.1.4, an address set aside while its sign-up is written gets no row (#279); and embeds 0.1.3, a player that waits for Play on every page (#321) |
| Step 2: discography, audio player, featured | Done | [#145](https://github.com/mechframe/mechframe/pull/145), [#149](https://github.com/mechframe/mechframe/pull/149), [#151](https://github.com/mechframe/mechframe/pull/151), [#153](https://github.com/mechframe/mechframe/pull/153), [#157](https://github.com/mechframe/mechframe/pull/157), [#159](https://github.com/mechframe/mechframe/pull/159), [#160](https://github.com/mechframe/mechframe/pull/160), [#163](https://github.com/mechframe/mechframe/pull/163), [#165](https://github.com/mechframe/mechframe/pull/165), [#167](https://github.com/mechframe/mechframe/pull/167) | [0070](decisions/0070-audio-through-soundfile.md), [0071](decisions/0071-a-player-modules-hand-items-to.md), [0072](decisions/0072-item-references.md), [0073](decisions/0073-featured.md) | discography, the music library: releases, tracks, credits and streaming links with covers from media, a track playing from an upload made into an MP3 stream by a job (soundfile) or from a SoundCloud link, its four admin boards and three pages, and its public.py and public.ts for audio-player, featured and a site's own pages (#145, decision 0070); audio-player, the player modules hand items to: inline and docked bars, a queue and waveforms, one thing playing at a time with YouTube's player, SoundCloud behind its controls, and plays counted once per listener a day with nothing kept that identifies anyone (#149, decision 0071); discography 0.1.1, audio-player's first source: the Release page's Play album, each row's play and the docked Player, the Track page's bar, plays counted through discography's own route, and the Dashboard's Plays this week (#151); featured's contract approved and its first PR, hook 11, item references, so featured needs no module's code (#153, decision 0072); featured 0.1.0, the homepage's players: slots an admin makes on Players, filled with other modules' items or YouTube links in order with optional dates, live worked out at each read, the Dashboard's card and its two-day warning (#157, decision 0073); discography 0.1.2, its tracks and albums for featured's players through refs.py, the reads by id a homepage draws them from, and its admin drawn nearer its boards (VM Website's D1 to D4, K2, K3, K6 and K8) (#159); audio-player 0.1.1, the Player section on Settings › Site spanning its card, and its e2e axe covering the playlist again (#160); discography 0.1.3, its tables' rows named by their track or person, VM Website's P1 to P6 and #145's last review items (#163); audio-player 0.1.2, its lines at the theme's small size, which an invalid font-size had dropped, and the Player section's parts 18px apart (#165); discography 0.1.4, Tracks' panel's Open the release as the kit's QuietLink (VM Website's K11) and its e2e spec in three tests run in order, each within its 30 seconds at the end of a full run (#167); and step 2's four tests on 2026-11-28: the manifests against the schemas, CI and E2E on main (de279f9), `mechframe check` on a fresh site with media, embeds, audio-player, discography and featured, and VM Website's board check of Admin › Music with discography 0.1.4 (Dev 27: the boards hold). The owner's iPhone Safari check of the player moves to the site's deploy, once its audio uploads are set up (audio-player's contract, Changes after approval) |
| Step 2b: uploaded video, Upload a track, the site's own players | Done | [#178](https://github.com/mechframe/mechframe/pull/178), [#179](https://github.com/mechframe/mechframe/pull/179), [#183](https://github.com/mechframe/mechframe/pull/183), [#186](https://github.com/mechframe/mechframe/pull/186), [#187](https://github.com/mechframe/mechframe/pull/187), [#188](https://github.com/mechframe/mechframe/pull/188), [#192](https://github.com/mechframe/mechframe/pull/192), [#196](https://github.com/mechframe/mechframe/pull/196), [#197](https://github.com/mechframe/mechframe/pull/197), [#291](https://github.com/mechframe/mechframe/pull/291), [#292](https://github.com/mechframe/mechframe/pull/292), [#293](https://github.com/mechframe/mechframe/pull/293), [#294](https://github.com/mechframe/mechframe/pull/294), [#295](https://github.com/mechframe/mechframe/pull/295), [#297](https://github.com/mechframe/mechframe/pull/297), [#300](https://github.com/mechframe/mechframe/pull/300), [#304](https://github.com/mechframe/mechframe/pull/304), [#312](https://github.com/mechframe/mechframe/pull/312) | [0077](decisions/0077-reads-make-what-the-site-names.md), [0080](decisions/0080-uploads-straight-to-the-bucket.md), [0081](decisions/0081-hook-11-uses-and-uploads.md), [0082](decisions/0082-hook-12-site-options.md), [0083](decisions/0083-media-videos.md), [0084](decisions/0084-featured-uploads-kinds-uses.md), [0115](decisions/0115-uploads-in-parts.md), [0117](decisions/0117-masters-in-parts.md) | VM Website's asks C, P1 and P2 in one contract, the main lane's (the owner, 2026-11-28: "Main lane, with C"), approved 2026-11-29 as recommended (dev plans/contracts/video-and-players.md), in eight PRs (seven in the contract, whose featured PR split in two): the kernel's uploads straight to the bucket, hook 11's uses and uploads, the site's options (hook 12), media 0.2.0's videos, discography 0.1.6's singles from a file, featured 0.2.0's players the site names, featured 0.2.1's uploads in the picker, and media 0.2.1's player. First, uploads straight to the bucket (decision 0080, amending 0054): kernel.uploads signs one browser PUT per ticket and checks what landed (#178); hook 11's uses and uploads (decision 0081): refs.py's USES says where a module that points places things, and the web slot refs.upload offers to make a module's own type from a file (#179); hook 12, the site's options (decision 0082): a module's SITE_OPTIONS type, given a value in the site's app/site/options.py and read through kernel.site_options (#183); featured 0.2.0, players the site names, the first module to take them: once VM Website names its three in app/site/options.py, Players' first admin read makes them on a fresh database with no seed (decision 0077), the public read answers each empty until then, and Players shows where each shows (#186); discography 0.1.6, a single from a file: Upload a track makes a draft single named after its file, which the job puts on the site once its stream file is made (#187); media 0.2.0, videos (decision 0083): Media's Video tab, an MP4 or WebM of up to 500 MB sent from the browser straight to the bucket after an MP4's codecs (H.264 and AAC) are checked there, its first frame kept as its own WebP poster, a poster from Images, WebVTT captions and a YouTube link, a delete held while another module places it, hook 11's media.video and Upload a video in refs.upload (#188); featured 0.2.1 (decision 0084): the picker draws Upload a track and Upload a video where it adds those types, each file added to the player's list once it's in, kinds on items, hook 11's USES so Media says where a video is placed, and VM Website's Players F1, F2 and F4 (#192); media 0.2.1, the player: useVideo in public.ts gives a site the state and controls of an uploaded video (its play, seek, captions with the cue's tags removed, sound and full screen, and onPlay for taking turns with the music) to draw its own player around (#196); and the e2e bucket (#197): the end-to-end server's storage is moto's bucket behind the site's own address, so Playwright uploads an image and a video on Media, Add video and Add track on Players, and plays the video on the harness page through useVideo, which found the Video tab's tiles not named by their visible words (media 0.2.2). The owner set the buckets' CORS on 2026-12-22 and a 72 MB video uploaded on staging, but one of about 400 MB stopped, so a big file goes in parts, each sent again when the line drops (the owner: "Build it now"; dev plans/contracts/uploads-in-parts.md): the kernel first (#291), then media 0.2.9 and downloads 0.1.9 (#292), then Players' Add video saying when the connection drops, with media 0.2.10 and featured 0.2.5 (#293), then Players' pop-ups at the board's 16px between their parts, with Upload and Search 38px, in featured 0.2.6 (#294), then a volume control for the site's own video player, media 0.2.11, from the owner's test on staging (#295), then a song of up to 500 MB, sent in parts as a video is, discography 0.1.9, from the same test, with media 0.2.12, whose next video no longer starts muted because the last one was drawn so (#297). The big video went up on staging on 2026-12-23. Then uploads that go on when their page is left, where closing the tab asks, the owner's picks of 2026-12-24: media 0.2.13, discography 0.1.11 and featured 0.2.7 (#300); then small faults from VM Website's measure of it, media 0.2.14 (#304): a captioned video's long file name breaks in its Captions row (UP6) and takes a line of its own where it can't stand beside the row's buttons (UP8), and an image that fails once its page is left is named in its note (UP7). The owner's upload test on staging passed on 2026-12-25, a computer and an iPhone; it found that Players' Add track never said the list still had to be saved, which featured 0.2.8 says at the window's top (#312). VM Website then measured the live players: all play, each rolls into the next, full screen works, and 52 of 52 playing states match the boards |
| Step 3: roster, portfolio, reactions, comments | Done | [#170](https://github.com/mechframe/mechframe/pull/170), [#171](https://github.com/mechframe/mechframe/pull/171), [#173](https://github.com/mechframe/mechframe/pull/173), [#174](https://github.com/mechframe/mechframe/pull/174), [#175](https://github.com/mechframe/mechframe/pull/175), [#177](https://github.com/mechframe/mechframe/pull/177), [#181](https://github.com/mechframe/mechframe/pull/181), [#182](https://github.com/mechframe/mechframe/pull/182), [#184](https://github.com/mechframe/mechframe/pull/184), [#190](https://github.com/mechframe/mechframe/pull/190), [#191](https://github.com/mechframe/mechframe/pull/191), [#193](https://github.com/mechframe/mechframe/pull/193), [#262](https://github.com/mechframe/mechframe/pull/262), [#331](https://github.com/mechframe/mechframe/pull/331), [#334](https://github.com/mechframe/mechframe/pull/334), [#342](https://github.com/mechframe/mechframe/pull/342), [#381](https://github.com/mechframe/mechframe/pull/381) | [0068](decisions/0068-reactions.md), [0069](decisions/0069-comments.md), [0074](decisions/0074-portfolio.md), [0075](decisions/0075-bandcamp-player.md), [0076](decisions/0076-roster.md) | The owner's order (2026-11-28): reactions then comments in the main lane, portfolio in the side lane, roster last; each contract first, for the owner. reactions 0.1.0 (#170, decision 0068): Fire, Love and Mind blown under any module's live thing through item references and the kernel's content.reactions slot, blog's posts first (blog 0.1.8); reactions 0.1.1 (#173): a count in the font's own figures and a pill's line height normal, to the Post board (VM Website's X1 and X2); comments 0.1.0 (#175, decision 0069): discussions under any module's live thing through item references and the kernel's content.comments slot, a guest's and anyone's first waiting on Comments to approve, reactions' heart on each (reactions 0.2.0), blog's posts first (blog 0.1.9), its approved comments in the post's server copy through the kernel's new page parts; portfolio 0.1.0 (#171, decision 0074): pieces by discipline with one picture, an account they're credited to and an address of their own, the Art page and Collective › Portfolio, `portfolio.piece.add` for an artist's own pieces and `portfolio.piece.manage` for every piece. The owner's call on VM Website's asks (2026-11-28): B, Bandcamp's own player in discography and embeds, in the side lane; C, uploaded video, in the main lane after comments; each contract first. Ask B (#174, decision 0075): a track with no upload or SoundCloud link plays in Bandcamp's own player, its own else its album's, pasted as Bandcamp's embed code (discography 0.1.5, embeds 0.1.2's EmbedFrame). The owner's call on VM Website's P1 and P2 (2026-11-28), Players' Upload a track and the site's own players: the main lane, with ask C, in one contract. Roster in the side lane (the main lane's call, M4o), contract first: roster 0.1.0 (#177, decision 0076), the owner's approval of 2026-11-29 keeping the disciplines as a filter: a page per member, hidden until shown, in staff's order, their work picked through item references and shown in tabs the settings name, the Collective page filtered by discipline, Collective › Members and a profile's editor, `roster.profile.edit` for a member's own page and `roster.profile.manage` for every profile. Step 3's four modules are in; it closes, as steps 1 and 2 did, with its tests: VM Website's board checks of comments and roster (cubic on #177). VM Website's board check of roster (Dev 32, 2026-11-29): its boards redrawn to roster as built, and roster 0.1.1 (#181) the rest, Members' list in the kit's card with its heads over their columns, a long name breaking in its cell, Edit the kit's small button, the notes spaced, a work row's buttons under its words on a phone, the editor's headings in the font's own line and its side column 320 px (its D1 to D4 and K3 to K6); roster 0.1.2 (#182) the fieldsets' legends the same, and `roster.public`'s reads for the site's own Collective, member pages and ring (members, member, disciplines, page); VM Website's board check of comments (Dev 30, 2026-11-29): comments 0.1.1 (#184), its section, Report dialog, Comments to approve and reply-by-email pages drawn to the boards (its C1 to C16, D1 to D7, A1 to A7, L1 to L3), another sort keeping the shown page (B1), the server copy saying what the section says (S1), the kit's TimeAgo in US order (D8), and reactions 0.2.1's heart to match (C11); VM Website's take of comments 0.1.1 (Dev 35, 2026-11-30): all closed but two, comments 0.1.2 (#190) the form note's Sign in in the note's colour and underlined 5px below (E2), More comments in the 1.55 line (E3); roster's check passed (Dev 33); VM Website's take of comments 0.1.2 (Dev 36, 2026-12-01): E3 closed, and comments 0.1.3 (#191) gives the note's Sign in the words' colour the board draws (E2); VM Website's take of comments 0.1.3 (Dev 36, 2026-12-01): E2 and E3 exact, and step 3 is done; discography 0.1.8 (#193, dev plans/contracts/discography-link-it.md, approved 2026-12-01): a credited name links to a member through item references (the Credits board's "Link it"), and release and track credits link to the member's page while they're shown; portfolio 0.1.3 (#262), VM Website's PF1 to PF3, measured before it landed and deployed there; then a new piece's editor keeps its words when a photo is added, portfolio 0.1.4 (#331), and holds still while the piece is made, 0.1.5 (#334) |
| Step 4: community | Done | [#199](https://github.com/mechframe/mechframe/pull/199), [#202](https://github.com/mechframe/mechframe/pull/202), [#214](https://github.com/mechframe/mechframe/pull/214), [#217](https://github.com/mechframe/mechframe/pull/217), [#218](https://github.com/mechframe/mechframe/pull/218), [#224](https://github.com/mechframe/mechframe/pull/224), [#233](https://github.com/mechframe/mechframe/pull/233), [#236](https://github.com/mechframe/mechframe/pull/236), [#257](https://github.com/mechframe/mechframe/pull/257), [#259](https://github.com/mechframe/mechframe/pull/259), [#260](https://github.com/mechframe/mechframe/pull/260), [#261](https://github.com/mechframe/mechframe/pull/261), [#267](https://github.com/mechframe/mechframe/pull/267), [#268](https://github.com/mechframe/mechframe/pull/268), [#281](https://github.com/mechframe/mechframe/pull/281), [#283](https://github.com/mechframe/mechframe/pull/283), [#284](https://github.com/mechframe/mechframe/pull/284), [#289](https://github.com/mechframe/mechframe/pull/289), [#309](https://github.com/mechframe/mechframe/pull/309), [#313](https://github.com/mechframe/mechframe/pull/313), [#385](https://github.com/mechframe/mechframe/pull/385) | [0078](decisions/0078-the-moderation-queue.md), [0085](decisions/0085-community.md), [0106](decisions/0106-channel-unread.md), [0107](decisions/0107-plain-words.md), [0108](decisions/0108-community-pins.md) | The side lane's (M20): community's two contracts, approved by the owner 2026-12-02 with each of twelve questions answered (dev plans/contracts/community.md, the channels, 0.1.0; community-dms.md, direct messages, 0.2.0; #199): plain DMs, threads, presence, typing, @mentions and 15-minute edits in the first release, live through Postgres LISTEN/NOTIFY, and paid channels through hook 9 (#200). First, as the owner chose, the kernel's Moderation queue (#202, decision 0078): /admin/moderation drawn to the AdminModeration board, one click with Ban asking first, Handled, the Filters card, the moderators' log with names, the Dashboard's card and Needs you item. Community 0.1.0 (#214, decision 0085), the owner's call 2026-12-03 to build now and patch later: channels read and posted by scope, replies, threads, @mentions, 15-minute edits, holds, slow mode, announcements (a blog post when its writer sends it to the community), reports to the kernel's queue, notices, and the live socket fanned out by Postgres LISTEN/NOTIFY; the Community page to the board's guest view and the Channels screen to AdminChannels. Community 0.1.2 (#218), the side lane's: VM Website's take of 0.1.0 (CM1 to CM6, CA1 to CA5) and canvas 149's signed-in states (CW1 to CW4). Community 0.1.3 (#224), the side lane's: VM Website's board patch of 0.1.2 (CM7 to CM21, CA9 to CA11), taken by VM Website, exact against canvas 154 but 0.2.0's CA5, and deployed to staging (Dev 42, de40d57, 2026-12-06). For the v1.0 gate it lacks JSON-LD on its pages, a member's 403 on each admin write and axe on /community's first view (dev plans/2026-12-06-v1-gate-evidence.md), which the side lane folds into 0.2.0. Community 0.2.0 (#233), the side lane's: direct messages to their contract and VM Website's Messages board and Community's ways in (the inbox, a conversation, blocks, Messages with its unread mark, a member's card, an Artist's page through hook 11's account pages), with the gate's three rows (JSON-LD, a member's 403 on every admin write, axe on /community's first view) and the flaky presence test fixed. Community 0.2.1 (#236), the side lane's: DM2, an @mention opening the member's card, CM3's Artist links, and VM Website's measure of 0.2.0 (CM23 to CM26, CM28 to CM35), with no one shown online across a block; measured by VM Website before it landed (Dev 45, 2026-12-08). Then, the owner's picks of 2026-12-12 and 2026-12-14, the side lane's: its browser tests hold on a busy PC (#257); community 0.3.0, unread counts per channel and a New line (#259, decision 0106); words that fit any site and US dates everywhere, SPEC 8 (#260, decision 0107, community 0.3.1 with blog 0.1.12, media 0.2.8, pages 0.1.3, campaigns 0.1.2 and social 0.1.2); and community 0.4.0, pinned messages (#261, decision 0108), measured by VM Website before it landed and deployed there. Then M33, the small faults M32 left (the owner, 2026-12-17; dev plans/done/2026-12-17-side-lane-m33-small-faults.md, its Result): community 0.4.1 (#267), Messages staying at its newest, a reply heard while a thread is first read, reactions' counts drawn with their messages and an open thread's reply count, measured by VM Website before it landed; and the kit's notes over a site's header (#268). The two left, the owner's picks: Roles' words name the pins, with nothing missed between a first read and the socket, community 0.4.2 (#281), and "Community" fits a phone's hero by the theme's own fit, 0.4.3 (#284); the kit's notes drawn over an open dialog (#283) and a note's Close giving the focus back into it (#289). VM Website measured them, and staging has them: the step is done |
| Step 5: payments, shop, downloads; the v1.0 gate and the site's launch | Next | [#207](https://github.com/mechframe/mechframe/pull/207), [#211](https://github.com/mechframe/mechframe/pull/211), [#213](https://github.com/mechframe/mechframe/pull/213), [#215](https://github.com/mechframe/mechframe/pull/215), [#216](https://github.com/mechframe/mechframe/pull/216), [#217](https://github.com/mechframe/mechframe/pull/217), [#219](https://github.com/mechframe/mechframe/pull/219), [#221](https://github.com/mechframe/mechframe/pull/221), [#222](https://github.com/mechframe/mechframe/pull/222), [#225](https://github.com/mechframe/mechframe/pull/225), [#227](https://github.com/mechframe/mechframe/pull/227), [#228](https://github.com/mechframe/mechframe/pull/228), [#231](https://github.com/mechframe/mechframe/pull/231), [#232](https://github.com/mechframe/mechframe/pull/232), [#240](https://github.com/mechframe/mechframe/pull/240), [#242](https://github.com/mechframe/mechframe/pull/242), [#245](https://github.com/mechframe/mechframe/pull/245), [#246](https://github.com/mechframe/mechframe/pull/246), [#247](https://github.com/mechframe/mechframe/pull/247), [#249](https://github.com/mechframe/mechframe/pull/249), [#250](https://github.com/mechframe/mechframe/pull/250), [#252](https://github.com/mechframe/mechframe/pull/252), [#254](https://github.com/mechframe/mechframe/pull/254), [#273](https://github.com/mechframe/mechframe/pull/273), [#274](https://github.com/mechframe/mechframe/pull/274), [#282](https://github.com/mechframe/mechframe/pull/282), [#298](https://github.com/mechframe/mechframe/pull/298), [#299](https://github.com/mechframe/mechframe/pull/299), [#310](https://github.com/mechframe/mechframe/pull/310), [#311](https://github.com/mechframe/mechframe/pull/311), [#317](https://github.com/mechframe/mechframe/pull/317), [#318](https://github.com/mechframe/mechframe/pull/318), [#320](https://github.com/mechframe/mechframe/pull/320), [#342](https://github.com/mechframe/mechframe/pull/342), [#385](https://github.com/mechframe/mechframe/pull/385) | [0079](decisions/0079-verified-names-the-address.md), [0086](decisions/0086-payments.md), [0087](decisions/0087-shop.md), [0088](decisions/0088-downloads.md), [0089](decisions/0089-shop-admin-order-actions.md), [0091](decisions/0091-spec-v1-freeze.md), [0092](decisions/0092-refs-pins.md), [0093](decisions/0093-site-leaves-account-cards.md), [0094](decisions/0094-docs-row-names-ci.md), [0097](decisions/0097-admin-any-permission.md), [0098](decisions/0098-site-account-pages.md), [0100](decisions/0100-jobs-oldest.md), [0101](decisions/0101-session-live.md), [0102](decisions/0102-kernel-dev-builds.md), [0105](decisions/0105-kernel-people.md) | The main lane's (M4v, M4w, M4x, M4y): the Marketplace's contract, approved by the owner 2026-12-02 as recommended (dev plans/contracts/marketplace.md, #207): payments 0.1.0 (Stripe's hosted Checkout, its webhook the only writer; #211, decision 0086, with the kernel's OWN_ROUTE; 0.1.1 to 0.1.4, VM Website's board parity, #213, #215, #216 and #217), shop 0.1.0 (products and variants held through checkout, rates, orders; #219, decision 0087, with the kernel's events.listeners) and 0.1.1 (Marketplace › Products, its editor and Orders to VM Website's boards, with the kernel's slot shop.order.actions; #222, decision 0089) and downloads 0.1.0 (private files granted through hook 9, downloaded by signed links; the side lane's #221, decision 0088), one PR each in that order, then the v1.0 gate after community's build. downloads 0.1.1 put Resend download links on Orders (the side lane's #225). The gate's evidence (M4z, dev plans/2026-12-06-v1-gate-evidence.md): every SPEC 16 row passes for blog, community and payments when measured but two, community's Public pages (no JSON-LD) and payments' Docs, and #227 checks the two that CI didn't, each module's coverage at 85 % and MODULE.md's eight sections, with payments 0.1.5, shop 0.1.2 and social 0.1.1; community's three gaps and the freeze itself wait (the owner's calls). shop 0.1.3 (#228) is VM Website's board check of 0.1.1: the picture and the name under one head, the foot as the kit's Accordion, an order's facts in the font's own line. downloads 0.1.2 (#231, M5a) is VM Website's board check of 0.1.1 (DA1 to DA8, then DA14 from its measure of the PR), landed on its word; DA9, a site leaving a module's account card off, is the kernel's leaveOff (#232, decision 0093). The owner's answers on the gate (M5a): K2's contract tests stay expected failures at v1.0, a Stripe test order on staging before the launch rather than the freeze, community's gaps folded into 0.2.0, and SPEC 16's Docs row reworded to name CI's check (decision 0094); the freeze (0091) still waits for the owner's word. #221's review left two kernel contracts, the side lane's, both approved as recommended: a delete can't race a new reference (#240, decision 0092: refs' pins and the deleting lock, with shop 0.1.4, featured 0.2.3, media 0.2.5 and downloads 0.1.3), and an admin page any one of several permissions opens (#242, decision 0097, with downloads 0.1.4). DA16, a site's own pages in the account's pills, is the kernel's accountPages (#246, 042c1b0d, decision 0098, the owner's pick of 2026-12-11), landed with VM Website's account-page parity (AC1, AC3, AC4, AC7, AC10, AC11, AC13 to AC15, and the step-up in the site's look) on its measure at 1440 and 390. The side lane's kernel asks, on the owner's word: auth.user.verified names the address it confirmed (#245, decision 0079, downloads 0.1.5); jobs.oldest, the oldest job of a name that may still run, so downloads keeps an erasure while an earlier delivery can still arrive (#247, decision 0100, downloads 0.1.6); kernel.session_live, so community's socket closes once its session no longer counts (#249, decision 0101, community 0.2.2); and the kernel counts its dev builds, 0.1.0-dev.1 the first, so a module names the one it needs (#250, decision 0102, with community 0.2.3, downloads 0.1.7, featured 0.2.4, media 0.2.6 and shop 0.1.5). The side lane's shop work for VM Website: shop 0.1.6 (#273, its SP10 to SP12, dev plans/contracts/shop-public-reads.md), live products for a site's own server copy and sitemap, the categories that have one, and a card's price_varies and updated_at; shop 0.1.7 with payments 0.1.6 (#274, SP13, dev plans/contracts/shop-stock-hold.md, the owner's answers of 2026-12-18), a buyer who takes Stripe's Back link ends the checkout and its stock comes back once Stripe has ended the page, and a quote line says what other checkouts hold, the site's words for it kept by the owner (2026-12-19); shop 0.1.9 (#298, SP14, dev plans/contracts/shop-guest-link.md, the owner's answer of 2026-12-24), a guest's mails open their own order by a private link; payments 0.1.7 (#310, PY14 and PY15), Connect Stripe's window names Snapshot and tests that the key can refund; downloads 0.1.10 (#311, the side lane's), the browser asks before a tab closes on an upload. Prices are in US format whatever the reader's browser says, shop 0.1.8 (#282), and an order placed on a live key before opening is called a real one, on the Marketplace's pages (#318) and in Roles (#320). On staging the owner connected Stripe, in live mode (2026-12-26); an order and its refund there are still unproven, since the site's records showed neither. The freeze (#317, decision 0091), on the owner's word of 2026-12-27: SPEC is v1.0, and blog 0.1.13, community 0.4.5 and payments 0.1.8 are stable. Left: that order and refund on staging; and the site's launch, whose own Stripe account needs its own order and refund |

## After v1.0

The rest of the Vibrant Mindz site, the module waves, the framework tools and the TypeScript port study (decision 0018, SPEC 19).

### Vibrant Mindz site, after launch · 1 of 3 done

The beat store and the apparel designer.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| Step 6: licensing, the beat store | Done | [#319](https://github.com/mechframe/mechframe/pull/319), [#327](https://github.com/mechframe/mechframe/pull/327), [#342](https://github.com/mechframe/mechframe/pull/342), [#350](https://github.com/mechframe/mechframe/pull/350), [#385](https://github.com/mechframe/mechframe/pull/385) | [0118](decisions/0118-licensing.md) | The owner, 2026-12-28: three licenses with no limits on use. 0.1.0 is the backend, 0.1.1 the admin's pages and 0.1.3 the public's; nothing sells until a lawyer's agreements are in |
| Step 7: print on demand, the apparel designer | To do |  |  |  |
| pages: VybeSite's builder, its sections, designs and layout | To do |  |  | the owner, 2026-11-21: ported after the Markdown pages (dev plans/contracts/pages.md) |

### Care: keep live sites safe · 7 of 7 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| backups | Done | [#335](https://github.com/mechframe/mechframe/pull/335), [#338](https://github.com/mechframe/mechframe/pull/338), [#339](https://github.com/mechframe/mechframe/pull/339) | [0126](decisions/0126-recovery-hook.md), [0127](decisions/0127-backups.md) | Approved by the owner, 2026-12-29. #335 is the kernel's part, which makes a restored site safe to start on. Then 0.1.0 (#338), the module's backend and the command that brings a site back, and 0.1.1 (#339), its admin page, drawn in both themes at 1440 and 390 |
| mail-log | Done | [#343](https://github.com/mechframe/mechframe/pull/343), [#344](https://github.com/mechframe/mechframe/pull/344), [#346](https://github.com/mechframe/mechframe/pull/346) | [0128](decisions/0128-mail-watch.md) | Approved by the owner, 2026-12-29. #343 is the kernel's part, which lets a module hear what became of each email. Then 0.1.0 (#344), the module and its admin page, drawn in both themes at 1440 and 390; Each module's emails have a name staff know (#346) |
| revisions | Done | [#347](https://github.com/mechframe/mechframe/pull/347), [#349](https://github.com/mechframe/mechframe/pull/349), [#352](https://github.com/mechframe/mechframe/pull/352), [#353](https://github.com/mechframe/mechframe/pull/353), [#354](https://github.com/mechframe/mechframe/pull/354), [#355](https://github.com/mechframe/mechframe/pull/355), [#363](https://github.com/mechframe/mechframe/pull/363) | [0134](decisions/0134-versions-and-a-trash.md) | Approved by the owner, 2026-12-29: every save keeps the version before it, and a delete waits 30 days in a trash with Undo. Six PRs: the kernel's part (#347), blog and pages (#349), shop, portfolio and roster (#352), discography and dishes (#353), episodes, swap-picker, nutrition-facts and campaigns (#354), and the module template (#355); Trash and History look as they were drawn (#363) |
| snag-list | Done | [#379](https://github.com/mechframe/mechframe/pull/379) | [0160](decisions/0160-tools-over-the-page.md) | Rated a must by the owner, 2026-12-30, and picked to be built next on 2026-12-31 (dev plans/contracts/snag-list.md): staff press what's wrong on the live page and say why, the spot and the screen are kept, and what's fixed is looked at once more before it's done. With it, the slot site.tools. On no site yet |
| site-watch | Done | [#384](https://github.com/mechframe/mechframe/pull/384) | [0165](decisions/0165-site-watch.md) | Rated Must by the owner, 2026-12-30, and picked to be built next, 2027-01-01 (dev plans/contracts/site-watch.md): run on one site, it opens another's pages every five minutes, tries its forms and checkout each hour with nothing kept, and emails when something breaks, and when a certificate or a domain is about to run out. With it, hook 18, a form tried for real with nothing kept, filled by contact, campaigns and shop. On no site yet |
| test-copy | Done | [#390](https://github.com/mechframe/mechframe/pull/390) | [0168](decisions/0168-test-copy.md) | Rated by the owner, 2026-12-30, and picked with the roadmap's next modules, 2027-01-02 (dev plans/contracts/test-copy.md): a private copy of a live site to try an update on, its content real, its people made up before anything leaves the live server, and its mail and payments off. With it, hook 21, and every module that keeps something about people says what becomes of it. A command, never a button. On no site yet |
| error-desk | Done | [#386](https://github.com/mechframe/mechframe/pull/386) | [0166](decisions/0166-error-desk.md) | Rated by the owner, 2026-12-30, and picked to be built next, 2027-01-01 (dev plans/contracts/error-desk.md): what breaks in a visitor's browser, one row an error however often, with its page, its browser and its line of code, and nothing that says who. With it, hook 20, and a new site's build makes source maps that are never served. On no site yet |

### Kit: the parts modules share · 4 of 16 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| item-picker | Done | [#376](https://github.com/mechframe/mechframe/pull/376), [#381](https://github.com/mechframe/mechframe/pull/381) | [0155](decisions/0155-item-picker.md) | Rated a must by the owner, 2026-12-30 (dev plans/contracts/item-picker.md): one search over every kind of thing a place takes. The eight windows modules had built are gone. On no site yet |
| sort-list | Done | [#376](https://github.com/mechframe/mechframe/pull/376), [#381](https://github.com/mechframe/mechframe/pull/381), [#385](https://github.com/mechframe/mechframe/pull/385) | [0156](decisions/0156-sort-list.md) | Rated a must by the owner, 2026-12-30 (dev plans/contracts/sort-list.md): rows put in order by finger, mouse or keyboard. The four lists modules had built are gone, and a phone can drag them. On no site yet |
| upload-box | Done | [#376](https://github.com/mechframe/mechframe/pull/376), [#381](https://github.com/mechframe/mechframe/pull/381) | [0157](decisions/0157-upload-box.md) | Rated a must by the owner, 2026-12-30 (dev plans/contracts/upload-box.md): files dropped, pasted or photographed, and one bar for how far each has got. The four bars modules had built are gone. On no site yet |
| date-picker | Done | [#376](https://github.com/mechframe/mechframe/pull/376) | [0158](decisions/0158-date-picker.md) | Rated a must by the owner, 2026-12-30 (dev plans/contracts/date-picker.md): a day or a time from plain choices, always saying whose time zone. Sixteen fields in twelve modules moved to it. On no site yet |
| menus-tips | To do |  |  |  |
| charts | To do |  |  |  |
| calendar-view | To do |  |  |  |
| visual-editor | To do |  |  |  |
| motion | To do |  |  |  |
| shelf | To do |  |  |  |
| zoom-viewer | To do |  |  |  |
| moving-backgrounds | To do |  |  |  |
| countdown | To do |  |  |  |
| waveform-editor | To do |  |  |  |
| bracket | To do |  |  |  |
| print-view | To do |  |  |  |

### Wave 1: foundations every site uses · 4 of 23 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| forms | To do |  |  |  |
| bot-shield | To do |  |  |  |
| consent | To do |  |  |  |
| analytics-adapters | To do |  |  |  |
| privacy-center | To do |  |  |  |
| legal | To do |  |  |  |
| security-center | To do |  |  |  |
| account-center | To do |  |  |  |
| site-search | To do |  |  |  |
| redirects | Done | [#377](https://github.com/mechframe/mechframe/pull/377) | [0154](decisions/0154-old-addresses.md) | Rated Must by the owner, 2026-11-13, and moved up for the first launch (dev plans/contracts/redirects.md): where each old address went, one at a time or as a pasted list, what's wrong with each, and which addresses are asked for and lead nowhere. With it, hook 17, and OLD_SITE_HOSTS for a site that changed its name. On no site yet |
| data-grid | To do |  |  |  |
| import-export | To do |  |  |  |
| command-palette | To do |  |  |  |
| setup-wizard | To do |  |  |  |
| image-pipeline | To do |  |  |  |
| ai-gateway | To do |  |  |  |
| seo | Done | [#366](https://github.com/mechframe/mechframe/pull/366) | [0149](decisions/0149-seo-module.md) | Rated Must by the owner, 2026-12-29 (dev plans/contracts/seo.md): how every page looks on Google and when it's shared, what's missing and where it's fixed, and a share picture for a page with none. With it, the kernel lets a module read the site as a visitor gets it. On no site yet |
| link-check | Done | [#373](https://github.com/mechframe/mechframe/pull/373) | [0150](decisions/0150-outside-addresses-and-link-check.md) | Rated Must by the owner, 2026-12-29 (dev plans/contracts/link-check.md): the links that go nowhere, the pictures that won't load and the videos and songs that stopped playing, which pages they're on and what puts each right. With it, the kernel's guard for asking an address a person typed. On no site yet |
| site-remote | To do |  |  |  |
| feeds | Done | [#378](https://github.com/mechframe/mechframe/pull/378) | [0161](decisions/0161-feeds.md) | Rated Must by the owner, 2026-12-30, and picked to be built next, 2026-12-31 (dev plans/contracts/feeds.md): what's new on the site as RSS, everything at /feed and one feed for each module that publishes, with nothing for them to write; a switch for each kind, and a post whole or its description alone. With it, hook 19, a file a module makes at an address of its own. On no site yet |
| content-collector | To do |  |  |  |
| phone-app | To do |  |  |  |
| glossary | To do |  |  |  |

### Food: beside wave 1 · 3 of 8 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| dishes | Done | [#323](https://github.com/mechframe/mechframe/pull/323), [#324](https://github.com/mechframe/mechframe/pull/324), [#330](https://github.com/mechframe/mechframe/pull/330) | [0124](decisions/0124-dishes.md), [0125](decisions/0125-ref-caution-and-changed.md) | Built for a site that asked, 2026-12-29, not on the roadmap before (dev plans/contracts/dishes.md): each dish a private draft until someone signs it off, and no amounts anywhere. The kernel's part lets an item carry a caution, such as an allergen line, and say when it changed (#323) |
| nutrition-facts | Done | [#326](https://github.com/mechframe/mechframe/pull/326), [#385](https://github.com/mechframe/mechframe/pull/385) | [0123](decisions/0123-nutrition-facts.md) | Built for a site that asked, 2026-12-29, not on the roadmap before (dev plans/contracts/nutrition-facts.md): what's in one serving, typed in by staff and rounded for visitors as the US label rounds |
| swap-picker | Done | [#329](https://github.com/mechframe/mechframe/pull/329), [#336](https://github.com/mechframe/mechframe/pull/336) | [0122](decisions/0122-swap-picker.md) | Built for a site that asked, 2026-12-29, not on the roadmap before (dev plans/contracts/swap-picker.md): a visitor picks one of 2 to 6 choices, and its picture, words and allergen line change with it |
| allergy-filter | To do |  |  |  |
| pantry | To do |  |  |  |
| label-check | To do |  |  |  |
| made-it | To do |  |  |  |
| kitchen-converter | To do |  |  |  |

### Wave 2a: sell more · 2 of 17 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| chargebacks | Done | [#375](https://github.com/mechframe/mechframe/pull/375), [#381](https://github.com/mechframe/mechframe/pull/381), [#385](https://github.com/mechframe/mechframe/pull/385) | [0153](decisions/0153-chargebacks.md), [0164](decisions/0164-say-what-happened.md) | Rated Must by the owner, 2026-12-30, ahead of its wave (dev plans/contracts/chargebacks.md): what a buyer's bank takes back closes by itself in shop, downloads and licensing, and opens again after a win; the module shows what the bank wants, by when, and puts the proof in Stripe as a draft. With it, hook 16, proof of a sale. On no site yet |
| memberships | To do |  |  |  |
| credits | To do |  |  |  |
| discounts | To do |  |  |  |
| drops | To do |  |  |  |
| tips | To do |  |  |  |
| shipping | To do |  |  |  |
| pricing-table | To do |  |  |  |
| waitlist | To do |  |  |  |
| bundles | To do |  |  |  |
| returns | To do |  |  |  |
| gift-cards | To do |  |  |  |
| loyalty | To do |  |  |  |
| product-feeds | To do |  |  |  |
| download-codes | Done | [#382](https://github.com/mechframe/mechframe/pull/382) | [0163](decisions/0163-download-codes.md) | Rated Must by the owner, 2026-12-30, and picked to be built next, 2026-12-31 (dev plans/contracts/download-codes.md): a code on a CD, a tag or a card, and whoever has it gets the files, with no account. With it downloads 0.1.16, which hands files out for other modules. On no site yet |
| stock-room | To do |  |  |  |
| auctions | To do |  |  |  |

### Wave 2b: fans and community · 1 of 15 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| profiles | To do |  |  |  |
| follows | To do |  |  |  |
| feed | To do |  |  |  |
| groups | To do |  |  |  |
| polls | To do |  |  |  |
| bookmarks | To do |  |  |  |
| reviews | To do |  |  |  |
| submissions | To do |  |  |  |
| open-calls | To do |  |  |  |
| galleries | Done | [#368](https://github.com/mechframe/mechframe/pull/368) | [0151](decisions/0151-galleries.md) | Rated a must by the owner, 2026-12-29, and brought forward (dev plans/contracts/galleries.md): photo albums by event at /photos, eighty photos uploaded at once in the order of their names, captions, and a full-screen view. On no site yet |
| contests | To do |  |  |  |
| live | To do |  |  |  |
| rooms | To do |  |  |  |
| giveaways | To do |  |  |  |
| find-a-time | To do |  |  |  |

### Wave 2c: music and media · 1 of 21 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| episodes | Done | [#325](https://github.com/mechframe/mechframe/pull/325), [#337](https://github.com/mechframe/mechframe/pull/337) | [0121](decisions/0121-episodes.md) | Built for a site that asked, 2026-12-29, not on the roadmap before (dev plans/contracts/episodes.md): a page for each YouTube video, with nothing from YouTube until Play |
| video | To do |  |  |  |
| radio | To do |  |  |  |
| podcast | To do |  |  |  |
| music-import | To do |  |  |  |
| press-kit | To do |  |  |  |
| short-links | To do |  |  |  |
| social-feeds | To do |  |  |  |
| transfer | To do |  |  |  |
| listening-party | To do |  |  |  |
| stem-player | To do |  |  |  |
| visualizer | To do |  |  |  |
| splits | To do |  |  |  |
| flyer-maker | To do |  |  |  |
| mix-notes | To do |  |  |  |
| release-planner | To do |  |  |  |
| sample-pads | To do |  |  |  |
| transcripts | To do |  |  |  |
| certificates | To do |  |  |  |
| screens | To do |  |  |  |
| site-widgets | To do |  |  |  |

### Wave 3a: agency handoff · 0 of 14 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| migrate | To do |  |  |  |
| invoices | To do |  |  |  |
| client-portal | To do |  |  |  |
| white-label | To do |  |  |  |
| onboarding-tours | To do |  |  |  |
| crm | To do |  |  |  |
| reports | To do |  |  |  |
| email-builder | To do |  |  |  |
| announcements | To do |  |  |  |
| editorial-calendar | To do |  |  |  |
| API keys (K2 step 10, part B) | To do | [#251](https://github.com/mechframe/mechframe/pull/251) |  | Wait for the first thing that needs one, the roadmap's zapier, public-api or agent-ready (the owner, 2026-12-12). Their design is the contract's part B; the contract suite keeps its 3 API-key cases as expected failures at v1.0 |
| zapier | To do |  |  |  |
| approvals | To do |  |  |  |
| claims-check | To do |  |  |  |

### Wave 3b: service businesses · 2 of 12 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| maps | To do |  |  |  |
| booking | To do |  |  |  |
| events | To do |  |  |  |
| directory | To do |  |  |  |
| recipes | To do |  |  |  |
| google-business | To do |  |  |  |
| sms | To do |  |  | Provider chosen at this wave |
| estimator | To do |  |  |  |
| review-requests | Done | [#371](https://github.com/mechframe/mechframe/pull/371) | [0152](decisions/0152-review-requests.md) | Rated a must by the owner, 2026-12-29, and brought forward without google-business (dev plans/contracts/review-requests.md): one email asking a customer for a review a few days after the work is done, the same for everybody. Nothing goes out until a site's owner switches it on. On no site yet |
| cook-mode | To do |  |  |  |
| hours | Done | [#380](https://github.com/mechframe/mechframe/pull/380) | [0162](decisions/0162-hours.md) | Rated Must by the owner, 2026-12-30, and picked to be built next, 2026-12-31 (dev plans/contracts/hours.md): when a place is open, this minute, on holidays and on the day that doesn't go to plan, for people and for search engines, in the place's own time zone. On no site yet |
| services | To do |  |  |  |

### Wave 4: software products · 1 of 14 done

docs/plans/module-roadmap.md

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| license-keys | To do |  |  |  |
| release-channels | To do |  |  |  |
| beta-program | To do |  |  |  |
| crash-reports | To do |  |  |  |
| preset-exchange | To do |  |  |  |
| docs | Done | [#360](https://github.com/mechframe/mechframe/pull/360) | [0146](decisions/0146-docs-module.md) | Picked by the owner, 2026-12-30, ahead of its wave, as the first piece of MechFrame's public site (dev plans/contracts/docs.md): guides as Markdown files in the site's repo, checked as it starts, at /docs with a menu, search and code to copy. Not built: the public site's own guides, a page for each module, its header, home and dark theme |
| faq | To do |  |  |  |
| changelog | To do |  |  |  |
| wiki | To do |  |  |  |
| helpdesk | To do |  |  |  |
| public-api | To do |  |  |  |
| orgs | To do |  |  |  |
| enterprise-sso | To do |  |  |  |
| status-page | To do |  |  |  |

### Wave 5: AI layer · 0 of 5 done

docs/plans/module-roadmap.md

To do: `semantic-search`, `concierge`, `agent-ready`, `prompts`, `ai-studio`.

### Framework tools · 2 of 8 done

When each lands is in docs/plans/module-roadmap.md.

| Step | Status | PRs | Decisions | Note |
| --- | --- | --- | --- | --- |
| provenance-scan and quality-gate | To do |  |  | During v1 extraction |
| visual-regression and catalog-site | To do |  |  | After wave 1 |
| Sites take updates by themselves, a test site first (fleet's first half) | In review | [#341](https://github.com/mechframe/mechframe/pull/341), [#345](https://github.com/mechframe/mechframe/pull/345), [#348](https://github.com/mechframe/mechframe/pull/348), [#358](https://github.com/mechframe/mechframe/pull/358) | [0129](decisions/0129-upgrade-modules.md), [0130](decisions/0130-what-an-update-touches.md), [0131](decisions/0131-the-nightly-update.md), [0132](decisions/0132-released.md), [0133](decisions/0133-joined-files.md) | The approach approved by the owner, 2026-12-30. Five parts (dev plans/contracts/site-updates.md): one command for the kernel and every module, then what an update touches and migrations that only add, then a site's own nightly update, which goes back by itself when its pages stop answering, and the branch released, what a test site ran well for a day. Then what a dry run on a real site found: two changes to one file in places apart are joined (decision 0133), and the job keeps the newest five of its copies of the database (decision 0131, point 9). The tries on the test site all passed, 2026-12-30: a normal one, one that couldn't start, one that broke a page and was put back, and a database restored from the job's copy. The test site takes a change to the design or money with nobody asked (decision 0132, point 7). The test site's address is in, and the hours count: a version moves to `released` after 20 good ones there. Left: the first version to get that far, and each site switched on by its owner |
| An MCP server, so an AI tool builds and keeps sites | Done | [#351](https://github.com/mechframe/mechframe/pull/351) | [0145](decisions/0145-mcp-server.md) | Approved by the owner, 2026-12-30, for their own sites first (dev plans/contracts/mcp-server.md): seven tools over the CLI, on a download of MechFrame it keeps itself, each change planned first. Nothing is published |
| Light and dark on one site, and Machined Light's dark twin | Done | [#365](https://github.com/mechframe/mechframe/pull/365) | [0148](decisions/0148-light-and-dark.md) | The owner asked for a dark version of MechFrame's public site, 2026-12-30. The theme machined-dark, from its dark drawings, and the choice itself: a site names both themes, a visitor gets what their device asks for until they press the button, and the choice stays in their browser. mechframe twin turns it on, and a site that doesn't is as it was |
| A way out of the site's emails that always works | In review | [#374](https://github.com/mechframe/mechframe/pull/374) | [0159](decisions/0159-ways-out.md) | Found by the review of review-requests (#371; dev plans/contracts/ways-out.md): unsubscribe and Stop answer while their module is switched off, and an email still in the queue is asked about once more before it goes. The newsletter, review requests, guests' replies and the kernel's own notices |
| theme-generator, and the rest of fleet | To do |  |  | Wave 3a |
| platform-bridge | To do |  |  | After wave 5 |

### TypeScript port study · 0 of 3 done

After the first real site ships (SPEC 19).

Later: `Port one small module to a TypeScript backend, judged by the same contract tests`, `Measure the effort and what the contract tests caught`, `Record the call in a decision`.
