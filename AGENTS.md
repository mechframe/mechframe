# AGENTS.md: MechFrame (same rules as CLAUDE.md)

The binding directives are in `C:\DEV\CLAUDE.md` and `C:\DEV\DIRECTIVES.md`, which Claude Code loads for every folder under `C:\DEV`. This file is the project map. Where the two differ, this file wins. `AGENTS.md` holds the same text for other agents.

## Identity

- **What:** MechFrame, a library of reusable website modules (auth, blog, chat, payments, community, media and more) that any AI agent copies into a site's repo and wires together from a short brief.
- **Owner:** VybeCode Software (VybeCod.ing / Vibrant Mindz).
- **Not:** a hosted platform, a WordPress-style CMS, or a package registry. Modules are copied in at build time (decision 0002).
- **Path:** `C:\DEV\AI-DevKit`. **Remote:** `https://github.com/mechframe/mechframe` (decision 0034), **public** (decision 0011). Never commit secrets, client material or private notes; private notes go in `docs/private/` (gitignored).
- **The contract:** `SPEC.md`. Every module, the kernel and the CLI follow it. Read the sections you touch before every change.

## Current state (2026-12-30, M5l)

- **v1.0 is at 93%** (58 of 62 steps). The first site's staging is VM Website's (https://vybesite.com). Work runs in the owner's claude.ai project since 2026-12-29, a thread for each piece.
  - **The kernel is done**, K0 to K5 (#1 to #96). K2's step 9, outside sign-in, closed on staging in M5h: Google, Discord and GitHub each signed in there with the owner's keys (#235, #272, #275, #280, #285, #287; decisions 0095, 0111 to 0113; `dev plans/contracts/k2-oauth.md`); GitHub's keys were then cleared, the owner's call. Apple and Microsoft are set aside (decision 0114). Step 11, deleting an account after a 14-day grace, is in (#241, decision 0096; `dev plans/contracts/k2-lifecycle.md`). Step 10's invites are in (#251, #253, decision 0099; `dev plans/contracts/k2-invites-and-keys.md`); its API keys wait for the first thing that needs one, after v1.0.
  - **The kernel is `0.1.0-dev.15`** and SPEC 1.9 (decision 0102): a change to the kernel's contract steps the build in its own PR, and a module names the build it needs.
  - Modules read accounts and roles through `kernel.people`, and none names a kernel table (#252, #254, decision 0105; `tests/test_private_tables.py` holds it).
  - `mechframe upgrade kernel` is in (#111, #114; decision 0053), and one command takes the kernel and every module (#341, decision 0129). **A site can update itself at night** once its owner turns that on (#341, #345, #348; decisions 0130 to 0133; `dev plans/contracts/site-updates.md`): it holds what touches its design, settings or money, as `updates.json` says.
  - **An MCP server, `mechframe mcp`,** lets an AI tool make and keep sites through the CLI (#351, decision 0145; `dev plans/contracts/mcp-server.md`), for the owner's own sites first: nothing is published.
  - It takes uploads straight to the bucket, `kernel.uploads` (#178, decision 0080), a file over 16 MB in parts, each sent again when the line drops (#291, decision 0115; `dev plans/contracts/uploads-in-parts.md`).
  - A module's `schemas.py` may name `OWN_ROUTE` settings, saved only by its own routes (#211, decision 0086).
  - `events.listeners(name)` names the modules that hear an event (#219, decision 0087).
  - The slot `shop.order.actions`, drawn by `OrderActionParts`, puts other modules' actions on an order (#222, decision 0089).
  - A site leaves a module's account card off with `defineSite`'s `leaveOff: { "account.section": [ids] }` (#232, decision 0093), and puts its own pages in the account's pills with `accountPages` (#246, decision 0098; the account pages drawn to VM Website's boards, measured by it).
  - **The sign-in pages** are VM Website's Auth board, with PF4's admin menu order (#265), to `dev plans/contracts/signin-pages.md` (#266): a site's own mark, art, words and footer, `defineSite`'s `signIn` (#270, decision 0103); a Name, the news box and Send it again at sign-up (#271, decision 0104); Continue with Google and Connected accounts (#272, decision 0111).
  - **Settings › Sign-in** is the owner's page for a provider's keys (#275), built like Settings › AI's key card; VM Website has taken it, and its AdminSignIn board draws it now.
- **Hooks:** 1 to 8 (#97 to #110, decision 0052); 9, entitlements (#200, decision 0052's item 12: `entitlements.py`'s `GRANTS`, `kernel.require_access`, `entitlements.check` and `granted`, `GET /api/kernel/access`, `useAccess`); 11, item references, with its uses, uploads and account pages (#153, #179, #229; decisions 0072, 0081 and 0090); 12, the site's options (#183, decision 0082); 13, a restored site settles before it starts (#335, decision 0126); 14, what became of each email (#343, decision 0128); and 15, versions and a 30-day trash (#347, #349, #352 to #355, decision 0134). Profile tabs wait until just before wave 2b.
- **Modules built:**

  | Modules | Versions |
  | --- | --- |
  | media | 0.2.16 |
  | pages, blog, contact | 0.1.4, 0.1.14, 0.1.3 |
  | embeds, campaigns, discography | 0.1.3, 0.1.8, 0.1.12 |
  | audio-player, featured, social | 0.1.2, 0.2.8, 0.1.2 |
  | reactions, portfolio, comments, roster | 0.2.2, 0.1.7, 0.1.7, 0.1.6 |
  | payments, shop, downloads | 0.1.10, 0.1.13, 0.1.11 |
  | community, licensing | 0.4.6, 0.1.3 |
  | episodes, dishes, nutrition-facts, swap-picker | 0.1.2, 0.1.2, 0.1.1, 0.1.2 |
  | backups, mail-log | 0.1.2, 0.1.0 |

  Each one's `MODULE.md` (SPEC 17's eight sections, checked in CI) and `CHANGELOG.md` say what it does, and `catalog.json` indexes them. CI holds each module's backend to 85 % of its lines (`tools.module_coverage`, #227). The Vibrant Mindz scaffolds wait as `modules/_<id>/`. discography 0.1.8, "Link it" (#193, the side lane's), links a credited name to a roster member through hook 11.
- **The first real site** is the new Vibrant Mindz site (`docs/plans/vibrant-mindz-module-plan.md`):
  - It's built in its own session (`C:\DEV\VM Website`) from MechFrame's `main`. Its checks against the boards send items here, with the owner's calls relayed.
  - Its steps 1 to 3 are done, and the player passed its iPhone Safari check (the owner, 2026-12-26: "Plays on both").
- **Step 2b is done** (`dev plans/contracts/video-and-players.md`, asks C, P1 and P2).
  - **In:** #178, #179, #183, #186 to #188, #192, #196 and #197; then what the owner's uploads on staging found: files in parts (#291, #292, #293), Players' pop-ups (#294), a volume control (#295), a song of up to 500 MB (#297, decision 0117; `dev plans/contracts/masters-in-parts.md`), and a song or video that goes on uploading while other admin pages are used in the same tab, where closing or reloading the tab asks (#300, ec326bcd, on VM Website's measure: media 0.2.13, discography 0.1.11, featured 0.2.7); and small faults from that measure (#304, c6c2bf70, media 0.2.14): a captioned video's long file name breaks in its Captions row (UP6) and takes a line of its own where it can't stand beside the row's two buttons (UP8), and an image that fails once its page is left is named in its note (UP7).
  - **Closed on staging** (2026-12-26): the owner's uploads passed on a computer and an iPhone, and VM Website measured the live states. The one fault found is #312, featured 0.2.8 (UP9): a player's add window says at its top that nothing is saved until Done, then Save and go live.
- **Step 5, the Marketplace,** to its approved contract (`dev plans/contracts/marketplace.md`), has every module in:
  - payments 0.1.0 (#211, decision 0086), with 0.1.1 to 0.1.4, VM Website's board parity (#213, #215, #216, #217); 0.1.7 (#310, PY14 and PY15), Connect Stripe's window names Snapshot and tests that the key can refund;
  - shop 0.1.0 (#219, decision 0087), products held through checkout, orders and rates; 0.1.1 (#222, fbeba62, decision 0089), Marketplace › Products, its editor and Orders to VM Website's boards; 0.1.3 (#228, b7157bd), VM Website's board check of 0.1.1;
  - downloads 0.1.0 (#221, 99c0388, decision 0088), the side lane's: private files granted through hook 9, by signed links; 0.1.1 (#225, 6899d1b), Resend download links on Orders; 0.1.2 (#231, d639173), VM Website's board check of 0.1.1 (DA1 to DA8 and DA14; DA9 is the kernel's #232); 0.1.3 with shop 0.1.4, featured 0.2.3 and media 0.2.5 (#240, 35753a16, decision 0092), the side lane's: a delete can't race a new reference (`refs.find(pin=True)`, `refs.uses(deleting=True)`).
  - shop 0.1.6 (#273), the side lane's: VM Website's SP10 to SP12, shop's public reads (`dev plans/contracts/shop-public-reads.md`); shop 0.1.7 with payments 0.1.6 (#274), SP13: Stripe's Back link ends the checkout and gives its stock back (`dev plans/contracts/shop-stock-hold.md`); shop 0.1.8 (#282), prices in US format; shop 0.1.9 (#298), SP14: a guest's mails open their own order (`dev plans/contracts/shop-guest-link.md`); and discography 0.1.10 (#299), SP15: a release's id on its public card and page; downloads 0.1.10 (#311), the browser asks before a tab closes on an upload.
  - **Stripe on staging is live, real money** (the owner's choice): connected 2026-12-26, with no order placed yet (the owner, 2026-12-27), so checkout and refunds there are unproven. The owner places and refunds one before the launch, and again on the launch's own Stripe account. An agent never places either, and never opens the shop.
- **The v1.0 gate** (SPEC 19, decision 0005): the evidence is `dev plans/2026-12-06-v1-gate-evidence.md`, with the owner's answers (2026-12-07): K2's contract tests stay expected failures at v1.0; a Stripe test order on staging before the launch, not the freeze; community's three gaps in 0.2.0 (#233); SPEC 16's Docs row names CI's check (decision 0094). **Frozen 2026-12-27, on the owner's word** (decision 0091): SPEC is v1.0, and blog, community and payments are `stable`. A breaking change to SPEC is a new major version from here, one that adds a new minor. The kernel stays `0.1.0-dev.N` until the site's launch, then 1.0.0 with every module on `^1.0`.
- **Step 6, licensing, the beat store, is built** to its approved contract (`dev plans/contracts/licensing.md`, 2026-12-28; decision 0118): three licenses with no usage limits, one beat at a time apart from the shop's cart, and a "request a license" form. 0.1.0 is the backend (#319), 0.1.1 the staff's pages (#327), 0.1.2 the beat editor's fix (#342), and 0.1.3 the public's: `/beats`, a page for each beat, `/license/<id>` and the account's Licenses (#350, on VM Website's measure). **Nothing sells until a lawyer's agreements are in use** and the Marketplace is open.
- **Next** (`dev plans/2026-12-30-next-session-m5m-small-faults.md`): small faults seen while building 0.1.3, then the owner's pick. No provider is next, and roster's "Invite an artist" is dropped (the owner, 2026-12-20).
- **Side lane** (M39 next, `dev plans/2026-12-29-side-lane-m39-pillow.md`): Pillow 13.1 when it ships (the allowlist's entry ends 2027-01-15), then the owner's pick.
  - M38 (2026-12-29, its Result: `dev plans/done/2026-12-26-side-lane-m38-live-words-pillow.md`): the Marketplace's words before opening follow the Stripe key, and opening on a live key needs a paid live order (#318); the same words on Roles (#320).
  - M37 (2026-12-26, its Result: `dev plans/done/2026-12-25-side-lane-m37-empty-note.md`): a note has words when the site can't be reached or answers with something that isn't its own (#309, KS16 and KS17), Downloads' warning (#311) and a brighter search hint (#313, V8).
  - M36 (2026-12-25): the date field's icon in dark themes (#303, KS14), the worker test that counted other tests' jobs (#306) and the kit's note with a long word (#305, KS15); the template's keep-alive was read and left as it is. M35 (its Result: `dev plans/done/2026-12-21-side-lane-m35-land-and-pick.md`): #283, #289 (KS13) and #284 (community 0.4.3). M34: #279, #281 and #282.
  - Before: M33's #267 to #269, #273 and #274 (its Result: `dev plans/done/2026-12-17-side-lane-m33-small-faults.md`); community 0.3.0 and 0.4.0, unread counts and pins (#259, #261, decisions 0106 and 0108), on 0.1.0's channels (#214, decision 0085) and 0.2.0's direct messages (#233); words that fit any site and US dates (#260, decision 0107, SPEC 8); CI's database by `python -m tools.ci_postgres` (#261); `kernel.people` (decision 0105); the kernel's asks #245 to #250 (decisions 0079, 0100 to 0102); #240, #242 and #229 (decisions 0092, 0097 and 0090).
  - Two lanes run at once ("Two lanes", below).
- **After v1.0:** the module roadmap and ten contract hooks (decision 0018, `docs/plans/module-roadmap.md`), and VybeSite's page builder for `pages` (the owner, 2026-11-21).
- The state PR by PR is in `docs/archive/` (to 2026-11-21, then to 2026-11-26). Next steps, blockers and warnings live in `docs/HANDOFF.md`.

## Last Completed Task

2026-12-30, Eastern (Claude Code, the owner's machine): M5l built the beat store's staff pages and its public ones.

- **Landed:** #327 (licensing 0.1.1), #342 (portfolio 0.1.6, shop 0.1.11, licensing 0.1.2, and text boxes dimmed when they're off) and #350 (licensing 0.1.3, media 0.2.16), each on the owner's yes.
- **Beside it,** in threads of their own: Backups, the Email log, Undo and trash, sites that update themselves, the MCP server, and four food modules.
- **VM Website** has `main` at 33546a01 on staging: the beat store's staff pages and the Email log, not yet Undo and trash or the public's beats.

## Read order

1. `KICKOFF.md` (first sessions) or the newest `dev plans\*-next-session-*.md` (later sessions). It is the job.
2. `docs/HANDOFF.md`: state, next steps, blockers.
3. `SPEC.md`: the sections the job touches.
4. `docs/decisions/`: why things are the way they are.
5. `docs/private/inventory.md` (on the owner's machine only, not in git): where each piece can be lifted from in `C:\DEV`.

## Stack (decision 0001)

Python 3.12+, FastAPI, Pydantic v2 (strict), async SQLAlchemy 2 + asyncpg, Postgres 16+, Alembic with one branch per module; auth by argon2-cffi, pyotp and webauthn (passkeys, decision 0028), and Authlib for outside sign-in, its ID tokens checked by joserfc (decision 0095); nh3 for HTML cleaned to an allowlist (decision 0041); python-markdown for what people write in Markdown, made HTML on the server (decision 0055); React 19, Vite, TypeScript strict, React Router 7 (library mode), TanStack Query; design tokens as CSS custom properties with Tailwind v4 mapped to them; openapi-typescript + openapi-fetch for the typed client, with openapi-react-query for its TanStack Query hooks (decision 0042); uqr for the authenticator app's QR code (decision 0043); Anthropic's `anthropic` SDK for the AI's writing help, called from the server only (decision 0058); Stripe's `stripe` SDK for payments' hosted Checkout, called from the server only through an httpx transport the tests replace (decision 0086); ReportLab for licensing's agreements as PDFs (decision 0118; pypdf reads them back in the tests); resvg-py to make a model's SVG, cleaned to an allowlist by `kernel.svg`, a PNG on the server (decision 0065); Postgres-backed job queue; S3-compatible storage (Cloudflare R2) through boto3 (decision 0032); Docker on Railway. Tests: pytest (moto for storage, `harness/stripe_fake.py` for Stripe, `harness/oauth_fake.py` for outside sign-in), Vitest + React Testing Library (jsQR reads a drawn QR code back), Playwright.

## Architecture (brief)

- **Copied in, not installed:** a site is the kernel plus the modules it needs, copied into its repo by the `mechframe` CLI (decision 0002). Each module has its own manifest, Alembic branch, routes and web.
- **Seams:** a module's web reaches another's `public.ts` as `@/modules/<id>/public` (decision 0057), and a site's own code a module's `public.py`, which the site's mypy follows (#132). A module shows another's items through `kernel.refs` (hook 11), and shares another's public thing by content type and id through the kernel's `server_copy.preview` and the props slot `content.share` (`ShareParts`).
- **The admin shell** is built to the Vibrant Mindz canvas Admin design, styled by tokens, for every site: only its generic parts are in the kernel, checked in the site's dark theme and in Machined Light (decision 0040, amending 0008). Its forms, lists, notes, dialogs and dashboard are drawn to the boards under `.mf-admin-look` (#155, #156, #158, #165 and #168; decision 0040 amended four times). The kit's `Table` names each row by its `rowHeader` column, and its `QuietLink` is a link that stands alone beside a row's buttons.
- **The AI's writing help** (#135, decision 0058): `await ai.client(db)`. The key is `ANTHROPIC_API_KEY` or one saved in Settings → AI, and a saved key wins; the model is picked there too (decision 0064). No suite calls Anthropic or Buffer: the harness has fakes.
- **The name:** the project is MechFrame (decision 0034, #76); it was AI DevKit until K3. The repo is `mechframe/mechframe`, the CLI `mechframe` (also `mf`), the cookies `__Host-mf_*`, the variables `MECHFRAME_*`; the Python import stays `kernel`. Decision records and other history keep the old name as written.

## Commands

From the repo root, in PowerShell. Python commands use the `python -m` form. Every other command, the generators among them and when to run each, is in `docs/COMMANDS.md`.

| What | Command |
| --- | --- |
| Python environment, first time | `py -3.12 -m venv .venv`, then `.venv\Scripts\Activate.ps1` |
| Install Python dependencies | `python -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt -r requirements-mcp.txt` |
| Test Postgres | `docker compose up -d db`; or any local Postgres 16+ with a role that has CREATEDB and `TEST_DATABASE_URL` pointing at it (compose and CI call it `mechframe`; the owner's machine keeps its `devkit` role on port 55432) |
| Python tests | `python -m pytest` (add `-m "not db"` to run without Postgres) |
| Lint, format, types | `python -m ruff check .`, `python -m black .`, `python -m mypy` |
| Web install | `npm ci` |
| Web tests, lint, types, build | `npm test`, `npm run lint`, `npm run typecheck`, `npm run build` |
| End-to-end tests (Playwright 1.64.1, Chromium build 1248, axe): the changed modules' specs locally before a push; the whole suite in CI on every PR that touches code (`e2e.yml`, the owner, 2026-12-01) | once on a new machine, `npx playwright install chromium` (`npm ci` doesn't fetch the browser); then `npm run build`, and `npm run e2e` with `TEST_DATABASE_URL` set; it starts its own `python -m harness.e2e` on a `mechframe_e2e` database made fresh each run, never one already running, and reads no `.env`; its storage is moto's bucket behind the site's own address (`BucketDoor`), so uploads really go to a bucket. CI runs the whole suite on every PR that touches code, weekly and by hand (`e2e.yml`) |
| Progress document and ledger rows, after editing `docs/progress.json` | `python -m tools.progress` (`--check` only reports) |
| The generated files | OpenAPI: `python -m tools.openapi`, then `npm run api:types`; themes, event schemas, host variables and the template's lockfile: `python -m tools.themes`, `tools.event_schemas`, `tools.host_variables` and `tools.site_template`; the catalog: `mechframe catalog`. Each `--check` (and `npm run api:check`) only reports, and a test or CI fails while one is stale. Which to run after which change: `docs/COMMANDS.md` |
| Brand check, before any PR that lifts code | `python -I "C:\DEV\VybeSite\vybesite\scripts\brand_check.py" "C:\DEV\AI-DevKit"` |

## Rules

- **The spec is the contract.** A change to it is a decision record in `docs/decisions/` plus a line in its change log, in the same PR. Tell the owner which sections changed. There is no doc to sync: the claude.ai Spec doc is retired (decision 0017).
- **Provenance.** Nothing from the client folder named in `docs/private/README.md` or any client-confidential material ever enters this repo. Code lifted from VybeSite passes VybeSite's brand check before it lands: `python -I "C:\DEV\VybeSite\vybesite\scripts\brand_check.py" "C:\DEV\AI-DevKit"`. Never copy anything from VybeSite's `dev plans\` or `snapshots\`.
- **Ask first** before anything outward-facing: creating the GitHub repo or changing its settings, Railway projects, DNS, any third-party account, any message sent for the owner.
- **No secrets, ever.** Not in the repo, not in logs, not in chat. Keys go in a host's variables, typed by the owner.
- **Tests first.** A bug fix has a test seen failing before the fix. Auth work starts from the contract tests in spec 14.13.
- **One logical change per PR,** on its own branch, with conventional commits. Read the staged diff for secrets before every commit.
- **Pushing and merging are the agent's call in this project:** the owner stated it explicitly on 2026-11-17 ("use your best judgement on pushing and merging"), under the rule in `C:\DEV\knowledge\owner.md` (Git, PRs and CI). Push a PR branch once its local suites are green; land the PR once "CI result" is green on its head, and "End to end (Playwright, Chromium)" too for a PR that touches code, and the review bots have no open findings. Land by fast-forward (`git merge-base --is-ancestor origin/main <sha>`, then `git push origin <sha>:refs/heads/main`), never `gh pr merge`, then delete the branch here and on GitHub. Everything else outward-facing still asks first.
- **Say what a change touches** (decision 0130). A PR that changes a stylesheet, a theme, the template's settings or a module that takes money adds an entry to `updates.json`: sites take updates by themselves and hold what touches a design, a setting or money for their owner. So does a look, a default or a price rule changed in code alone, which CI can't see. A migration only adds, or is marked `destructive` (SPEC 10).
- **Modules never import each other** except through `public.py` / `web/public.ts` when listed in `requires.modules` (spec section 7).
- **Progress is kept in one file,** `docs/progress.json`: every phase and step to v1.0 and after, with its status and PRs. A PR that starts, finishes or adds a step updates it and runs `python -m tools.progress`, which rewrites `docs/PROGRESS.md` and the ledger's rows; `tests/test_progress.py` fails when they're stale. The owner follows the [visual progress ledger](https://claude.ai/artifact/48auLkb7Ajmyn2SNAni9rm), made from the same rows.
- **Skills:** don't build new skills as you go. Add every idea to `docs/SKILL-BACKLOG.md`; the owner builds them all in one batch later. Build one early only if the work can't continue without it, and say so.

## Gotchas

- Windows: the owner's terminal is PowerShell. Python commands use the `python -m` form (`python -m pip`, `python -m pytest`). PowerShell blocks scripts by default, `Activate.ps1` and `npm.ps1` included: use `.venv\Scripts\python.exe -m ...` and `npm.cmd`, unless the owner has run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- FastAPI 0.16x keeps included routers whole in `app.routes`: walk routes with `fastapi.routing.iter_route_contexts`.
- pytest runs with `--import-mode=importlib`; the root `conftest.py` imports the real `kernel` package before collection so `kernel/tests/*` can't shadow it.
- React Router stays on 7.x (the spec) though 8.x is out; TypeScript stays on 6.0.x for typescript-eslint.
- VybeSite's code is React 18.3; lifted components move to React 19 (ref as a prop, no `forwardRef`).
- VybeSite uses JWT sessions and separate staff and member tables. MechFrame uses opaque cookie sessions and one `auth_user` table (spec 14.1 and 14.5, decision 0003). Port the behavior, not the shape.

## Project map

| Path | What |
| --- | --- |
| `SPEC.md` | The contract (v1.0) |
| `AGENT-GUIDE.md` | Front door for an agent building a site with MechFrame |
| `kernel/` | The always-installed core: `backend/kernel/` (Python), `migrations/`, `tests/`, `web/` (the kit is `web/src/ui/`) |
| `modules/` | One folder per module; `modules/_template/` is the starting point |
| `harness/` | Dev app that mounts the kernel and modules for tests and local runs; `harness/alembic/` is the one Alembic environment |
| `templates/site/`, `cli/` | The empty site `mechframe new` starts every project from, and the `mechframe` CLI |
| `docs/decisions/` | Decision records |
| `docs/HANDOFF.md` | One page, overwritten each session |
| `docs/progress.json` | Progress to v1.0 and after; `docs/PROGRESS.md` and the ledger's rows are made from it |
| `docs/plans/` | Plans: the Vibrant Mindz module and backend plans, the module roadmap |
| `dev plans\`, `dev plans\contracts\` | Session prompts and working plans; each feature's one-page contract, written first and approved by the owner |
| `docs/COMMANDS.md` | Every command, and which generator to run after which change |
| `docs/REPO-MAP.md` | The whole repo, folder by folder, and when to use each project skill (`skills/`, linked into `.claude/skills/` by `python -m tools.link_skills`) |
| `docs/archive/` | Moved out of this file when it was leaned, word for word: the state PR by PR |

## Session end

Every session ends with `docs/HANDOFF.md` overwritten, this file's "Last Completed Task" and "Current state" updated, a starting prompt for the next session (about 4 KB) saved as `dev plans\<date>-next-session-<topic>.md` and offered to the owner, and the progress ledger republished: once `docs/progress.json` is current on `main`, upload `dev plans/progress-ledger/rows.json` to the ledger as an asset and point its `steps` dataset at the new file (`dev plans/progress-ledger/README.md`).

## Two lanes (the owner, 2026-11-22)

MechFrame runs two agents at once, the owner's parallel work under `C:\DEV\CLAUDE.md`'s token economy. This project only; other projects keep one session at a time.

- **The main lane** works in the main checkout, `C:\DEV\AI-DevKit`, on the critical path: the push plan's next step. It alone writes `docs/HANDOFF.md`, this file's "Current state" and "Last Completed Task", and the progress ledger.
- **The side lane** works in a worktree under `.claude/worktrees/`, on its own branch from `main`. It takes one self-contained job that shares no file with the main lane's job: another module, a kit fix, a tool, a board's parity items. It reports in its PR and in its prompt's "Result" section, never in `docs/HANDOFF.md`. The main lane folds that result into its next handoff.
- **Every session end writes two prompts,** each about 4 KB, verified, not remembered:
  - `dev plans\<date>-next-session-<topic>.md` for the main lane;
  - `dev plans\<date>-side-lane-<topic>.md` for the side lane, which says to start it in a worktree.
  - Each names the files its job owns, the files it must not touch, and the IDs it claims: decision numbers and migration numbers, split between the two.
  - Offer both as fenced blocks: the owner starts each as a top-level session.
- **Keeping out of each other's way:**
  - **PR numbers** come from GitHub just before each push, never predicted across lanes.
  - **Generated files** are taken from `main` and made again after merging it, never merged by hand: `docs/progress.json` then `python -m tools.progress`, `catalog.json`, the committed OpenAPI specs and `schema.ts` files, `package.json`'s `api:*` scripts, `docs/HOST-VARIABLES.md` then `python -m tools.host_variables`, and SPEC's change log.
  - **The worktree** uses the main checkout's `.venv` python and a junction to its `node_modules`. Remove the junction (`cmd /c rmdir`) before `git worktree remove`. The repo's Playwright config ignores `.claude/`, and the main checkout holds `main`'s code, not the branch's: run a worktree's specs with a throwaway config inside it (`test-results/e2e-config/`, gitignored), its `outputDir` outside `test-results/` (the scratchpad): Playwright empties its output folder before a run, config and all. Delete the config before lint.
  - **No full local suite before a push** (the owner, 2026-11-30; `C:\DEV\knowledge\decisions\0009-actions-minutes.md`, rule 9). Both lanes run the targeted set: the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint, types and Vitest. CI's full suite, free on this public repo, gates every PR. A landing mid-work means a merge and the targeted set again, never a full rerun. End-to-end tests the same way (the owner, 2026-12-01): the changed modules' specs locally, the whole suite in CI on every PR that touches code (`e2e.yml`), which gates landing beside "CI result".
  - **One end-to-end run at a time:** `harness.e2e` drops and makes again the one database `mechframe_e2e`. Tell the other lane before a run, and after it.
  - **Landing:** merge `main` into the branch, run that lane's suites green, then fast-forward, as above.
  - **The review bots' quota is shared:** push each branch once, then fixes batched.
