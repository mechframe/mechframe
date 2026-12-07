---
feature: Account pages, hook 11's third part (`refs.py`'s `PAGES`), and roster 0.1.4 filling it (decision 0090)
status: approved
approved: 2026-12-07, the owner ("Approve as written")
plan: `dev plans/contracts/community-dms.md`, "Changes after approval", 2026-12-07 (the owner's DM1 call, "Small kernel hook")
pr: — (read from GitHub just before the push)
---

# Contract: account pages

## 1. Goal

A module that shows people (community's names, later a profile card anywhere) links a person's public page, such as an Artist's roster member page, without knowing which module has it. A site without such a module shows no link and loses nothing.

## 2. Interfaces

Hook 11's file and `Ref` are reused (decision 0072): a third part beside `REFS` and `USES`, not a new extension point.

- **The part:** `refs.py`'s `PAGES`, each a `refs.Pages`:
  ```python
  class Pages(ABC):
      @abstractmethod
      async def pages(self, db: AsyncSession, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Ref]:
          """The accounts among `ids` with a page the site shows now, by account id: an id left out has none."""
  ```
  The `Ref` is the module's own thing (roster's profile: its id, name, line, picture), with `path` its page and `live` true.
- **The read:** `await kernel.refs.pages(db, ids) -> dict[uuid.UUID, Ref]`, at most 200 ids (`MAX_IDS`), each asked once.
  - Only the modules that are on are asked, in module id order; the first page for an account wins.
  - An answer for an id not asked, one not `live` or without a `path`, or anything but a `Ref` is dropped.
  - **A source's failure is no page:** one that raises is logged by its module and its error's type, never its message, and the next still answers. Each is asked in a savepoint, as entitlements' sources are, so a missing link never fails the page showing the name.
- **The start's check:** `refs.build_pages` refuses, naming the module, anything in `PAGES` that isn't a `refs.Pages`.
- **Discovery:** `InstalledModule.account_pages`, read from `<id>/refs.py`'s `PAGES` beside `REFS` and `USES` (`kernel/backend/kernel/modules.py`); `refs.install(..., pages=)`.
- **Nothing on the wire of the kernel's:** no route, table, migration or permission. A module answers a page through its own routes, as a path (`page: str | null`).
- **Roster 0.1.4:** `refs.py`'s `PAGES = (MemberPages(),)`: the shown profiles whose `user_id` is among `ids` (one profile per account, `user_id` is unique), each as `Members` answers it.
- **What it tells:** which account a shown page belongs to, to the site's own modules. Roster's own routes still never answer an account. A module that shows the link MUST show it only beside the name it already shows for that account (SPEC 7).

## 3. Data

None.

## 4. Files

- **Changed:** `kernel/backend/kernel/refs.py` (`Pages`, `build_pages`, `pages`, `install`), `kernel/backend/kernel/modules.py` (`InstalledModule.pages` and its discovery), the `assemble` call that installs refs; `kernel/tests/test_refs.py`; `modules/_template/backend/<id>/refs.py` (an example in its docstring) and `MODULE.md`'s "Extension points"; `modules/roster/backend/roster/refs.py`, its tests, `module.json` 0.1.4, `MODULE.md`, `CHANGELOG.md`; `SPEC.md` 6 (the `refs` row), 7 (the hooks index's Item references row) and its change log; `docs/decisions/0090-account-pages.md` and the decisions index; `skills/module-contract-lint/SKILL.md`; `docs/SKILL-BACKLOG.md` (the account copies). The generated files after the bump.

## 5. Conventions this follows

`kernel/backend/kernel/refs.py` (hook 11) for the part and its checks; `kernel/backend/kernel/entitlements.py` (hook 9) for a source's failure and the savepoint; `skills/mechframe-hook-designer/SKILL.md`.

## 6. Non-goals

- Profile tabs (hook 10) and a `profiles` module: they may give pages later through this part.
- A kernel route answering pages; a page for a guest or a former account.
- Choosing between two modules' pages other than by module id.

## 7. Acceptance

- `kernel/tests/test_refs.py`: two fake modules, one giving `PAGES`, one not, both load; `pages` answers only accounts asked, live with a path; a module that's off isn't asked; the first module's page wins; a raising source is skipped and logged without its message while the next answers; the start refuses what isn't a `refs.Pages`; discovery reads `PAGES` from a module's `refs.py`. A mutant without the "only modules on" line is caught.
- `modules/roster/tests/`: a shown profile's account gets its page, a hidden one's and an unlinked account's none.
- Community 0.2.0's contract tests show the link over HTTP (`dev plans/contracts/community-dms.md`).

## 8. Open questions

None: the owner picked the shape on 2026-12-07.

## Changes after approval

- **2026-12-07, the build:** `InstalledModule.account_pages`, not `.pages`, which was already server copy's `PAGES`. `refs.py`'s `PAGES` and `refs.install(..., pages=)` keep their names: each is scoped to its own file.
