# 0146: `docs`, a site's guides as Markdown files in its own repo, checked as it starts

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner picked it as the first piece of MechFrame's public site to build ("The docs module", 2026-12-30), on the look approved the same day. The calls below are the contract's own (`dev plans/contracts/docs.md` §7).
- **Context:**
  - MechFrame's public site needs its guides: how to install it, what each module does. Any product's site needs the same, so it's a module (`docs/plans/module-roadmap.md`, wave 4, brought forward).
  - `pages` holds what an owner types in the admin, at addresses one segment deep, with no menu of its own. A guide belongs beside the code it describes, and is wrong the day the two part.
  - With `DEBUG` on, FastAPI's own API pages answered `/docs`, `/redoc` and `/openapi.json`, ahead of every module, so a site's `/docs` worked live and not on its developer's computer.
- **Decision:**
  1. **Files, not an editor.** A guide is a Markdown file in a folder the site's code names (hook 12). It's written, reviewed and put live as code is, "Suggest a change to this page" opens the file, and its links work on GitHub too.
  2. **Read and checked once, as the site starts,** so a broken guide fails the site's tests and never its visitors: a link to a guide or a place that isn't there, one the menu forgot, a picture with no words. Every fault is told at once, by file and line.
  3. **The menu is code, in order,** and every guide is in it. One folder deep.
  4. **The API answers typed parts** (words, code, tabs, a note), not one block of HTML. The page draws each with the kit, and a site draws its own with the same parts. Only words are HTML, made and cleaned by the kernel.
  5. **The words stay in the files.** The database keeps each guide's address, a mark that changes with its file, and when that was: what site search and the sitemap's dates need. The job `docs.sync` brings both up to date every five minutes.
  6. **`:::` blocks** for the five things Markdown has no words for: say, note (and careful), tabs, choose and rows. Any other is refused.
  7. **A heading's place is in the server copy too** (`h2(..., id=)`), so a link to it lands there for a reader with no scripts. What people write in Markdown still names none.
  8. **`/docs` is the site's.** The kernel's API pages move to `/api/kernel/docs` and `/api/kernel/openapi.json`, still with `DEBUG` on only. `/redoc`, which said the same, goes.
- **Alternatives:**
  - *Folders and a tree in `pages`:* its pages are the owner's words, with drafts and versions. Two ways to write one page, and neither simple.
  - *A static documentation tool beside the site (MkDocs, Docusaurus, Starlight):* a second build, look and search, off the site's own theme and out of its sitemap.
  - *MDX, or React in a guide:* a guide could draw anything, and nothing that runs no scripts could read it. The server copy would be a second renderer.
  - *A broken link as a warning:* nobody reads a warning on a site that started.
- **Consequences:**
  - A change to a guide is a deploy. An owner who writes in the admin has `pages`.
  - A guide that breaks stops the site's start. The site's tests, which every update and deploy runs first, make the same check.
  - MechFrame's own guides, a page for each module made from its `module.json`, and the public site's header, home page and dark theme are that site's work, on this.
  - The spec is 1.11, a minor. The kernel is `0.1.0-dev.16`: a module that takes `/docs` needs it.
- **See:** SPEC 7 and 9; `modules/docs/`; `kernel/backend/kernel/app.py` and `server_copy.py`; `harness/guides/`, one of everything a guide may have.
