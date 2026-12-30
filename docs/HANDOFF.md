# Handoff

Overwritten every session. This one: 2026-12-29 to 2026-12-30, Claude Code on the owner's machine, the main lane, M5l: the beat store's staff pages and its public ones. Since 2026-12-29 the owner works from one claude.ai project, a thread for each piece, and its coordinator asks for each merge.

- **Landed:** #327 (licensing 0.1.1), #342 (portfolio 0.1.6, shop 0.1.11, licensing 0.1.2, dimmed text boxes) and #350 (licensing 0.1.3, media 0.2.16).
- **Landed in other threads:** Backups (#335, #338, #339), the Email log (#343, #344, #346), Undo and trash (#347, #349, #352 to #355), sites that update themselves (#341, #345, #348), the MCP server (#351, decision 0145), and episodes, dishes, nutrition-facts and swap-picker.
- **`main`** was a0b4ec87 (#351). The kernel is `0.1.0-dev.15`, SPEC 1.9. Progress: 58 of 62 steps to v1.0 (93%).

## State

- **The beat store is built** (`dev plans/contracts/licensing.md`; decision 0118): Basic $49.99 (WAV), Premium $99.99 (WAV and stems), Exclusive from $499 (every file), with no limit on use. A visitor plays a beat, picks a license, reads the agreement, pays through Stripe and downloads the files; `/license/<id>` checks one.
  - **Nothing can sell yet:** both agreements hold `[LAWYER: …]` marks, and the Marketplace is shut.
  - VM Website measured it at 8da30ef8 and found nothing broken. Its seven suggestions (BP1 to BP7) are fixed, not measured again.
  - No review bot read the last commit with changes, a858734b (eight small fixes, tested and reread).
- **VM Website:** staging (https://vybesite.com) runs `main` at 33546a01: the beat store's staff pages and the Email log. It has neither Undo and trash nor the public's beats, and each needs the owner's yes. Stripe is live there. **No order has been placed.**

## Next

**Main lane** (`dev plans/2026-12-30-next-session-m5m-small-faults.md`): the small faults seen while building 0.1.3, once the owner says yes to them (asked 2026-12-30), then the owner's pick.

**Side lane** (`dev plans/2026-12-29-side-lane-m39-pillow.md`): Pillow 13.1 once it's out.

**VM Website, when the owner says yes to the public's beats:**
- it needs kernel `0.1.0-dev.14` or later;
- set `--mf-beats-header: 79px`, so the license panel stops under the fixed header;
- a Beats link joins the public menu, and `/beats` is public at once;
- beats already for sale join the site's search when each is next saved, or all at once with the job `kernel.search_reindex`;
- look again at BP1, BP2 and BP4.

**The owner:**
- a lawyer to write the two agreements;
- a real order on staging and its refund, before the launch (`C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, section 2).

## Open questions for the owner

- **For the lawyer to confirm** (assumed in the build): licenses have no end date; the writing is split 50/50 between the buyer and the beat's makers; film, TV, ads and games go through the request form, whichever license someone has.
- **The public bucket's address,** before launch. r2.dev: nothing to do, but Cloudflare limits its rate and says it isn't for production. A custom domain: cached and yours, a DNS step at launch. Pick: the custom domain.
- **`CLAUDE.md`** is over the workspace's 150 lines. Lean it: every session starts cheaper, one session's care to lose nothing. Leave it: no risk now, the cost stays. Pick: lean it.
- **Whether the staging sign-in steps** in this public repo should move to `docs/private/`. Move: less about staging in public. Leave: they hold no key, and git's history keeps them anyway. Pick: leave.

## Notes

- **IDs:** decisions 0119 and 0120 are free; past them, read `docs/decisions/` on `main` and in the open PRs (0145 is the newest). A migration takes the next number in its module's folder. The next kernel build is `dev.16`.
- **Pillow** (decision 0116): pip-audit lets CVE-2026-137940 pass until **2027-01-15, and CI fails on every PR after that.** 13.1 is planned for 2027-01-02; 13.0.0 was the newest on 2026-12-30.
- **`updates.json`** (decision 0130): CSS, a theme's tokens, a new name in the template's `.env.example` or a module that takes money needs an entry, or CI fails. `python -m tools.updates --since origin/main` says so before a push.
- **Traps met in M5l:**
  - The price beside an agreement comes from the agreement's own answer, never the page's: they are two reads, and a price can change between them.
  - An answer that comes after its dialog was closed opened it again: count each turn, and drop a late one.
  - CodeRabbit gives a few free reviews a day here, and cubic skips a merge commit: read which commit a review names before calling a PR reviewed.
- **The Python environment has a third file since #351:** `python -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt -r requirements-mcp.txt`. The owner's `.venv` didn't have it on 2026-12-30.
- **"CI result" can go green while a macOS job never ran,** until the MCP server's thread lands its fix: read the job lines too.
- **Still true:** no full local suite before a push; CI's full suite gates landing (about 25 minutes). A message to a VM Website session waits until the owner lets it through.

## Warnings

- **Staging's shop charges real cards.** Never place an order or a refund there, and never press Open it: the owner does.
- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
