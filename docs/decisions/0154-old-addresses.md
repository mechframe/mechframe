# 0154: an address the site doesn't have is asked about once, last, and by address alone

- **Date:** 2026-12-31
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-11-13, and the roadmap moved it up for the first launch.
- **Context:**
  - A site that replaces an older one loses every link to the older one: from Google, from bookmarks, from other sites. Modules answer their own moves (a post renamed), and nothing answered for an address no module has.
  - A site that changes its name has the same trouble with every address at once.
- **Decision:**
  1. **Hook 17:** a module's `server_copy.py`'s `MOVED`, a `server_copy.Finder`, is asked where an address went, only once no page, file or address of the kernel's answers it (SPEC 1.28). `server_copy.read` asks it too, so `seo` and `link-check` follow old addresses.
  2. **`Moved(..., away=True)`** goes to another site's `https` address, without the visitor's query.
  3. **`OLD_SITE_HOSTS`:** other names the site used to have go to the same address at `SITE_URL`, but for webhooks.
  4. **The module `redirects`** keeps the old addresses, one at a time or as a pasted list, and counts the ones asked for that lead nowhere (`dev plans/contracts/redirects.md`).
- **The choices that are easy to change later:**
  - *A page always wins.* A redirect can't hide one, by mistake or otherwise. The list says when one isn't used for that.
  - *One kind of move:* 301, which moves a page's standing in Google, kept an hour by browsers.
  - *Counted by address alone,* and only for a browser opening a page or a search engine: scanners fill such lists with nonsense, and who asked is nobody's business.
  - *No email.* The dashboard says when an address is asked for five times in a week.
  - *Editors may do it,* as they may rename a page.
- **Alternatives:**
  - *Asking before the site's own pages:* one mistyped line could take the home page down.
  - *Patterns (regular expressions):* most mistakes in lists like these are in the patterns. "Everything under it", with the rest of the address kept, covers a section that moved.
  - *The host's own rules, or a file in the repo:* the owner couldn't change them, and nobody would see what's still asked for.
- **Consequences:**
  - A 404 costs one read more on a site with the module, and a visit's 404 one write. 2,000 addresses are kept at most, so made-up ones can't fill the disk.
  - A first old address, `/about-us/`, takes two moves: the kernel drops the last slash, as it always did, then the module sends it on.
  - `link-check` 0.1.1 says nothing of a link to an address that was sent on to another site.
  - The spec is 1.28, a minor. The kernel is `0.1.0-dev.33`.
- **See:** SPEC 6, 7 and 9; `kernel/backend/kernel/server_copy.py` (`Finder`); `kernel/web/src/app/movedOn.ts`; `modules/redirects/MODULE.md`.
