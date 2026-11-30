# 0082: Hook 12, the site's options, so a site's code can give a module what it depends on

- **Date:** 2026-11-29
- **Status:** Decided. The owner approved `dev plans/contracts/video-and-players.md` on 2026-11-29 as recommended ("Approve as recommended", its seven answers), whose fourth answer is this one. It turns around what decision 0073 declined as "a new kind of site file the kernel reads", now that the owner asked for it. Applied with #183; featured 0.2.0 (players the site names, #186) is the first module to fill it.
- **Context:**
  - VM Website's ask P2, from the owner's first use of Players on staging (2026-11-28): "how in the world is the system supposed to know where to put the player?". The site's pages draw each player (`useFeatured("spotlight")` on the homepage), so which players exist and where each shows is the site's code's to say, not the owner's: a player the owner made on the admin shows nowhere until a developer writes a page for it.
  - featured's settings are the owner's (`kernel.settings`, changed on the admin), and a migration of the site's own would need a site Alembic branch and a migration for each change of place.
  - Other modules will have choices of the same kind: which forms a page draws, which of a module's lists a site's layout uses.
- **Decision:**
  1. **A module that takes options** gives the type it takes as `SITE_OPTIONS` in its `__init__.py`, found by `load_module` beside `CSP` (`InstalledModule.site_options`), and names it with an example in its `MODULE.md`. The type checks its own value as it's made (featured's `Players` refuses a repeated key), so a site with a bad value fails at its import.
  2. **The site gives the value** in its new `backend/app/site/options.py`, `OPTIONS: dict[str, object]`, by module id, empty in a new site. `app/main.py` hands it to `create_app(options=OPTIONS)`, `app/worker.py` to `create_worker(options=OPTIONS)`, and `app/seed.py` and `app/owner.py` to `assemble(options=OPTIONS)`, so every process the site starts reads the same. The harness has `harness/options.py` for its own app, worker and seed; its test app `build_test_app(options=)` gives none unless a suite passes them.
  3. **The start refuses** an id that isn't installed, a module that takes none, a value that isn't the module's type, and a `SITE_OPTIONS` that isn't a type: `RuntimeError("Refusing to start: ...")`, as for every other part `assemble` checks.
  4. **The module reads it** with `kernel.site_options(module_id)`: the value, or None when the site gives none, and works as it would with no site code then (featured keeps New player). `assemble` installs it at each start, replacing the last.
  5. **An option is never a setting.** What an owner changes on the admin stays the module's `Settings`; an option is what the site's code depends on. No table and no route of the kernel's.
- **Alternatives:**
  - featured's own `name_players(...)` call from the site's `app/main.py`, with no kernel change. Rejected (§8, 4): the worker, the seed and the owner's link would each need the call too, and the next module with such a choice would add its own.
  - A migration of the site's own for its players. Rejected (§8, 4): a site Alembic branch, and a migration for each change of place.
  - A manifest field for the type. Rejected: the type is Python the site imports from the module's `public.py`, and an agent reads it in `MODULE.md`; `module.json` holds facts read before any code runs.
- **Consequences:**
  - SPEC 4's layout gains `app/site/options.py`; SPEC 6 `site_options` and `create_app(options=)`; SPEC 7 `__init__.py`'s `SITE_OPTIONS`, a paragraph on the site's options and the hooks index's row 12.
  - `module-contract-lint` gains a line, and the owner's account copy needs the same edit (`docs/SKILL-BACKLOG.md`).
  - A site made before this takes it with `mechframe upgrade kernel`: it writes `app/site/options.py` where the site has none (a file new in the template's site folders), and the four processes' changes three ways, a diff where the site changed one too.
  - featured 0.2.0 is the first module to take options (`featured.public.Players`).
- **See:** `dev plans/contracts/video-and-players.md` §2 C and G and §8, 4; decisions 0009, 0048, 0052 and 0073.
