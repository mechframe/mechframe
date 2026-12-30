# 0134: What staff write keeps its versions, and a delete waits 30 days in a trash (hook 15)

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/revisions.md` on 2026-12-29 ("Approve all, Backups first"), whose first PR this is.
- **Context:**
  - A save wrote over what was there, and a delete was final: twelve editors' dialogs said so. An optimistic `version` stops two people writing over each other. It doesn't help one person undo their own mistake.
  - What Delete does can't depend on whether another module is switched on, and a trash that can be removed is a way to lose things. So it's the kernel's, as taxonomy, search and the moderation queue are, and each module fills one hook.
  - Every module's public pages already ask only for what's live. A `deleted_at` column would have added a second question to each of those queries, and one forgotten would show a deleted thing.
- **Decision:**
  1. **Hook 15, a module's `revisions.py`:** `REVISIONS`, a `revisions.Source` for each type of thing staff write, whose manifest entry says `"revisions": true`. The start refuses one without the other, a type that isn't the module's own, and a permission its manifest doesn't list. A type nobody registered raises `revisions.Unknown` when a save names it.
  2. **A source reads and writes through its module.** `fields` answers the title, whether the site shows the thing, and what its editor saves. `put_back` is the module's own save, with its checks and its 409. `make_again` is its own create, under the old id. `let_go` is what its delete put off. The kernel stores JSON and never a module's row.
  3. **Three calls in a service, each in the caller's transaction.** `before` when a save holds the row and hasn't changed it, `keep` once it has, `trash` before a delete takes the rows away. `before` is what lets a thing older than this hook keep the words its first save replaces. It costs a read when a version says so already.
  4. **A version is the thing as a save left it.** A save that changed nothing keeps nothing. One person's saves within 10 minutes of the first are one version, unless the thing went live or was taken down between them, or one of them brought something back. The newest 50 of each thing are kept. The newest is what the site shows, because in every module a save of a live thing goes live at once, so "This is live" is worked out when it's read and no flag is kept in step.
  5. **The trash is a copy, and the rows go.** `kernel_trash` holds the fields, and beside them `aside`, what the editor doesn't change but making it again needs (the day a post first went live, so its followers aren't written to twice). The module deletes its rows as it did. No query of anyone's has to know.
  6. **What a delete can't take back waits for `let_go`:** freeing pictures, deleting uploaded files, forgetting plays. It comes after 30 days, by `kernel.empty_trash` each day, each thing in a transaction of its own, or at once by Delete forever. One that raises stays, and is tried the next day.
  7. **A thing restored is a draft with its old id,** never live by surprise, so its comments, reactions and links are its own again. If its address was taken meanwhile it gets the next free one. What couldn't come back is named to whoever restored it.
  8. **The permissions are the module's own.** The one its editor saves with sees the versions and brings one back; the one that deletes sees it in the trash. `edit_own` and `delete_own` are for a member's own things. Trash shows only the kinds a person may delete, so its page names no permission, and the sidebar names it only to someone it's for.
  9. **Others ask the trash before they clean up.** `revisions.trashed` answers which things are in it, the parts of a trashed thing included (a release's tracks). media refuses to delete a picture something in the trash uses, and reactions' weekly sweep leaves a trashed thing's reactions. media 0.2.15 and reactions 0.2.2.
  10. **People.** A version names who saved it by id, and that goes with the account. A thing that is somebody's (`Fields.owner`, a member's profile) goes with them: its versions, and its place in the trash, when the account is erased (hook 7 is unchanged). After a restore from a backup, what's in the trash gets its 30 days again (hook 13).
  11. **The web:** `<History>` in an editor's bar, `useTrashNote()` for the note after a delete, and `/admin/trash`. A note of the kit's can carry one `action`; one that does stays 10 seconds, not 8, and as long as the pointer or the keyboard is in it. It's never the only way: Trash has the same Restore.
  12. **50, 30 days, 10 minutes and 1 MiB are constants,** not settings, until a site asks.
  13. **The kernel is `0.1.0-dev.15` and the spec is 1.8,** a minor: it adds, and breaks nothing. A module that gives no source stays as it was, and its dialog goes on saying the delete is final.
- **Alternatives:**
  - **A `deleted_at` column in every module.** Rejected: every query, unique address and count would have to leave trashed rows out, and one that forgot would show them.
  - **Postgres triggers that copy each row.** Rejected: a post is rows in several tables (its terms, its related posts), and a copy of rows can't be put back through the module's own checks.
  - **A module of its own.** Rejected: see Context.
  - **Keeping what changed, not the whole thing.** Rejected: a version would be readable only through all the ones before it, and pruning to 50 would mean rewriting them.
  - **A live version kept beside the newest.** Rejected: in every module here a save of a live thing goes live at once, so the two would always be the same row.
  - **An Undo that waits before it deletes.** Rejected: the thing would stay on the site for those seconds, and closing the tab would lose the delete.
- **Consequences:**
  - A module's `deleted` event still goes out when its thing goes to the trash, so a listener that cleans up for good (discography's, when a roster profile is deleted) moves that part to its own `let_go`. Each is met as its module takes the hook, in the PRs that follow.
  - Deleting a thing no longer frees its pictures at once. media says why when someone tries to delete one: it's in Trash.
  - A version too big to keep is listed with its day and its person, and can't come back. The trash keeps a thing whole whatever its size.
  - A copy of the site's words is held for each save. 50 versions of a long post are about half a megabyte.
- **See:** `kernel/backend/kernel/revisions.py` and `revisions_routes.py`; `kernel/migrations/0026_revisions.py`; `kernel/web/src/revisions/` and `src/admin/Trash.tsx`; `kernel/tests/test_revisions.py`, `kernel/tests/contract/test_hook_revisions.py` and `kernel/tests/e2e/revisions.spec.ts`; SPEC sections 4 to 8 and 10; decisions 0037, 0052, 0092, 0100, 0102, 0105, 0126 and 0130.
