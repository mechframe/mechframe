---
feature: revisions, a history of every save and a 30-day trash, for every module that has something staff write (a kernel hook)
status: approved
approved: 2026-12-29, the owner ("Approve all, Backups first")
plan: docs/plans/module-roadmap.md, the Care group (picked first by the owner, 2026-12-29)
pr: the kernel's part first (decision 0134), then a PR for each group of modules (§4)
---

# Contract: `revisions`

## 1. Goal

Nothing staff write is lost by a wrong click. Every save of a post, a page, a product or an album keeps the version before it, to look at and bring back. Deleting one puts it in a trash for 30 days, with Undo right there in the note that says it's gone.

**Why:** today a save writes over what was there and a delete is final, and the delete dialogs of twelve editors say so ("This can't be undone", "It goes for good"). An optimistic `version` number stops two people writing over each other. It doesn't help one person undo their own mistake.

**It belongs in the kernel, not in a module of its own.** What Delete does can't depend on whether another module is switched on, and a trash that can be uninstalled is a way to lose things. Taxonomy, search and the moderation queue were settled the same way. Each new module that comes without it is one more to go back to, so it's cheapest now.

## 2. Interfaces

**For staff**

- **History,** a button in each editor: the saves, newest first, with who and when, and "This is live" on the one the site shows. Choosing one shows what differs from now, field by field, with added and removed words marked. **Bring back this version** saves it as a new version, so bringing back can itself be undone. When the thing is on the site, the dialog says that the change shows at once.
- **Delete** says "It goes to Trash for 30 days" in place of "This can't be undone". The note after it, "Moved to Trash", has **Undo**, and stays 10 seconds, or as long as the pointer or the keyboard is on it.
- **Trash,** `/admin/trash`: what's in it, who deleted it and the day it goes for good, for the kinds that person may delete. **Restore** and **Delete forever**, one at a time. No button empties it all.

**A thing brought back from the trash is a draft,** never live by surprise, with the same id, so its comments, reactions and links are its own again. If its address was taken meanwhile it gets the next free one. Whatever couldn't come back (a picture deleted since, a category that's gone) is named in a note.

**The hook, `revisions.py`'s `REVISIONS`** (the next free number), one source for each type of thing:

```python
class Posts(revisions.Source):
    type = "blog.post"
    label = "Post"
    edit = "blog.post.write"       # who sees its history and brings a version back
    delete = "blog.post.publish"   # who deletes it today, so who sees it in the trash

    async def fields(self, db, id) -> revisions.Fields | None      # title, live, and what the editor saves
    async def put_back(self, db, id, fields, *, version, by) -> revisions.Restored
    async def make_again(self, db, id, fields, *, by) -> revisions.Restored
    async def let_go(self, db, id, fields) -> None                 # after 30 days, or Delete forever
```

- `put_back` goes through the module's own save, with its checks and its `version` (409 when someone saved meanwhile). `make_again` goes through its own create, under the old id, as a draft.
- `Restored(version, left_out: list[str])`: the words for what couldn't come back.
- **Fields from an older release:** one the type no longer has is dropped; one it didn't have yet stays as the thing has it now.
- **Never kept in the fields:** a sign-off, a published state, a stock count, a price Stripe holds. A dish brought back needs signing off again; a product keeps today's stock.

**In a module's service,** two lines:

- `await revisions.keep(db, type, id, by=by)` in each save, in its transaction. A save that changed nothing keeps nothing. One person's saves within 10 minutes are one version, unless it went live between them.
- `await revisions.trash(db, type, id, by=by)` at the start of its delete. The module then deletes its rows as it does today, so no query anywhere has to know about the trash. **What it no longer does there moves to `let_go`:** freeing its pictures (`media.release`), deleting uploaded files, forgetting play counts. So a restored album still has its songs.
- `await revisions.forget(db, type, id)` in its `delete_user_data`: an erased person's things never rest in a trash.

`revisions.trashed(db, type, ids)` says which are in it: `reactions`' weekly sweep asks it before it deletes the reactions of a thing it can't find.

| Route, under `/api/kernel/admin` | Permission |
| --- | --- |
| `GET /revisions?type=&id=&cursor=`, `GET /revisions/{id}` | the type's `edit` |
| `POST /revisions/{id}/restore` `{version}` | the type's `edit` |
| `GET /trash?cursor=` | any type's `delete`, showing only those types |
| `POST /trash/{id}/restore`, `DELETE /trash/{id}` | the type's `delete` |

**Web, `@/kernel`:** `<History type id version onRestored />` for an editor's bar, and `toast({ …, action: { label, run } })`, which the kit's note doesn't have today.

## 3. Data

The kernel's next migration, not destructive:

| Table | Columns |
| --- | --- |
| `kernel_revision` | `id`, `type`, `thing_id`, `number` (one of each per thing), `title`, `fields` (jsonb), `live`, `by_id` (null once that account is gone), `at` |
| `kernel_trash` | `id`, `type`, `thing_id` (one of each), `title`, `fields` (jsonb), `by_id`, `at`, `until` |

- **Kept:** the newest 50 versions of each thing, and always the one that's live. A thing's versions go when it's let go.
- **Size:** up to 1 MiB of fields. Over it the save still works, and the history says that version was too big to keep.
- **`kernel.empty_trash`,** daily, lets go of each thing past its day in a transaction of its own. One that fails stays and is tried the next day.
- Both 50 and 30 are constants, not settings, until a site asks.

## 4. Files

One PR each, in this order, so that each is small enough to check:

1. **The kernel:** `revisions.py`, its models, migration and routes, Trash, `<History>`, the note's action; `media`'s and `reactions`' checks; the harness's `probe` and the contract test; SPEC 6, 7, 8 and 10 (a new minor version), a decision record.
2. `blog` and `pages`.
3. `shop`, `portfolio` and `roster`.
4. `discography` and `dishes`.
5. `episodes`, `swap-picker`, `nutrition-facts`, and `campaigns`' unsent emails.
6. `modules/_template`, so that every module after this has it from its first day.

A module with no source stays as it is today, and its dialog goes on saying the delete is final.

## 5. Conventions this follows

Decisions 0052 (hooks, and the contract test each one brings), 0037 (audit: each version brought back, each thing trashed, restored and let go), 0092 (a delete still waits for `refs.uses`: a thing in a player's list can't go to the trash either), 0105. `kernel_setting_version` already keeps the site's settings this way.

**VM Website's boards** draw the delete dialogs, and the editors' bars. Their words change with step 2 on, and the owner sees them drawn first.

## 6. Non-goals

- What visitors write: comments, messages, orders, sign-ups. Moderation and their own modules hold those.
- Media's files themselves: deleting a picture stays final, and is refused while a thing uses it, one in the trash included.
- Saving as you type, two people editing at once, and naming a version.
- Putting the whole site back to a day: that's `backups`.

## 7. Acceptance

- **Failing first:** a post changed and saved reads as it did, words, cover, category and related posts, after Bring back this version. A post deleted and restored has its id, comments and reactions.
- The contract test runs on every type with a source: save, change, bring back, delete, undo, delete forever, each through the module's own routes.
- Restoring over someone else's save is 409, and nothing changes. Two people restoring the same thing from the trash: one does.
- A live post trashed answers 404 at once, and is a draft when it's back. Its old address, taken meanwhile, isn't taken from the new post.
- A picture used only by a thing in the trash can't be deleted, and can once it's let go. An album let go leaves none of its files in the bucket; one still in the trash keeps them all.
- Someone who may not delete a type gets 403, and never sees its things in Trash.
- An erased person's profile is in no revision and not in the trash.
- A module that calls `keep` and gives no source fails the start, by name.
- `<History>`, the note's Undo and Trash by keyboard alone, axe clean, at 1440 and 390 px in both themes.

## 8. As built

Made while building the kernel's part, each inside what's above:

- **`before`,** a third line in a save, called once it holds the row and before it changes it. Without it a thing written before this hook would lose its words to its first save, since no version said them yet. It costs one read when a version already does.
- **A new version merges into the last** only when the same person saved, within 10 minutes of the *first* of those saves, with the thing as live or not as it was, neither was a bringing back, and the site didn't show it between them. A version nothing may join says so (`began_at` null): `kernel.lifecycle` marks it as it publishes the thing, so no module has to.
- **"This is live" is worked out when it's read:** the newest version, when the site shows the thing. In every module a save of a live thing goes live at once, so nothing had to be kept in step, and the one that's live is always among the 50.
- **What a version holds:** `values` are what the editor saves. Beside them the trash alone keeps `aside`, what making the thing again needs and nobody edits (the day a post first went live, so a restored one doesn't write to its followers twice), and `holds`, what's inside it (a release's tracks), so `trashed` answers for those too. What's in the trash is kept whole whatever its size.
- **`Fields.owner`:** whose the thing is. It gives `edit_own` and `delete_own` something to go by, and lets the kernel itself let go of an erased person's things (a thing that's somebody else's by then loses only the versions from when it was theirs); `forget` stays for a module that has to do more. `Source.people` names the fields that hold an account's id (a post's author): the kernel shows the name, and empties the field in every version and in the trash when that account is erased.
- **The manifest says it too:** `content_types[].revisions: true`, checked against `REVISIONS` both ways as the site starts, each permission against the manifest's list. So a site can't start with a type that claims to be safe and has no source. A start can't see that a service calls `keep`, so `tests/test_revisions_calls.py` holds each module's calls to its manifest instead, by name.
- **A type's permissions are the whole answer.** Trash has none of its own: it shows the kinds a person may delete, the sidebar names it only when there are any, and someone with none who goes there by hand gets the no-access page.
- **`GET /trash/kinds`** tells the sidebar and the page which kinds those are. `GET /trash?type=&thing=` finds one thing, which is how the note's Undo works: a module's delete route answers as it always did.
- **The note says "“Spring tour” moved to Trash."** After Undo it says "“Spring tour” is back, as a draft.", what couldn't come, and has Open. A thing with no draft of its own (a song, back on an album that's on the site) is "back, and on the site": the answer's `live` says which.
- **Who, in the history,** is a name or an address, asked for as it's shown and never stored. A version that stood before versions were kept, or whose account is gone, says "Someone".
- **What differs** is worked out in the browser, by lines and then by words, from the two versions the server sends as plain words. An id reads as its name (`Source.words`).
- **A site put back from a backup** gives what's in the trash its 30 days again (hook 13), so a copy made three weeks ago doesn't empty it on its first night.
- **The audit log** has four entries more: a thing trashed, restored and let go, and a version brought back. Activity's filter names them "Versions and trash".

Made while the modules took it on:

- **What a delete put off is all of it:** freeing pictures, deleting audio files, and the module's own "deleted" events, since each tells others to let go of what they keep (comments, reactions, what a version of a dish was linked to). They go out from `let_go`, 30 days later.
- **On the site, a version comes back only for someone who may save there.** A dish's needs its signer and counts as their sign-off; a swap picker's and a nutrition panel's need the permission that puts one live, and ask for another look, since they were read beside the dish as it was then.
- **A place with a new thing in it keeps that one.** Restoring a swap picker or a panel whose place or thing has another is refused, and says so, rather than taking either away.
- **Stock isn't in a version.** A product's prices and words come back, and its counts stay as they are.
- **A song has no draft of its own:** restored onto a release that's live, it's on the site again at once, and the note says so.
- **An unsent email a restored site found half sent** still knows who had it when it's back from the trash. The trash keeps those subscribers' ids and no address.
- **`closeNotes` in the browser tests:** the notes lie over an editor's top buttons for some seconds, so a test closes them, as a person would, instead of waiting.
- **`modules/_template` has it** as every hook: `revisions.py` with an example, which `tests/test_revisions_calls.py` holds to what the start checks.
