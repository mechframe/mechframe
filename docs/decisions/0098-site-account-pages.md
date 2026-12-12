# 0098: A site's own pages in the account's pills

- **Date:** 2026-12-11
- **Status:** Decided. The owner picked "Site's accountPages" for VM Website's DA16 on 2026-12-11, over a module slot and over both. Asked again whether both would remove the issues, they kept the recommendation.
- **Context:**
  - VM Website draws its own Downloads page at `/account/downloads` from downloads' `useMyDownloads` (decision 0093). Its board (`Downloads.dc.html`) draws the kernel's four pills, then Downloads.
  - The kernel's account pages draw a fixed list of pills (`AccountPage.tsx`'s `PAGES`: Profile, Sign-in and security, Notifications and Activity). They couldn't link to the site's page.
- **Decision:**
  1. **`defineSite` takes `accountPages`**, `[{ to: "/account/downloads", label: "Downloads" }]`: the site's own account pages, drawn in the pills after the kernel's four, in the site's order. Each is a `NavLink` with `end`, as the four are, so `aria-current` marks only the page that's open.
  2. **Each page must be one of the site's own member routes under `/account/`**, a plain path (no `//`, `\`, `?`, `#`, `.` or `..`: the router reads `//host/path` as another site, and resolves dot segments to another page) at a fixed address (no `:name` or `*`). Its pill matches case by case, as the router does. The page can't be one of the kernel's, and can't be given twice. Anything else is refused when `defineSite` is checked, as its routes and `leaveOff` are. So a pill always leads to a page the site draws, behind sign-in.
  3. **The kernel reads them through `KernelSetup.accountPages`** (`siteAccountPages(site)`), set by `mountApp` and by the tests' `renderApp`.
- **Alternatives:**
  - A link slot, `nav.account`, that any module fills, and the site fills through its `slots`. Not taken: a module's pill would show on every site that installs it without the site asking; the order would be the site's entries first, then the modules' by id; and no module draws an account page today. Each page like this is the site's own, built on a module's hook (Downloads on `useMyDownloads`, an Orders page on shop's `useMyOrders`).
  - Both, `accountPages` plus a module slot. Not taken: it only removes `accountPages`' one gap (a module's own account page), for a need no module has. It brings in the slot's costs plus two ways for a site to add a pill, and `leaveOff` would have to grow to cover the slot. A slot can be added later without changing `accountPages`.
  - Exporting `AccountPage` so the site's own page draws the kernel's head and pills. Not taken here: VM Website draws its page from its own board, and the export would be a new part of the kit's surface that no one asked for.
- **Consequences:**
  - SPEC 8 gains a paragraph beside `leaveOff`'s, and its change log a line.
  - The template's `site.ts` names it. A site made before this takes it with `mechframe upgrade kernel`.
  - Vibrant Mindz gives `accountPages: [{ to: "/account/downloads", label: "Downloads" }]` in its `site.ts`.
  - The same PR brings the account pages to VM Website's boards (its record `2026-12-11-account-pages-parity.md`, the owner's "Split"):
    - AC1: 1360px of content at 1440, the side padding outside the 85rem.
    - AC3: 56px above and 120px below at every width.
    - AC4: cards padded 28px at every width.
    - AC7: On and Now on a neutral wash (the strongest words at 7%), the tone only in the dot, at the body's line height (1.55; VM Website first said normal, its slip). On takes `info` (VOLT on Vibrant Mindz), and Now a new `accent` tone (FIRE).
    - AC10: the account dialogs' fields in the site's look: the label 17px 600 in the strongest colour, the field's parts 8px apart, the hint above at 15px 400, the field 54px at a 14px radius in the body's words, what's wrong 15px 400, the hint and what's wrong at the body's line height, the title's line height 1.55.
    - AC11 (VM Website's Delete account record, the owner's "Ask MechFrame", 2026-12-11): a dialog in the site's look 16px from each edge on a phone (`max-width: none`), not the browser's modal limit, which drew it 350px wide at 390. The admin's look keeps its own.
    - From VM Website's measure of this PR (its `2026-12-11-premerge-kernel-246.md`, the owner's "Send it" and "Ask for one string"):
      - The step-up ("Confirm it's you") is drawn at the app's root, outside the site frame, so AC10 and AC11 missed it. On the site its `<dialog>` now carries the site's look itself (`Dialog`'s new `className`), and the account dialogs' rules name it. The admin's step-up is unchanged.
      - AC13: the typed words in those fields at line height normal.
      - AC14: a site-look card with nothing after its head but its dialogs ends at it (no margin under the head), the dialog shut or open: Delete account's card, from #241, which draws its dialog inside it (`:not(:has(~ :not(dialog)))`, from VM Website's second measure).
      - AC15: "Signed in as …", a passkey's "Added …, last used …" and the app's "Set up …" are written as one text each (`dayWords`), not in pieces the browser shapes apart.
    - `kernel/tests/e2e/account-boards.spec.ts` measures each row at 1440 and 390.
- **See:** decisions 0048 and 0093; VM Website's `dev plans/2026-12-10-downloads-page.md` (DA16).
