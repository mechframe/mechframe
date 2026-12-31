# 0160: a slot for the tools staff use on the site's own pages, and the first of them, a snag list

- **Date:** 2026-12-31
- **Status:** Decided; applied with its PR. The owner rated `snag-list` Must on 2026-12-30, and picked it to be built next on 2026-12-31.
- **Context:**
  - Checking a site means looking at it and then describing, somewhere else, what's wrong and where. The description is most of the work, and the part that's got wrong.
  - Nothing let a module draw over the site's pages for staff. `site.footer` is drawn for everyone, takes no permission, and a site with a footer of its own may leave it out.
- **Decision:**
  1. **The slot `site.tools`** (SPEC 1.29): `{id, lazy, permission}`. The site frame draws each part after everything else on every public and member page, whatever header and footer the site gives, and only for someone who holds the permission. The start refuses an entry with none, so a tool can't reach a visitor by a slip.
  2. **`kernel.device_label(user_agent)`** is public: the words the account page has for a browser, so a module needs no table of its own for them.
  3. **The module `snag-list`** (`dev plans/contracts/snag-list.md`): point at what's wrong on the page, say why, and work through the list.
- **The choices that are easy to change later:**
  - *To fix, To check, Done:* a fix is looked at on the page before it's done.
  - *A pane of glass over the page while pointing,* not listeners on the page: nothing on the page hears the click, and a player from another site is picked like anything else.
  - *A CSS selector and the thing's own words,* not a picture: a browser can't take a picture of a page without asking each time, and an agent reads the first two.
  - *Public and member pages only,* not the admin.
- **Alternatives:**
  - *A browser extension:* another thing to install on each computer, and none on a phone.
  - *`site.footer` with a permission:* a site that draws its own footer decides whether it shows at all.
  - *A hook, not a slot:* nothing on the server needs to know.
- **Consequences:**
  - A visitor downloads nothing more: a part is loaded only for those who may see it.
  - Staff who hold the permission make one read more on each page.
  - The spec is 1.29, a minor. The kernel is `0.1.0-dev.34`.
- **See:** SPEC 6 and 8; `kernel/web/src/slots/SiteTools.tsx`; `modules/snag-list/MODULE.md`.
