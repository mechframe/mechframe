# 0163: a printed code gives files through downloads, and is its own key

- **Date:** 2026-12-31
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-30 and picked it to be built next on 2026-12-31.
- **Context:**
  - `downloads` hands out private files, but only for what `shop` sold: a grant is made when an order is paid. Nothing gives a file to someone who paid at a merch table.
  - Hook 9 lets a module say who may have a file, with no count: a grant of its own spends no use. A code that's on a card anyone can photograph needs one.
- **Decision:**
  1. **The module `download-codes`** (`dev plans/contracts/download-codes.md`) makes the codes and knows who opened them. It keeps no file and signs no link.
  2. **`downloads.public` gives files for another module** (0.1.15): `give`, `given`, `link`, `allow_more` and `own`, by a source the module names. The grant is downloads' own row, so its uses, its race for the last one, the account's list, staff's Revoke and Allow more, and the erasure are the ones that are there already.
  3. **A code of one's own is its own key.** The first to open it makes the claim, and whoever types it again has the same downloads with what's left of them, on any device. No email, no account, nothing to lose but the card.
  4. **A shared code gives each browser a key,** and each account a place, so coming back takes no second one.
  5. **The code never reaches a log.** It's looked up by its hash, sealed for staff to print again, sent in a body, and after the `#` in a QR code's link.
- **The choices that are easy to change later:**
  - *Five downloads each,* as a purchase has, and a number on every batch.
  - *`/code`,* short enough to say from a stage.
  - *An admin's alone,* not an editor's: it gives away what the shop sells.
  - *One press opens it,* though a scanned code is in the box: a camera's preview or a chat's opens the link too, and shouldn't take somebody's place.
- **Alternatives:**
  - *Its own table of uses, with hook 9's `GRANTS`:* the race for the last download, the revoke and the erasure would be written twice, and staff would look in two places.
  - *An email address asked for first:* it loses the person at the table, and the newsletter is a press away.
  - *Codes people choose, `TOUR25`:* a word is guessed.
  - *A free order in the shop:* an address, a cart and a receipt for a thing already paid for.
- **Consequences:**
  - Nothing new in the kernel or the spec.
  - A grant with no order number is one nobody bought, and downloads says so.
  - A later module that hands files out, `bundles` or a thank-you for joining, has the same five calls.
- **See:** `modules/download-codes/MODULE.md`; `modules/downloads/backend/downloads/public.py`.
