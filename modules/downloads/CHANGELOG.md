# Changelog: downloads

## 0.1.18

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): buyers' names and addresses are made up, and each key that opens a file is another; the files' list stays.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.17

- Fixed: a purchase whose chargeback was lost says so. It went on saying "On hold", and told its buyer that their bank was still looking into the payment. The account's Downloads and the emailed key's page say **Closed** now, and that the bank gave them the payment back. Staff read **Chargeback lost**, and why Resend download links sent nothing. The words alone change: what was closed stays closed (decision 0164).
- Added: `lost` beside `held` on a purchase, for its buyer, by its key and to staff, and on the 409 `downloads.held`. `public.ts` gains `LOST` and `closedWords`, for a site's own Downloads pages.
- **To upgrade:** copy the module's files again over the site's, then migrate: `downloads_0003` adds `downloads_hold.lost`. Take shop 0.1.19 with it, which says when a chargeback is lost. With an older shop it's On hold, as before. A site that draws its own Downloads page shows `closedWords(item)` where it says On hold.
- A chargeback lost before the update goes on saying On hold here, unless the bank changes its mind: shop told of it once, before there was a word for it, and nothing tells of it again. Orders says it was lost.
- Tests: each seen failing first.

## 0.1.16

- Added: another module may give files out without selling them (`public.py`'s `give`, `given`, `link`, `allow_more`, `own` and `in_account`, decision 0163). `download-codes` does, for a code printed on a card. What's given is a purchase in every way but two: no key is emailed, and no order is named.
- Added: `kindAndSize` in `public.ts`, "Video, 1.2 GB".
- Changed: a file nobody bought says "Yours since March 3, 2026" in the account, and "Not sold" to staff, with no links to send again. A file that can't be deleted says it was "bought or given" so many times.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. On a site with nothing given, only those last words differ.
- Tests: given once whatever it's asked, an account's from then on, more allowed and nothing back that was revoked, and off the Dashboard.

## 0.1.15

- Fixed: in **Add a file**, the chosen file's name sits as close to what's over and under it as the rest of the box. It kept the browser's own space for a paragraph, 16px over and under, on top of the box's 10px.
- Fixed: **Add a file** has Cancel, beside Add the file. Escape was the only way out of it, and a phone has none. While the file goes up it stops that, as Escape does. Once the file is in the bucket it says Close, as the file is kept either way.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.14

- Added: **a purchase whose buyer's bank took the money back waits** (shop's `shop.order.held`, decision 0153). Its links answer 409 `downloads.held`, in the account and by the emailed key, no download is spent, and staff see On hold. It opens again by itself if the bank decides for the owner, with the downloads it had left. A file bought again since opens by that purchase.
- Added: what downloads knows of a sale, for whoever answers the bank (`proof.py`, hook 16): each file, when it was ready, how many times its link was given and when last.
- **To upgrade:** `mechframe upgrade kernel` first (it requires the kernel `^0.1.0-dev.32`), then this, then migrate: `downloads_0002` adds the table `downloads_hold`. A site that draws its own Downloads or key page may show `held`; one that doesn't shows the refusal's own words when Download is pressed.
- Tests: held and let go by the account and by the key, events heard out of order, one held before its delivery.

## 0.1.13

- Added: **Add a file** takes a file dropped on it or pasted (the kit's `UploadBox`, decision 0157). It took one by its button alone.
- Changed: while a file goes up, a bar shows how far it's got, where a line of words did (the kit's `UploadBar`).
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.30` or later, so upgrade the kernel first.

## 0.1.12

- Fixed: the account's Downloads says "Loading your downloads…" while it's read. Its heading had nothing under it.
- Fixed: the page an emailed key opens drew a `<main>` inside the frame's own, so a screen reader found two. It's a `<div>` now, with the same class.
- Fixed: when **Show older purchases or Show more files** fails, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.11

- Added: its two emails carry names for staff, shown by a site's Email log: Download links, and Download links, by email only (decision 0128). No email's own words change. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.1.10

- Added: closing or reloading the tab while Add a file is sending one gets the browser's own question, on any of the site's pages, as an upload in Media and Music does (the owner, 2026-12-25). Until now the tab closed without a word, and up to 2 GiB on its way was lost. A file the bucket already has isn't asked about, as it's kept either way.
- Tests: four Vitest: the question is asked until the bucket has the file, asked again while parts are sent again, and dropped at once when Add a file is dismissed or refused (the first three seen failing first); and one in a browser, which closes the tab.

## 0.1.9

- Changed (decision 0115, `dev plans/contracts/uploads-in-parts.md`): a file over 16 MiB goes to the private bucket in parts, three at once, by the kernel's `sendFile`. A part that drops or goes quiet is sent again, and Add a file says "Connection dropped. Trying again." meanwhile. Until now a file of up to 2 GiB went in one PUT, which lost it all when the line dropped.
  - Route: `POST /admin/files/uploads/{upload_id}/parts` (`downloads.file.manage`), `{numbers}` → `{links: [{number, url}]}`. A ticket has `parts` (`{size, count}`, or null for one PUT), and its `url` is null for a file in parts.
  - `web/upload.ts` is gone.
- Requires the kernel `^0.1.0-dev.10`: run `mechframe upgrade kernel` and its migration first. The bucket's CORS policy stays as it is.

## 0.1.8

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): customers' names and addresses, and which account a confirmed address is, are read through the kernel's public `kernel.people`, not the kernel's own account table, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.7

- Changed (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): requires the kernel `^0.1.0-dev.1`, the first build with `refs.uses(..., deleting=True)` (decision 0092), `permission: { anyOf }` (decision 0097) and `jobs.oldest` (decision 0100), which it calls. `mechframe add` and `mechframe check` now refuse it on an older kernel, which it would have failed on without a word; run `mechframe upgrade kernel` first. Nothing else changes.

## 0.1.6

- Fixed (decision 0100, `dev plans/contracts/jobs-oldest.md`): an erasure is kept past its 30 days while a delivery enqueued before it may still run, as the kernel's `jobs.oldest` says. Until now it went at 30 days, so a purchase queued before it and run later gave the erased person their file again, with their address on the grant. That could happen with downloads switched off for more than 30 days, or with a dead delivery an admin retried. It needs a kernel with `jobs.oldest`.
- Tests: a 40-day-old erasure is kept while a delivery from before it waits, seen failing first, and pruned at the next erasure once that delivery is done.

## 0.1.5

- Fixed (decision 0079, `dev plans/contracts/verified-address.md`): a guest's purchases join the account at the address `auth.user.verified` names, from its version 2. Until now the join read the account's address when its delivery ran, so an account that confirmed one address and moved to another before the worker ran lost the first one's purchases: they stayed a guest's. A version 1 delivery still queued joins on the account's confirmed address, as before. It needs a kernel that sends version 2; an older one sends version 1, and the join stays as it was.
- Tests: a version 2 delivery joins the address it names after the account moved, seen failing first; a version 1 delivery still joins.

## 0.1.4

- Changed (decision 0097, `dev plans/contracts/admin-any-permission.md`): Marketplace › Downloads, and its link in the sidebar, are for staff holding `downloads.file.manage` or `downloads.access.manage` (`permission: { anyOf: [...] }`). The page already draws Purchases and Rules for those who manage access, and Private files and Add a file for those who manage files, so a role given only `downloads.access.manage` now reaches its purchases from the sidebar. For someone who holds both, the page is drawn as before. The Known limit on it is gone. It needs a kernel with decision 0097: an older one never matches the `anyOf`, so the page and its link are shut to everyone. The Install notes say to upgrade the kernel, and a new Known limit says nothing refuses the older pair.
- Tests: three Vitest (the route and the link for either permission, the sidebar for access alone, each card for its own permission), the route's seen failing first, and failing again with the page back on `downloads.file.manage` alone.
- Review (CodeRabbit on #242), before landing: Add a file closes when the session stops holding `downloads.file.manage`, since the page now stays open for someone who keeps `downloads.access.manage`, and it doesn't come back with the permission. A Vitest test was seen failing first, and failing again with the reset taken out.

## 0.1.3

- Fixed (decision 0092, `dev plans/contracts/refs-delete-race.md`): a file's delete reads its uses with `kernel.refs.uses(..., deleting=True)`, after locking its row, so shop saving a variant that delivers it meanwhile waits, then refuses it as gone, and a save already under way is waited for and its variant seen (409 `downloads.in_use`). It holds against shop 0.1.4 or later, which pins what a variant delivers: a site on an older shop upgrades it too, or the race stays, so the Known limit on it now names that (CodeRabbit on #240).
- Tests: a delete holds off a save that would sell the file until it ends, seen failing first, and failing again with the lock taken out.

## 0.1.2

- Changed (VM Website's board check of 0.1.1, DA1 to DA8): Marketplace › Downloads drawn as the AdminDownloads board. DA1, someone who used all their downloads is a warning, with Allow more in it, which does what that purchase's row does (the kit's Attention takes only a link, so the note is drawn in its classes); DA2, the purchases' table fills its card, Show older purchases under it; DA3, a row's buttons the kit's default size at the start of their column, so a row is 63px; DA4, a customer's second line 13px, 400, muted; DA5, a used-up count in the danger colour; DA6, the item, the counts and the day in the soft text colour; DA7, Private files' heading 16px, the bucket's words 13px beside it at 390 too, a file's name 14px, 400 and its line 13px, Private in the info tone at the row's end; DA8, Rules' heading 16px and its two fields 12px apart. Private files and Rules are 18px in, 20px apart and 20px under the purchases, and stack at 960 and below, as every admin board does.
- Tests: two Vitest (the warning's Allow more; the buttons' size, a used-up count and Private's tone) seen failing first, and `boards.spec.ts`, the board's numbers at 1440 and 390 in both themes with axe, its stand-ins the board's rows; a mutant of DA8's 12px caught.
- Review (Codex on #231), before landing: a purchase's Allow more, Resend links and Revoke wait while one of its requests and the list's read again are under way, from its row or the alert, since Allow more adds uses and two would allow twice. With a test seen failing first.
- Review (CodeRabbit on #231), before landing: a long file name with no spaces wraps inside its column on Private files, never under Private and Delete, with an end-to-end test seen failing first at 390; the Known limit on `GET /mine` states SPEC 7's rule as it is. Then, on the DA14 head: `MODULE.md` says `GET /mine` is one item a file, its grants added up with the newest order's number and day, not a purchase each; a contract test pins it.
- DA14 (VM Website's measure of #231), before landing: Private files' and Rules' headings in the font's own line (`line-height: normal`, the board's 21px for 16px Geist) rather than the kit's h2 line (1.3, so 20.8px), which set everything under them a fraction of a pixel high, and a whole pixel at 390; `boards.spec.ts` measures each heading against the same words in the same font, seen failing first, and the height measure fails alone on a mutant.
- DA9, leaving the account's Downloads card off a site that draws its own page, is the kernel's (the owner, 2026-12-07): no change here.

## 0.1.1

- Added (decision 0089, `dev plans/contracts/marketplace.md` §2 C): "Resend download links" fills shop 0.1.1's slot `shop.order.actions`, so a paid order with nothing to ship that delivers a file offers it on Orders beside Refund (with shop 0.1.1 or later), for staff holding `downloads.access.manage`, mailing each purchase not revoked again with a new key; the part takes the kernel's `OrderActionPartProps`. Vitest through the kernel's `OrderActionParts`, and an end-to-end run of Orders (`order-actions.spec.ts`, in the Marketplace's Playwright project) in both themes with axe.
- Docs: MODULE.md gains "Source and license", SPEC 17's eighth section (the main lane's v1.0 gate evidence).

## 0.1.0

- Added (decision 0088, `dev plans/contracts/marketplace.md` §2 C): private files uploaded straight to the bucket, up to 2 GiB, a delete held while a shop variant delivers one or anyone holds a grant to it; a grant per file an order delivers, made once on `shop.order.paid`, revoked on `shop.order.refunded`, a refund heard first stopping its delivery; hook 9's `GRANTS` for `downloads.file`, a guest's purchase opening for an account only at its confirmed address; signed links of `link_minutes`, a buyer's own grant spending a use under a row lock, the last one's second download refused; the emailed key's page; staff's Allow more, Resend links (a new key) and Revoke, an order's links resent; the Rules; the Dashboard's item, privacy and the site's path. The web gives Marketplace › Downloads to VM Website's board, the account's Downloads, the key page, and `public.ts`'s reads.
- Review (Codex on #221), before landing: the files list pages 50 at a time (`GET /admin/files?cursor=`), so a library past hook 11's 200 ids a look-up still lists; Purchases and Files on Downloads load older pages on asking. Each with a test seen failing first.
- Review (CodeRabbit on #221), before landing: a guest's purchase is its account's when paid at the account's confirmed address, at delivery or once confirmed (`auth.user.verified`), so it stays the account's when it moves and an erasure finds it; an erasure is kept 30 days without a name or address, so a purchase paid before it and heard after makes nothing; a delivered file that's gone is in the admin's Activity; with `in_account` off the email (`downloads.ready_keys`) names no account's Downloads; a revoked key says "refunded or revoked"; the Rules card keeps a field being typed in through another's save; a dismissed upload doesn't close the next Add a file; the account's Downloads offers Download again once staff allow more. Each with a test seen failing first.
