# 0129: `mechframe upgrade <id>...` and `upgrade all`: a module by the kernel's table, everything in one run

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR, part 1 of `dev plans/contracts/site-updates.md`. The owner chose the approach on 2026-12-30 ("Automatic, test site first").
- **Context:**
  - SPEC 12 left a module's `upgrade` until a module had a second version (the owner, 2026-11-20), and 0053 said it could reuse the kernel's table. Most modules now have several.
  - Until now a site took a module by `remove` and `add`. `remove` refuses while another module requires it, so taking `embeds` on a site with seven modules above it meant removing and adding all eight, in the right order. It worked, but a site's edit in any of them went without a word.
  - A module and the kernel build it requires (decision 0102) can't be taken one after the other without the site failing `check` in between.
  - A site that updates itself needs one command, whole or not at all, that says no before it writes.
- **Decision:**
  1. **`mechframe upgrade` takes `kernel`, one or more modules' ids, or `all`,** with 0053's `--from`, `--merged` and `--dry-run`. `all` is the kernel, the template and every module the site has, from one commit, through one journal.
  2. **A module's files follow 0053's table, with the lock's hashes as the base.** The lock already holds one for each file, so it needs no commit for a module, and its schema doesn't change. Only a conflict's diff needs the old copy itself: it's looked up by its hash in that file's history. Where it isn't there (`add` copies the working tree, committed or not), the diff says so and holds the whole new file.
  3. **What the site would end up with is checked before anything is written,** as `add` checks it: each module's `requires.kernel` and `requires.modules`, conflicts either way, and settings another module or the site sets. Only what this run has a part in: it doesn't refuse for a fault that was there and that it leaves alone. `upgrade kernel` alone still doesn't check; `mechframe check` does, after.
  4. **A module's settings go into the site's files,** `.env.example` and `.railway/railway.ts`, as `add` writes them, and only when the module's own list changed. New ones are printed. The kernel's are still only printed (0053).
  5. **It never goes back.** A `--from` the site's kernel commit is already past, or an older version of a module, is refused, for `upgrade kernel` too: the site's database has run migrations the older copy doesn't know.
  6. **`all` leaves a module the ref doesn't have** as it is, and says so. Naming one is refused.
  7. **There's no `mechframe diff`:** `upgrade --dry-run` says what would change, and a conflict writes its diff. SPEC 12's line for it goes.
- **Alternatives:**
  - *A commit for each module in the lock:* exact, but it changes the lock's schema, which every older checkout then refuses, for something only a conflict's diff reads.
  - *`upgrade all` as a loop of single upgrades:* a refusal half-way would leave a site between two versions.
  - *Packages instead of copies:* updates at once, but on every site at once, and it undoes 0002.
- **Consequences:**
  - One command brings a site up to date. A real site's last nine updates, run again from its history, each gave the files the update by hand gave.
  - `upgrade` needs a full clone: a shallow one lacks the commits the lock names.
  - The spec is 1.3, a minor: it adds, and breaks nothing.
- **See:** SPEC 12 and 13; decisions 0002, 0050, 0053 and 0102; `cli/mechframe/upgrade.py`; `cli/tests/test_upgrade_modules.py`.
