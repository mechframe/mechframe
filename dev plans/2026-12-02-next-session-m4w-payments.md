# Next session, main lane (M4w): payments 0.1.0

Written 2026-12-02 at M4v's close, from the verified state. Start it in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of MechFrame's is deployed; the first real site is Vibrant Mindz, built in its own session (`C:\DEV\VM Website`, never edited from here).

## 2. Rules beyond the CLAUDE.md files

- **No suite calls Stripe.** The harness gets a fake (`harness/stripe_fake.py`), as Anthropic and Buffer have theirs. Never type a key, never create a Stripe account, never put a key in chat: test keys on staging are the owner's step.
- **Contract first is done:** `dev plans/contracts/marketplace.md` (approved as recommended, with its "Changes after approval"). Build to it; a change to it is a note under that heading, and a seam change asks the owner first.
- Tests first, a mutant check, `module-contract-lint`, the targeted set before the push (not the full suite), the changed modules' e2e specs locally with `--workers=2`.

## 3. The state (verified at the close)

See `docs/HANDOFF.md` for what landed. At the close: `main` held #207 (both contracts) and #209 (media 0.2.4, V1 and V6; c149f1a); the docs PR for this close was the only one open. The side lane's job is `2026-12-02-side-lane-community-build.md`. If a PR is open when you start, land it first by `CLAUDE.md`'s rule.

## 4. The job, in order

1. **payments 0.1.0**, `marketplace.md` §2 A and §4's first PR:
   - the `stripe` package added to `requirements.in`, re-pinned with hashes (`docs/COMMANDS.md`), and the Stack line in `CLAUDE.md` and `AGENTS.md` (they hold the same text);
   - `harness/stripe_fake.py`: the Checkout Session, a fake hosted page for the e2e, and signed webhook events;
   - the module: its sealed settings, `payments.public`, the three events, the webhook (signature, Stripe's 300 s window, each event id once, one transaction), the admin page and its five steps, the dashboard's `SETUP` and `ATTENTION`.
   Write decision 0086 with it. The `stripe-shop-fulfillment` skill has the traps: amounts from Stripe, never the browser; integer minor units.
2. **shop 0.1.0** (§2 B, decision 0087), then **downloads 0.1.0** (§2 C; hook 9's first real user), one PR each.
3. Send VM Website each PR's number at its push and its landing.

## 5. Ask the owner, don't decide

- The bucket's CORS at Cloudflare (decision 0080), then a ~400 MB staging upload; Stripe test keys on staging when payments lands.
- Removing the old worktrees (`discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`, `featured-f5-f6-players-44be67`; each `node_modules` junction needs `cmd /c rmdir` first) and the ledger's old assets.
- Whether other modules' dates follow TimeAgo's US order.
- Media's panel has two buttons named "Replace" when a video has captions (the captions row's and the file's): whether the captions one becomes "Replace captions".

## 6. Environment and traps

- Commands: `CLAUDE.md` and `docs/COMMANDS.md`. Python is `.venv\Scripts\python.exe -m ...`, npm is `npm.cmd`.
- **Local e2e with `--workers=2`:** the default eight workers each record video in a browser, and an image upload then misses its 5 s toast.
- `npm run api:check` fails locally on the working copy's CRLF alone; `python -m tools.openapi --check` is the real check. After `npm run api:types`, restore every other module's `schema.ts` whose diff is line endings only.
- A typed `\d` in a tool's string parameter can lose its backslash: build escapes with `chr(92)` in a script.
- Two kernel auth contract tests (a timing comparison, a sign-up's mail) fail under load in a long run and pass alone.
- Auto-fix events say not to switch branches: fix another PR's branch in a temporary worktree in the scratchpad, then remove it.

## 7. IDs and evidence

- **Main lane:** decisions 0086 (payments) and 0087 (shop), 0088 and 0089 free; migrations `payments_0001`, `shop_0001`, `downloads_0001`, and `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003` still free.
- **Side lane:** decision 0085 (community), 0079; migrations `community_0001`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- Memory notes: `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\` (`MEMORY.md` indexes them).

## 8. Promotion candidates

- A temporary worktree in the scratchpad for a PR the checkout isn't on.
- Local Playwright runs with two workers when specs record media.
