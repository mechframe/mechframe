# 0148: a site may offer light and dark, and keeps what each visitor chose

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner asked for a dark version of MechFrame's public site the same day; the choices below are the agent's while they were away, each easy to change. Adds to decisions 0042 (themes) and 0053 (upgrades), and to SPEC 15's headers.
- **Context:**
  - A site names one theme on `<html data-theme>`. There was no dark theme beside Machined Light, and no way for a site to have two and let a visitor pick.
  - The app is drawn by scripts that load after the page. A theme picked there comes a moment late: a white flash for someone who chose dark, on every page load.
  - The Content-Security-Policy allows no inline script, on purpose.
- **Decision:**
  1. **`machined-dark`, Machined Light's dark twin.** The same type, spacing, corners and motion on warm graphite, from the dark drawings of the public site. It defines every token Machined Light does, held by a test, so a page drawn on one reads on the other. Its README says which values are the drawings' and which were derived.
  2. **A site offers the choice by naming two themes beside its own,** on the same tag: `data-theme="machined-light" data-theme-light="machined-light" data-theme-dark="machined-dark"`. `data-theme` stays what a page starts in, and what a reader without scripts gets. Any two themes can pair. One name without the other, or a `data-theme` that's neither, refuses to start.
  3. **A site that names one theme is as it was:** the same HTML and headers to the byte, no button, nothing read from the browser. A test holds each.
  4. **The device decides until the visitor does.** With no choice made, the site goes with what the device asks for, as it changes. A press of the button is a choice, and holds from then on in that browser.
  5. **The choice stays in the browser:** `localStorage`, one word under `mf-color-scheme`. It's written only when the visitor presses the button. It isn't a cookie, and it isn't sent to the server or tied to an account. Another tab goes with it at once. Where storage is off, it holds until the page goes.
  6. **No flash.** For a site that offers both, and no other, the server writes one short script ahead of the page's head tags. It reads the choice and names the theme before anything is painted. The policy allows it by its SHA-256 hash alone, so no other inline script runs. The script and the app follow one rule, and a test runs the two side by side.
  7. **The button** is a moon while it's light and a sun while it's dark, 44px, named for what a press does ("Switch to dark"). The kernel's own header, the sign-in pages and the admin's top bar draw it. A header of the site's own draws `<ColorSchemeButton />` from `@/kernel`, or a part of its own on `useColorScheme()`, which can also go back to the device's (`choose(null)`).
  8. **The browser's own parts go with it** on such a site: scrollbars, checkboxes and menus take the theme's `ext.color-scheme`. The owner kept that to the date fields for every other site (2026-12-25), and there it stays so. An `<iframe>` is told nothing, or a browser would paint white behind an embed.
  9. **The CLI turns it on.** `mechframe new --twin <theme>`, `mechframe twin <theme>` for a site there is, `mechframe twin none` to go back. It writes the twin's tokens as `web/src/theme/twin.css`, its import, the two names and the lock's `twin`, all or none, and refuses two themes that are both light or both dark. `upgrade` keeps the twin's file current as it does the theme's. The MCP server has it as `offer_light_and_dark`, and `new_site` takes `twin`.
- **Alternatives:**
  - *CSS alone (`prefers-color-scheme` or `light-dark()`):* no script, but no choice either, and every theme written twice.
  - *A cookie the server reads:* no script and no flash, but every page would differ by visitor, so none could be cached, and "what the device asks for" isn't known on a first visit.
  - *A file of its own in place of the inline script:* the policy stays as it was, but the page waits for one more request before it paints.
  - *A nonce:* it changes with each answer, for a script that never does.
  - *Kept on the account:* follows a person to another device, and does nothing for a visitor signed out. It can be added over this.
  - *A third button, "Device":* most people never press it. The hook has it for a site that wants one.
- **Consequences:**
  - A site's own colours that aren't tokens, and pictures drawn for a light page, need a look before it turns this on.
  - The script can't be edited in a site's copy without the hash following, which it does: both come from `kernel.color_scheme.SCRIPT`.
  - A CLI from before this refuses a lock with `twin` in it, as it does any key it doesn't know.
  - The end-to-end tests start a second server, for a site that offers both.
  - The spec is 1.13, a minor. The kernel is `0.1.0-dev.18`.
- **See:** SPEC 4, 8, 12, 13, 15 and 17; `kernel/backend/kernel/color_scheme.py`; `kernel/web/src/scheme/`; `cli/mechframe/twin.py`; `themes/machined-dark/README.md`; `kernel/tests/e2e/color-scheme.spec.ts`.
