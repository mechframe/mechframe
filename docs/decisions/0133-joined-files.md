# 0133: two changes to a template's file in places apart are joined, and a site's documents hold nothing up

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. Amends 0053, whose table called any file both sides changed a conflict.
- **Context:**
  - A site edits some of the files the template gives it, and is meant to: its README, `web/package.json` for a font or an icon set, and that one's lockfile.
  - MechFrame changes the same files whenever a dependency moves. A dry run of the nightly update (decision 0131) on a real site stopped for exactly these three, over one override's version. Git put all three together by itself.
  - A second site had written that README section over, so there the two did touch.
  - Left so, a site with one package of its own would hardly ever update itself.
- **Decision:**
  1. **Where the site and the template both changed a file and the two changes don't touch,** the site's file takes the new change and keeps its own, as `git merge` would. Git does it (`git merge-file`), against the base commit's copy. Lines that touch or meet are still a conflict, and still stop the whole run.
  2. **Only the template's files,** the pins and the theme's `tokens.css` among them. A copied file of the kernel's or a module's isn't the site's to edit (SPEC 12): one that did has its own version of a feature, and someone should read the two together.
  3. **The run names each one it joined,** and `--json` lists them under `files.joined`. `--merged <path>` still keeps the site's own file, whatever could be joined.
  4. **The nightly job keeps the site's own documents.** A `.md` file both changed and that can't be joined stays the site's, and the update's commit names it. No visitor and no check meets one. By hand it's a conflict still, since someone is there to merge it.
- **Alternatives:**
  - *Only `package.json` and its lockfile, by their keys:* a second kind of merge to keep right, and the README would still stop the run.
  - *Joining every file:* see 2.
  - *Holding a joined update for the owner's yes:* an owner can't tell a right join from a wrong one. The site's checks can: `npm ci` refuses a lockfile that doesn't fit its `package.json`, and pip a pin without its hash.
- **Consequences:**
  - A join can be clean and wrong. Every check the site has runs on it before it goes live, and by hand the run says to look.
  - The spec is 1.7, a minor.
- **See:** SPEC 12; decisions 0053, 0129 and 0131; `gitref.joined`, `cli/mechframe/upgrade.py`, `cli/tests/test_upgrade.py`.
