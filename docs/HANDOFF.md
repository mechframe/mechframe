# Handoff

Overwritten every session. This one: 2026-12-06 to 07, Claude Code on the owner's machine, session M4z, the main lane (one context compaction partway through).
- **Landed:** #227, the v1.0 gate's two CI checks with payments 0.1.5, shop 0.1.2 and social 0.1.1 (d9bc157); #228, shop 0.1.3, VM Website's board check of 0.1.1 (b7157bd). The side lane landed #225, downloads 0.1.1 (6899d1b), and #229, account pages with roster 0.1.4 (d9ef5fa).
- **Open:** nothing but this docs PR. Dependabot's #226 is closed, its setup-node bump taken in #227.
- **`main`** holds #229 on #228 on #227 on #225, then this docs PR (#230). Progress is 85% (53 of 62). The v1.0 gate's evidence is written; the freeze is the owner's word.

## State

- **The v1.0 gate** (SPEC 19, decision 0005): `dev plans/2026-12-06-v1-gate-evidence.md`. Every SPEC 16 row passes for blog 0.1.10, community 0.1.3 and payments when measured but two: community's Public pages still fails (no JSON-LD on its pages), and payments 0.1.4's Docs failed (no "Source and license", added in 0.1.5, #227). Two rows weren't checked in CI for any module, and #227 checks them:
  - **Each module's coverage:** pyproject's coverage source gains `modules` (tests, migrations, the template and scaffolds left out; `include_namespace_packages`, so a backend file no test imports counts), and `tools.module_coverage` holds each built module to 85 % of its lines from CI's `coverage.json`. On #227's run every module is over 85 %; the lowest are shop 92.08, downloads 92.64 and comments 92.53.
  - **`MODULE.md`'s eight sections** (SPEC 17), checked by `tools.validate_schemas`, outside code fences as CommonMark reads them; a PR changing only a `MODULE.md` runs the Python job.
  - **Folded in:** payments 0.1.5 (Source and license; the settings route's 401 and 403 tested), shop 0.1.2 (Source and license; `shop.spec.ts`'s race with downloads' spec), social 0.1.1 (all eight sections), setup-node 7.2.0 (Dependabot's #226).
  - **Left for the side lane:** community's three gaps (JSON-LD on its pages, a member's 403 on each admin write, axe on `/community`'s first view), in 0.2.0 or a 0.1.4 first: the owner's call.
- **shop 0.1.3 (#228):** VM Website's SP5 (the picture and the name in one cell under one head, Product), SP9 (the foot as the kit's Accordion) and SO2 (an order's facts in the font's own line), then SO6 and SO7 from its measure of the PR (the order's number and item line in the font's own line), measured in `boards.spec.ts` at 1440 and 390. It landed on VM Website's word after its second measure (the owner: "Measure before merge"); SP5's last difference, the board's colspan, went to the board (the owner: "Redraw board to one cell"). VM Website's record: `C:\DEV\VM Website\dev plans\2026-12-06-take-shop-011.md` (read only).
- **downloads 0.1.2 is next** (VM Website's board check of downloads 0.1.1, DA1 to DA9: `C:\DEV\VM Website\dev plans\2026-12-07-downloads-012-ask.md`). The side lane handed `modules/downloads/` to the main lane until it lands. DA9 asks for a way to leave downloads' account card off, a site option of downloads' own (hook 12). The owner wants it measured before merge ("Measure first"): it lands on VM Website's word. Left from downloads 0.1.0 (#221): `GET /mine` answers every purchase, not a cursor page as SPEC asks of lists, for 0.1.2 to page or to keep as a Known limit.
- **The side lane** landed hook 11's third part, account pages (#229, d9ef5fa: `refs.py`'s `PAGES`, `kernel.refs.pages`, decision 0090), with roster 0.1.4 filling it, for DM1, an Artist's card linking their roster page. The owner approved its contract (`dev plans/contracts/account-pages.md`) as written on 2026-12-07; SPEC 6, 7 and the change log changed with it. Next it builds community 0.2.0, direct messages.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **Step 4** is measured and deployed by VM Website (community 0.1.3, Dev 42).

## Next

1. **Main lane:** `dev plans/2026-12-07-next-session-m5a-downloads-and-gate.md`: downloads 0.1.2 (DA1 to DA9); the owner's word on the gate's questions; then K2's steps 9 to 11 (decision 0029: 9 and 11 before the site's launch; step 10's invites were due before the site's step 4, which went out without them, so their timing is the owner's call, and its API keys come after), contract first and only on the owner's word.
2. **Side lane:** `dev plans/2026-12-07-side-lane-account-pages-and-dms.md`: community 0.2.0 with the gate's community gaps (account pages are in, #229).
3. **VM Website** takes shop 0.1.3, and measures downloads 0.1.2 before it lands.

## Open questions for the owner

- **The v1.0 gate** (the evidence's "For the owner"): the freeze (decision record 0091, kept for it, and SPEC's change log), only on your word; the 19 auth contract tests for K2's steps 9 to 11 staying expected failures at v1.0; a Stripe test order on staging before the freeze; community's gaps in 0.2.0 or a 0.1.4 first; whether `mechframe check` names a copied `MODULE.md` missing a section (SPEC section 12).
- **K2's steps 9 to 11** (decision 0029): start now, contract first? Steps 9 and 11 come before the site's launch. Step 10's invites were due before the site's step 4, which is deployed without them: still wanted, and before the launch? (roster's "Invite an artist" waits on them.) Its API keys come after.
- **The side lane's two kernel asks:** `auth.user.verified` carrying the address it confirmed, and a way to read a listener's oldest queued job.
- **A public `is_live` for modules** (a kernel contract change): community's socket can't read the kernel's private session lifetimes (#214).
- **Two kernel contracts downloads 0.1.0 left (#221):** hook 11's delete and a new reference to the same thing can both commit (read, not locked), for media, featured and downloads alike; the kernel's admin routes and nav entries name one permission, so a role with only `downloads.access.manage` can't open Downloads ("any of" would let it).
- **Community's open items (#218):** CM3's Artists aren't links yet (account pages, #229, now make the link possible); two Vibrant Mindz phrases drawn in every theme.
- **Guest erasure (#219), for you to confirm:** a guest's checkout still pending at erasure keeps the buyer's details once paid (shop's Known limits).
- **Stripe:** test keys on staging and the webhook endpoint in Stripe's dashboard. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (each `node_modules` junction needs `cmd /c rmdir` first) and the ledger's old assets. `.claude/worktrees/featured-f5-f6-players-44be67`, the side lane's, is detached at d9ef5fa since #229 landed (the next side lane may reuse it); `roster-contract-owner-a7eeaa` belongs to neither lane.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions".

## Notes

- **IDs:**
  - **Main lane:** used none. It has 0091 (the freeze's record) and 0093, and `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003` and `downloads_0002` (with downloads 0.1.2).
  - **Side lane:** 0090 is account pages'. It has 0079 and 0092, and `community_0002`, `community_0003`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **Traps met:**
  - Coverage leaves a never-imported file out of the report when its folder isn't a package (a module's folder, its `backend/`): `include_namespace_packages`.
  - PowerShell drops the double quotes inside an argument to a native command: a GraphQL query with string literals breaks; pass them as variables (`-f o=mechframe`).
  - `Tee-Object` writes a BOM a Python reader then sees: read with `utf-8-sig`.
  - Black splits a long condition across lines, so a mutant made by replacing one line of text misses it: cut whole lines in a Python script.
  - A Playwright `.mf-table` locator is the `<table>` itself; looking for a `table` inside it times out.
  - Other projects' builds and suites at 100 % CPU starved the e2e server, whose start passed Playwright's 120 s twice. A throwaway config with a longer `webServer.timeout` worked, but it must keep the repo config's `testIgnore`, or it runs the worktrees' stale specs.
  - A web font's `line-height: normal` is the font's own line (23px for 18px Big Shoulders, 18px for 14px Geist): what a board draws where its CSS sets no line-height.
- **Still true:** no full local suite before a push; CI's full suite (about 20 minutes) gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe. Its fake's keys are made-up strings split in two so no scanner reads them as real.
