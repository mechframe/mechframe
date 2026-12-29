"""my-module: what another module may point at (kernel.refs, decision 0072).

Each type of thing another module may pick, list or show as gone (featured's
slots point at tracks and albums) gets a source here. The module that points
stores `{type, id}` and asks `kernel.refs`, so neither requires the other.
For example:

    class Items(refs.Source):
        type = "my-module.item"
        label = "Items"

        async def find(self, db, ids):
            rows = await db.scalars(select(Item).where(Item.id.in_(ids)))
            return {
                item.id: refs.Ref(
                    item.id, item.title, item.summary, None,
                    f"/my-module/{item.slug}" if item.status == "published" else None,
                    item.status == "published",
                )
                for item in rows
            }

        async def pick(self, db, q, *, cursor, limit):
            ...  # newest edit first, matching q, drafts too
            return {"items": [...], "next_cursor": None}

    REFS = (Items(),)

`find` answers drafts too, with `live` saying whether the site shows each now;
an id it leaves out is gone. A Ref may also carry `caution`, words that go
wherever the thing is offered (a dish's allergens), and `changed`, when its
people last put it right, so a module that wrote about it can ask for another
look (decision 0125).

A module that points at other modules' things (featured's slots) may say
where it places them (decision 0081), so the module that owns them shows
"Used in" and holds a delete:

    class Lists(refs.Pointer):
        async def uses(self, db, type, ids):
            ...  # each id placed, with [refs.Use("Spotlight player", "/admin/my-module")]

    USES = (Lists(),)

A save and a delete of the same thing queue rather than race (decision 0092):
the module that points checks each thing it newly stores with
`kernel.refs.find(db, type, ids, pin=True)`, in the transaction that stores
it; the module that owns the things locks its row, then reads
`kernel.refs.uses(db, type, ids, deleting=True)` before it deletes.

A module with a public page for a person (roster's member page) may say
which account each belongs to (decision 0090), so a module that shows names
(community's) links them through `kernel.refs.pages`, without importing it:

    class People(refs.Pages):
        async def pages(self, db, ids):
            ...  # {account id: refs.Ref(...)} for the shown pages of the accounts among ids

    PAGES = (People(),)

A module that neither is pointed at, points nor has pages for people deletes
this file.
"""

from __future__ import annotations

from kernel import refs

REFS: tuple[refs.Source, ...] = ()
USES: tuple[refs.Pointer, ...] = ()
PAGES: tuple[refs.Pages, ...] = ()
