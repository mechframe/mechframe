# 0084: featured 0.2.1's uploads in the picker, kinds on items and its uses

- **Date:** 2026-12-01
- **Status:** Decided. The owner approved `dev plans/contracts/video-and-players.md` on 2026-11-29 as recommended ("Approve as recommended"), whose §2 G is this one; the owner split §2 G the same day, the players the site names going first as featured 0.2.0. Applied with featured 0.2.1.
- **Context:**
  - VM Website's ask P1: Players' Add track has "Upload a track", each file a single in Music (discography 0.1.6, `refs.upload`) added to the player's list. Ask C's videos need "Upload a video" in Add video the same way, a kind on each, and "Used in" on Media (hook 11's `USES`, decision 0081).
  - VM Website's board check of 0.2.0 asked F1, F2 and F4 of featured's look, and drew the picker's upload rows ("Add track", "Uploading track").
- **Decision:**
  1. **The picker** draws the `refs.upload` entries of the type it adds, to a person holding the entry's permission and `featured.placement.manage`. featured imports no module: the entry's `lazy` gives the uploader.
  2. **Players holds the uploads, not the picker.** A file's row says its percent until the thing is made; the thing then joins the list (the picker reads it back, newest edit first, to show it as the site does), and its row says `readiness`' words until that answers null, when the list's row reads it again. A failed `readiness`, or a refusal that asking again won't change, stops the asking and stays on the row.
  3. **One file at a time**, in the order chosen, so a batch of 60 MB masters isn't sent all at once; a waiting file's row reads 0%.
  4. **Cancel** stops a file until its last byte is in. After that the module is making the thing and a cancel couldn't stop it, so the button is off.
  5. **Leaving the page** while a file goes asks first ("A file is still going up"), as an unsaved list does. Closing the picker or changing tabs stops nothing.
  6. **While a save is on its way**, an upload is the one thing that may change a list: what lands is kept as a change on the saved list, at its new version, for the next save.
  7. **Kinds on items** (`featured_0003`): `RefIn.kind` and `RefShown.kind`, refused as a link's is (`featured.unknown_kind` at `items.<n>.ref.kind`). A `ref` that leaves `kind` out keeps the kind its placement has, while the player has it (a kind the site's code stopped naming is refused, as one sent is): Players leaves it out for an item whose module is off, which it can't show, and a client that knows no kinds loses none.
  8. **Uses** (`refs.py`'s `USES`): every placement of an item whatever its dates, answered as one `Use("<player's name> player", "/admin/featured?slot=<key>")` for each player holding it. A `Use` is a place, so the same thing twice in one player is one.
  9. **A video's picture** is 16 by 9 for a type named `<module>.video`: featured knows the shape from the name, not from media.
- **Alternatives:**
  - The uploads in the picker's own state. Not taken: closing the dialog would either stop them or lose what they made.
  - A route of featured's to read one thing by type and id after an upload. Not taken: the picker's read already answers it, and the contract adds no route.
- **Consequences:**
  - A site's own code reading a slot gets `ref.kind`.
  - Downgrading `featured_0003` clears items' kinds, which 0.2.0's check refuses.
  - media's "Used in" and its held delete now answer for Players' lists; a video placed there can't be deleted until it's removed.
- **See:** `dev plans/contracts/video-and-players.md` §2 B and G, §3 and §7; decisions 0072, 0073, 0081, 0082 and 0083.
