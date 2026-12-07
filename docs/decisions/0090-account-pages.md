# 0090: Account pages, hook 11's third part

- **Date:** 2026-12-07
- **Status:** Decided; applied with roster 0.1.4. The owner picked "Small kernel hook" for DM1 on 2026-12-07, then approved `dev plans/contracts/account-pages.md` as written.
- **Context:**
  - VM Website's Community board (DM1, the owner's answer of 2026-12-05) has an Artist's name open a member's card that links their roster member page. Community 0.2.0 builds that card (`dev plans/contracts/community-dms.md`).
  - Community requires no module, and roster's own routes never answer which account a profile belongs to. A shown profile's `user_id` is that link, and it is roster's alone.
  - Hook 11, item references (decision 0072), already gives every module a `refs.py`, a `refs.Ref` and their discovery. It is keyed by a module's own things, not by accounts. Hook 10, profile tabs, would give a person's page too, but it waits for the `profiles` module in wave 2b, likely after v1.0 (decision 0052, item 11).
- **Decision:**
  1. **A third part in `refs.py`:** `PAGES`, each a `refs.Pages` answering `pages(db, ids)` with a `refs.Ref` for each account among `ids` whose page the site shows now. The `Ref` is the module's own thing, and `path` is its page. A module without pages for people gives no `PAGES` and loses nothing.
  2. **The read:** `kernel.refs.pages(db, ids)` asks the modules that are on, in their id order, each only for the accounts still without a page, so the first page wins.
     - At most 200 ids, each asked once.
     - It drops an answer for an account not asked, one not `live` or without a `path`, and anything but a `refs.Ref`.
  3. **A missing link is never an error:** a source that raises, or answers what isn't a mapping, gives no page.
     - It's logged by its module and its error's type, never its message.
     - Each source is asked in a savepoint, as entitlements' sources are (decision 0052, item 12), so the page showing the name still draws.
  4. **Discovery:** `InstalledModule.account_pages`, read from `refs.py`'s `PAGES` beside `REFS` and `USES`. `InstalledModule.pages` was already server copy's `PAGES`. `refs.install(..., pages=)`, and the start refuses what isn't a `refs.Pages`.
  5. **What it tells:** which account a shown page belongs to, to the site's own modules alone. There's no kernel route, table, migration or permission. A module that shows the link MUST show it only beside the name it already shows for that account.
  6. **roster 0.1.4 fills it:** a shown profile is its account's page (`user_id` is unique, so one profile per account).
- **Alternatives:**
  - Community requiring roster and reading `roster.public`. Not taken: every site with community would have to install roster.
  - A web slot on the card that roster fills. Not taken: the link is the name itself (DM1), and community's server answers carry the names, so the backend is where the page belongs.
  - Waiting for hook 10, profile tabs. Not taken: the owner wants the link in community 0.2.0. Hook 10's `profiles` module may give its pages through this part later.
  - Failing loudly on a source's error, as `refs.uses` does. Not taken: `uses` guards a delete, where a lost use matters; a lost link doesn't.
- **Consequences:**
  - SPEC 6's `refs` row and SPEC 7's hooks index gain `PAGES` and `refs.pages`, and the change log gains a line.
  - `modules/_template`'s `refs.py` and `MODULE.md` name the part. `skills/module-contract-lint` checks it, and the owner's account copy waits for the next skill batch (`docs/SKILL-BACKLOG.md`).
  - Community 0.2.0 gives its `Author` a `page`, read through `refs.pages` (`dev plans/contracts/community-dms.md`, "Changes after approval", 2026-12-07).
  - A site takes the kernel from this release with roster 0.1.4 (`mechframe upgrade kernel`), since roster's `refs.py` names `refs.Pages`.
- **See:** `dev plans/contracts/account-pages.md`; decisions 0052, 0072 and 0081.
