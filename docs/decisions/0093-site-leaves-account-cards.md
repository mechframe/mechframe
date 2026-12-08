# 0093: A site leaves a module's account card off

- **Date:** 2026-12-07
- **Status:** Decided. The owner picked "Site's web code" for VM Website's DA9 on 2026-12-07, over a downloads site option (hook 12) and over waiting.
- **Context:**
  - VM Website draws its own Downloads page at `/account/downloads`, from downloads' `useMyDownloads` (the Downloads board, the owner's "Site's own page"), so a member found their downloads twice: there and in downloads' `account.section` card on the Account page, which the Account board doesn't draw (DA9, VM Website's take of downloads 0.1.1).
  - The kernel's Account page draws a card around every module's `account.section` entry, title and all. A module can't take its card away, and a site couldn't either.
  - Hook 12's site options (decision 0082) are the backend's: nothing of them reaches the web without a route of the module's own, and the Account page would still need a way to drop the card.
- **Decision:**
  1. **`defineSite` takes `leaveOff`**, `{ "account.section": ["downloads"] }`: the modules whose account card the site leaves off, by module id. The site's web code is where it says which of the modules' parts its pages draw (decision 0048), so the choice sits beside its routes, header and footer.
  2. **The kernel drops those entries** where it puts the site and the modules together (`withSite`, used by `mountApp` and the tests' `renderApp`), before any slot is read. The module's other slots stay: its admin pages, links and parts.
  3. **`account.section` is the one slot it takes.** Another slot, a value that isn't a list, or an id that isn't a module id is refused when `defineSite` is checked, as its routes and frame are. A module named that draws no account card here is warned of in the console, not refused: `mechframe remove` may have taken it since.
- **Alternatives:**
  - downloads' own site option (hook 12), `Options(account_card=False)`, with `GET /mine` saying so and the kernel learning to drop a section that says it's off. Rejected: two seams (an API field and the Account page) for what is the site's web choice, and every other module with an account card would need its own.
  - Wait until after the v1.0 gate, the card showing beside the site's page. Rejected by the owner.
  - A section's part that draws nothing. Rejected: the kernel's card, with its title, still shows.
- **Consequences:**
  - SPEC 8 gains a paragraph and the slot table's row; its change log a line.
  - A site made before this takes it with `mechframe upgrade kernel`; the template's `site.ts` names it.
  - Vibrant Mindz gives `leaveOff: { "account.section": ["downloads"] }` in its `site.ts`.
- **See:** decisions 0048 and 0082; downloads' MODULE.md, Install notes.
