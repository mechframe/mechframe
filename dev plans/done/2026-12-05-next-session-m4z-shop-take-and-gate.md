# Next session, main lane (M4z): VM Website's take of shop, then the v1.0 gate's evidence

Written 2026-12-05 at M4y's close, from the verified state. Start in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of it is deployed. The first real site, Vibrant Mindz, is built in its own session (`C:\DEV\VM Website`); never edit it from here.

## 2. Rules beyond the CLAUDE.md files

- **No suite calls Stripe:** tests drive `harness/stripe_fake.py`. Never type a key, create a Stripe account or put a key in chat.
- **Board parity** is VM Website's items, relayed with the owner's calls; a seam change (a kernel contract, a manifest field, another module's answer) asks the owner.
- **Before a push:** tests first, a mutant check, `module-contract-lint`, the targeted set.
- **E2E** locally with `--workers=2`; tell the side lane before and after each run.

## 3. The state (verified at the close)

- **`main`:** this close's docs PR (#223) on d363cd6 (#224, the side lane's community 0.1.3), fbeba62 (#222, shop 0.1.1 with the kernel's slot `shop.order.actions`) and 99c0388 (#221, downloads 0.1.0). The checkout is on `main`, clean.
- **Open PRs:** none. The side lane takes downloads 0.1.1 next.
- **Progress:** 85% (53 of 62). Step 5 has payments, shop and downloads in; it closes with the v1.0 gate.
- **Deployed:** nothing of MechFrame's. VM Website (Dev 42) was told fbeba62 and takes shop now.
- **Half-done:** nothing.

## 4. The job, in order

1. **VM Website's take of shop 0.1.1.** When its board checks send items (AdminProducts, AdminOrders, the editor), patch them as shop 0.1.2, one PR, each item with a test, measured as `modules/shop/tests/e2e/boards.spec.ts` does. Tell VM Website the PR's number at push and its sha at landing.
2. **The v1.0 gate's evidence,** for the owner (SPEC 19; decision 0005: SPEC freezes as v1.0 once blog, chat and payments pass the quality gate, the fixes folded back). Write `dev plans/<date>-v1-gate-evidence.md` after `dev plans/2026-11-17-k3-gate-evidence.md`: the gate's rows (SPEC 16, decision 0015) for blog, community and payments, each with its run, coverage, `module-contract-lint`, e2e and axe, and what is missing. Community's row waits for VM Website's measures of 0.1.3 (#224). Freezing the spec is the owner's call: a decision record and SPEC's change log, only on their word.
3. **Nothing else is queued** for this lane: while waiting on VM Website, work on the gate's evidence.

## 5. Ask the owner, don't decide

The open questions in `docs/HANDOFF.md`: the side lane's two kernel asks (`auth.user.verified` with the address; a listener's oldest queued job); a public `is_live`; guest erasure; community's CM3 links and its words; Stripe test keys and webhook on staging; the bucket's CORS; old worktrees and ledger assets; two wording questions. Also the side lane's follow-ups, which change kernel contracts: hook 11's delete racing a new reference, and "any of" permissions on admin routes.

## 6. Environment and traps

- **Commands:** `CLAUDE.md`, `docs/COMMANDS.md`. Playwright: `node node_modules/@playwright/test/cli.js test --project=marketplace --no-deps --workers=2` for shop's specs; payments' and the rest by their projects (`playwright.config.ts`).
- The handoff's "Traps met": React Router's transition in Vitest, TanStack's timer and structural sharing in mutant checks, Vitest's silence (`--silent=false`).
- `npm run api:check` fails locally on CRLF alone: restore line-ending-only `schema.ts` diffs. mypy project-wide only.

## 7. IDs and evidence

- **Main lane:** decisions 0091 and 0093; migrations `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`.
- **Side lane:** 0079, 0090, 0092; `community_0002`, `discography_0004`, `embeds_0001`, `kernel_0020`, `downloads_0002`.
- Memory: `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\MEMORY.md`.

## 8. Promotion candidates

- Keep an editor mounted across "new" → its own address (a stable key), so typing during the create survives.
- A list saved whole carries a version: the save from an older read is 409 with the list now, and the form offers "Show theirs".
