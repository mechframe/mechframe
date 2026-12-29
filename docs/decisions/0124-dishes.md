# 0124: dishes says what a dish is, never how much is in it, and only a sign-off publishes one

- **Date:** 2026-12-29
- **Status:** Applied with its PR (#324), which the owner approved on 2026-12-29 with its contract, `dev plans/contracts/dishes.md`.
- **Context:** the owner asked for a small module a food site can show its dishes with (2026-12-29). The recipes behind them are secret, an allergen line is something people rely on, and one person decides when a dish is ready. The roadmap has `recipes` (wave 3b), which is for the opposite: a dish visitors cook.
- **Decision:**
  1. **`dishes` is a module of its own, and never holds an amount.** No column, body or answer is one, nor a ratio, a temperature, a time or a method; its JSON-LD is a `MenuItem`, never a `Recipe`. `recipes` may point at a dish later through `kernel.refs`. A test reads the API's schemas and the tables for one.
  2. **Publishing is a sign-off, a permission of its own,** `dishes.dish.sign_off`, granted to no role: an owner gives it to one. It's given to the dish as its signer read it (a stale version is refused, and signing off and taking down each move it), and kept with who and when. The table refuses a published dish without one, whatever code writes it.
  3. **Only a signer who also edits dishes changes what's showing** (both permissions), and each such save is a sign-off too. The order and the home page place aren't content and move no date. Taking a dish down needs either permission.
  4. **The site draws the pages.** The module brings the reads, `DraftNote` and the server copy, no page and no header link, as a food site's look is its own. A draft opens on the site's own page for people who work on dishes, through a read of their own; the server answers everyone 404, with no word of it.
  5. **Renders, colors and home page places come from the site's code** (hook 12), and photos from media. Both pictures answer in one shape, with an optional second frame of the same size.
  6. **A version has an id of its own** that every save keeps, and is an item reference beside the dish (hook 11), so a video, a swap or a nutrition panel can belong to one version without importing dishes.
- **Alternatives:**
  - **One `recipes` module with the amounts hidden.** Not taken: a secret one switch away from the public is a leak waiting for a bug.
  - **Publishing under `manage`, with a "perfected" tick.** Not taken: the tick would be anyone's, and an edit after it nobody's.
  - **A second draft beside a published dish.** Not now: it's a bigger build, and taking a dish down does the job while a site has few.
  - **The kernel's `lifecycle` alone,** with no sign-off of its own. Not taken: it keeps when a thing was published, not who approved what it says now.
  - **Pages in the module, as roster has.** Not taken: the site that asked draws its own, and a page nobody uses is one more to keep to a board.
- **Consequences:**
  - A site with `dishes` writes two pages. The harness's (`harness/web/src/dishes.tsx`) are a plain example.
  - The kernel and SPEC don't change. The end-to-end server gives dishes the harness's options, so its specs choose a render as a person does.
  - An owner passes every permission, so keeping the sign-off to one person means they're the only owner.
  - Nobody's words are checked: an amount typed into a sentence, or a wrong allergen line, is the signer's to catch.
- **See:** `dev plans/contracts/dishes.md`; `modules/dishes/MODULE.md`; decisions 0018 (the hooks), 0072 (item references), 0074 (portfolio), 0076 (roster) and 0082 (the site's options).
