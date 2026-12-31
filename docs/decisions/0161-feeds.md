# 0161: a module can make a file at an address of its own, and a feed needs nothing from the modules in it

- **Date:** 2026-12-31
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-30 and picked it to be built next on 2026-12-31.
- **Context:**
  - No site built with MechFrame has a feed, so people who follow sites in a reader can't follow one, and a site moving here from WordPress loses the readers it had.
  - A module could answer an address with a page or under `/api/`. A feed is no page, and `robots.txt` keeps crawlers, feed readers' among them, out of `/api/`.
  - Nine modules publish things. Each writing its own feed would be nine chances to get dates, ids and escaping wrong.
- **Decision:**
  1. **Hook 19:** a module's `server_copy.py`'s `MADE_FILES`, a `server_copy.Files`, answers the addresses its module.json's `routes.files` lists with a file it makes (SPEC 1.30). The kernel sends it with an `ETag` and answers 304 to a reader that has it.
  2. **Every public page's head names the site's feeds** (`Files.alternates`), which is how a reader finds one.
  3. **`lifecycle.kinds` and `lifecycle.newest`** say what's new, whichever module it's from, from the one place that already knows what's live (hook 1).
  4. **`Page.text`:** a page may say which of its words are the thing's own. blog 0.1.19 does.
  5. **The module `feeds`** puts them together (`dev plans/contracts/feeds.md`). A module that goes live through the kernel and is searched has a feed, with nothing written for it.
- **The choices that are easy to change later:**
  - *Everything that goes live is in, but plain pages.* A privacy policy isn't news. Each kind has a switch.
  - *A post's whole text,* as WordPress sends it. One switch makes it the description alone.
  - *`/feed`,* where WordPress keeps its own.
  - *Editors may change it.*
- **Alternatives:**
  - *A `Page` with a media type:* a page has a head, a shell and a place in the sitemap, and every reader of pages would have to ask which kind it had.
  - *A hook each module fills with its feed's items:* the preview of a shared link says the same already.
  - *Atom, or JSON Feed, beside RSS:* every reader takes RSS, and so do Slack and the podcast apps.
  - *Named `FILES`:* licensing's `server_copy.py` has a `FILES` of its own, so a site with it would have refused to start.
- **Consequences:**
  - A public page costs a small read more on a site with the module: its settings, and which modules are on.
  - What a thing says in a feed is kept for a minute. What goes live or is taken down shows at once.
  - What a reader has already, it keeps: taking a post down doesn't take it back.
  - `podcast` can use the hook and `feeds.public`'s writer.
  - The spec is 1.30, a minor. The kernel is `0.1.0-dev.35`. 1.29 and `dev.34` are `snag-list`'s.
- **See:** SPEC 5, 6, 7 and 9; `kernel/backend/kernel/server_copy.py` (`Files`); `kernel/backend/kernel/shell.py`; `modules/feeds/MODULE.md`.
