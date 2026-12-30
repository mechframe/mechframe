"""my-module: its versions, and the trash (kernel.revisions, hook 15, decision 0134).

Each type of thing staff write and delete gets a source here, and module.json's
`content_types` names the same type with `"revisions": true`. The start refuses
either one without the other. Its editor then lists its last 50 saves and brings
one back, and a delete waits in Trash for 30 days. For example:

    class Items(revisions.Source):
        type = "my-module.item"
        label = "Item"
        edit = "my-module.item.manage"
        delete = "my-module.item.manage"
        link = "/admin/my-module/{id}"
        labels = {"title": "Title", "slug": "Address", "text": "Text"}

        async def fields(self, db, id):
            item = await db.get(Item, id)
            return None if item is None else revisions.Fields(
                title=item.title,
                live=item.status == lifecycle.PUBLISHED,
                values={"title": item.title, "slug": item.slug, "text": item.text},
                aside={"version": item.version, "created_at": item.created_at.isoformat()},
                saved_at=item.updated_at,
            )

        async def put_back(self, db, id, values, *, version, by):
            item = await service.change(db, id, version, values, by=by)
            return revisions.Restored(item.version)

        async def make_again(self, db, id, fields, *, by):
            kept = dict(fields.values)
            kept["slug"] = await service.free_slug(db, fields.values["slug"])
            item = Item(
                id=id,
                version=fields.aside["version"] + 1,
                created_at=datetime.fromisoformat(fields.aside["created_at"]),
                **kept,
            )
            db.add(item)
            await db.flush()
            moved = kept["slug"] != fields.values["slug"]
            return revisions.Restored(item.version, ["its address"] if moved else [])

        async def let_go(self, db, id, fields):
            await media.release(db, owner=f"my-module:item:{id}")

    REVISIONS = (Items(),)

`values` is what the editor saves, and never what bringing it back must not
change: a sign-off, a published state, a stock count, a secret. `aside` is what
making it again needs besides, and only the trash keeps it. `put_back` goes
through the module's own save, with its checks and its 409. `make_again` makes a
draft under the old id, and what can't come (an address taken since, a picture
gone) is named, as it reads in the middle of a sentence. `let_go` does what the
delete put off: it frees pictures, deletes files, emits `my-module.item.deleted`.
A value that's an id gets its words from `words`, and one that's an account's id
is named in `people`.

The service says when, each in the transaction that holds the thing's row:

    await revisions.before(db, "my-module.item", item.id)      # a save, before it changes anything
    await revisions.keep(db, "my-module.item", item.id, by=by)  # a save, and a create, after
    await revisions.trash(db, "my-module.item", item.id, by=by)  # a delete, before its rows go

The editor's bar draws `<History type="my-module.item" id version unsaved
onRestored />`, its delete dialog says "It goes to Trash for 30 days, and can be
brought back from there.", and the delete answers with `useTrashNote()`'s note,
which has Undo. In MechFrame's own repository `tests/test_revisions_types.py`
asks for a recipe of each type, and saves, brings back, deletes and restores one.

A module whose staff write nothing they could lose deletes this file, and its
delete dialogs go on saying a delete is final.
"""

from __future__ import annotations

from kernel import revisions

REVISIONS: tuple[revisions.Source, ...] = ()
