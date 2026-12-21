# Main lane (M5h): sign-in on staging, then the launch's staging checks

Written 2026-12-21 at M5g's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-21-side-lane-m35-land-and-pick.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never type a key for the owner,** never ask for one in chat, and never make a provider's app or account: Google Cloud, Discord, GitHub, Cloudflare and Stripe are the owner's. Give the steps; the owner types.
- **Never sign up, seed or list variables on staging** (VM Website's rule). The owner signs in there; VM Website checks.
- **Auth work starts from the contract tests** (SPEC 14.13) with the `auth-threat-model-checklist` skill; no suite calls a real provider (`harness/oauth_fake.py`). A fault found on staging is a failing test here first.
- **A kernel contract change steps the build** (decision 0102): `0.1.0-dev.10` is next.
- **A PR drawn to VM Website's boards lands only after VM Website measures it.**

## 3. The state (verified 2026-12-21)

- **`main`:** 7cccc86b (#287), then the docs PR that carries this file. Kernel `0.1.0-dev.9`. v1.0 at 88% (55 of 62). No main-lane PR open.
- **K2 step 9:** Google, Discord and GitHub are built (#235, #272, #275, #280, #285, #287); Apple and Microsoft are set aside (decision 0114). `docs/HANDOFF.md` has the rest.
- **Side lane:** #283 and #284 wait for VM Website's measure (asked 2026-12-21).
- **VM Website** deployed `main` at 78ed0d7a (kernel `dev.7`): sign-in off, no keys, no mail, Stripe or products. It takes #285 and #287 on the owner's word.
- Check again first: `git log --oneline -3 origin/main`, `gh pr list`, VM Website's `docs/HANDOFF.md`.

## 4. The job, in order

1. **VM Website takes `main`** (the owner's word; it draws GitHub's card on its AdminSignIn board first). Until then staging has `dev.7`: Google and Discord, no GitHub.
2. **Each provider on staging, with the owner, one at a time** (Discord first if the owner has no pick: its app is quickest). Give the steps for its app:
   - Google Cloud: a project, the consent screen (name, support address, `vybesite.com`), an OAuth client of the Web kind;
   - Discord's Developer Portal: an application, OAuth2's client id and secret;
   - GitHub: Settings › Developer settings › OAuth Apps (an OAuth app, not a GitHub App), its homepage `https://vybesite.com`.
   - Each redirect address is `https://vybesite.com/api/auth/oauth/<provider>/callback`: the owner registers it in the provider's app (Google's authorized redirect URIs, Discord's OAuth2 redirects, GitHub's callback URL), and you check Settings › Sign-in shows the same. Then the owner types the pair there.
   - Then the owner signs in with it and links it from `/account`; ask VM Website to check both.
3. **The launch's other staging checks, with the owner:** the bucket's CORS at Cloudflare (decision 0080; `dev plans/contracts/video-and-players.md` §7), then a ~400 MB upload; Stripe's test keys, its webhook and a test order (`dev plans/2026-12-06-v1-gate-evidence.md`).

## 5. Ask the owner, don't decide

- The freeze (decision 0091); KS11 (Admin › AI's note edge); leaning `CLAUDE.md` (170 lines, over 150); the rest of `docs/HANDOFF.md`'s open questions.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes. Python by path: `.venv/Scripts/python.exe -m …`; `MECHFRAME_REQUIRE_DB=1` for every local pytest.
- Vitest: `node node_modules/vitest/vitest.mjs run --pool=threads <paths>`. Browser tests: `npm.cmd run build`, then, with `TEST_DATABASE_URL` set (`harness/e2e.py` needs it), `npm.cmd run e2e -- <spec> --workers=2` (the repo's config sets no worker count), never beside pytest; tell the side lane before and after.
- Nobody wakes you when CI passes (20 to 35 minutes): ask the owner to say "land".

## 7. IDs

- **Main lane:** decisions 0091 and 0115 to 0117; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decisions 0109, 0110; its migrations are in its prompt. PR numbers from GitHub just before each push.

## 8. Promotion candidates (the owner approves)

- A fake provider must refuse what the real one refuses (the wrong way of sending keys), or a test passes on a wrong setting (`verify-real-pass`).
- A provider's list endpoint is paged: read every page, with a cap (`connector-builder`).
- Vitest inlines assets under 4 KB as `data:` URIs: match the file's name inside (`vite-env-and-build-config`).
- A docs PR that lands first gives the next PR a change-log conflict: merge `main`, keep both rows (`git-and-ci-traps`).
