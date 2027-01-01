# 0166: an error in a visitor's browser reaches the site, with its line of code and nothing that says who

- **Date:** 2027-01-01
- **Status:** Decided; applied with its PR. The owner rated the module on 2026-12-30 and picked it to be built next on 2027-01-01.
- **Context:**
  - When a page breaks in a visitor's browser, nobody at the site hears of it. The server answered well, so its log is clean, and the visitor leaves.
  - `site-watch` (0165) runs no browser, and `SENTRY_DSN` hears the server alone.
  - What a browser says of an error is a place in a built file (`index-CsO2uJtx.js:1:48213`), which helps nobody, with words that may hold what the visitor typed.
- **Decision:**
  1. **The kernel's web sends what breaks:** what nothing caught, a part that failed to draw and a page that did, to `POST /api/kernel/page-errors`, without the visitor's cookies, five in a page load at most.
  2. **The server makes it safe and useful before any module sees it.** It leaves out what isn't the site's own, takes out what could say who, and finds the file, the line and its words by the build's source maps.
  3. **Hook 20:** a module's `page_errors.py`'s `HEAR` is told of each (SPEC 1.33).
  4. **A new site's build makes source maps,** `build.sourcemap: "hidden"`. The server reads them and never serves one: `.map` is a 404.
  5. **The module `error-desk`** keeps one row an error, however often it happens, and the site's people mark it fixed or ignored (`dev plans/contracts/error-desk.md`).
- **The choices that are easy to change later:**
  - *No email.* The Dashboard says it. `site-watch` emails for what stops a sale.
  - *Admins only.* It's code.
  - *Staff's own browsers count too,* on the admin's pages as well.
  - *500 errors at most, each gone 90 days after it was last seen.*
  - *A fixed one opens again* when it's seen in a newer build than the one it was last seen in.
- **Alternatives:**
  - *Sentry in the browser:* it's good, and it's another company's script on every page, which takes a visitor's yes in much of the world, a bill, and a list the owner has to leave their own site to read. Nothing here stops a site that wants it.
  - *The module does all of it:* then a page that fails before the module's code is there says nothing, and each module that listens would be handed what the visitor typed.
  - *Public source maps:* the browser's own tools would show a site's source to anyone.
  - *One row each time:* a broken page on a busy day would bury the list, and a row each time is a trail of somebody's visit.
- **Consequences:**
  - Nothing is sent while nothing breaks, and nothing changes for a visitor.
  - An existing site adds the `sourcemap` line to its own `web/vite.config.ts`, since an upgrade doesn't touch it. Without it, the list names built files.
  - A build's folder is larger by its source maps, a few megabytes, on the server alone.
  - Anyone can send a made-up error, as with any public form. It can only name places that are in the build, and its words are marked as a visitor's wherever they're handed to an agent.
  - The spec is 1.33, a minor. The kernel is `0.1.0-dev.38`.
- **See:** SPEC 4, 6, 7 and 9; `kernel/backend/kernel/page_errors.py` and `source_maps.py`; `kernel/web/src/app/pageErrors.ts`; `modules/error-desk/MODULE.md`.
