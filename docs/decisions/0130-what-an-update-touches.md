# 0130: what an update touches, said in `updates.json`; and a migration that only adds

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR, parts 2 and 3 of `dev plans/contracts/site-updates.md`. The owner chose the approach on 2026-12-30 ("Automatic, test site first"), with designs, settings and money waiting for a yes.
- **Context:**
  - A site that takes updates by itself must know which ones to hold. The files alone don't say: a stylesheet's comment and a new color are the same kind of change.
  - Until now whoever took an update read its pull requests to find out.
  - A site that goes live unwell has to go back at once, at night, with nobody there. A host puts the last version's code back, never its database.
- **Decision:**
  1. **`updates.json`, beside `advisories.json`,** holds an entry for each change a site's owner may want to see first: `{id, module, version, theme, touches, says}` (SPEC 13). `touches` is any of `design`, `settings` and `money`, or empty; `says` is one plain sentence, the one the owner reads.
  2. **CI asks for an entry where a change could touch a site:** a stylesheet a site gets, a theme's `tokens.css`, a new name in the template's `.env.example`, or anything a site gets of `payments` and of each module that requires it. It compares the pull request with `main`, with Git and Python alone, in seconds. An entry that touches nothing passes: the point is that someone looked.
  3. **An entry is new to a site by commit for the kernel, by version for a module.** The lock holds the kernel's commit and only a version for a module, so a module's entry names the version that brings it, and that version must be new in the same change.
  4. **`mechframe upgrade --json`** answers what a run brings and `held`, each reason to wait in words an owner can read: a conflict, a required setting, a destructive migration, an entry that touches anything, or a refusal. Without `--json` the same reasons are printed.
  5. **A copy from before `updates.json` is held once,** since nothing says what the changes since it touch.
  6. **A migration not marked `destructive` leaves the version before it working** (SPEC 10). `tests/test_migrations_only_add.py` reads every migration and refuses one that drops or renames a table or a column, changes a type, makes a column required, or adds a required one with no server default. One written before the rule, the kernel's `0008`, is named there.
- **Alternatives:**
  - *Working it out from the files:* it can see a color, not whether anyone would mind, and it would hold every module's every stylesheet.
  - *A label on the pull request, or a line in the commit:* neither is in the clone a site reads, and nobody can put either right later.
  - *A field in each module's `CHANGELOG.md`:* written for developers, one format per module, and the kernel has none.
  - *`mechframe upgrade` that takes only what isn't held:* updates come in order, and a change after a held one may need it.
  - *Going back by the migrations' downgrades:* what people did on the site since would go with them.
- **Consequences:**
  - A pull request that changes how something looks, or a module that takes money, has one more line to write.
  - The check can't see a look that changes in a component's code alone. The author still has to say so; the test site and its owner's eye are the net under it.
  - A change that takes something away is two versions: add beside, then take away.
  - The spec is 1.4, a minor: it adds, and breaks nothing.
- **See:** SPEC 10, 12 and 13; decisions 0049, 0053 and 0129; `cli/mechframe/updates.py`; `tools/updates.py`; `cli/tests/test_updates.py`; `tests/test_updates.py`.
