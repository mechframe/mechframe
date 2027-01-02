# downloads

Delivers files: private files in the bucket, granted to whoever bought them through shop (or another module's grant, through hook 9) and downloaded by short signed links, a few times each. The contract is `dev plans/contracts/marketplace.md` (§2 C); decision 0088 records the module, the refund heard before its delivery, and what differs from the contract.

## What it does

**Files.** Staff upload a file straight to the private bucket through `kernel.uploads` (`public=False`), up to 2 GiB, of any type: audio, video, books, sample packs. Each file has a title, its own file name for the download, its type and size. A file a shop variant delivers, or one anyone holds a grant to, can't be deleted (409 `downloads.in_use`, naming them); one with neither can, and its key leaves the bucket by a job. `REFS` gives `downloads.file` (hook 11), so shop's Delivers picks it.

**Grants.** shop's `shop.order.paid` makes a grant for each file an order delivers: `per_purchase` downloads (5), once per file and order however often the event is heard. A refund (`shop.order.refunded`) revokes the order's grants; one heard before its delivery is kept, so the delivery makes none. A grant opens for its buyer's account, or, a guest's, for an account whose confirmed address is the one they paid with (hook 9's `GRANTS`): the purchase becomes that account's at delivery, or when the account confirms the address, so it stays the account's when it moves. A delivered file that's gone is in the admin's Activity (`downloads.file.missing`).

**The email.** Each purchase mails `downloads.ready` to the buyer (`downloads.ready_keys`, which names no account's Downloads, while `in_account` is off), a key a file, while `email_guests` is on for guests and always for members. A key opens the site's key page (`<path>/<key>`, `Options(path="/downloads")`), with Download and the downloads left. Staff resend an order's or a grant's links: a resend makes a new key, and the old one stops working.

**A download.** Download asks for a signed link that lasts `link_minutes` (5, at most 360): a GET to the bucket, as an attachment, under the file's own name. A grant of the buyer's own spends a use, checked under a row lock: two downloads of the last one, the second waits for the first and is refused 409 `downloads.used_up`. Anyone else the kernel lets in (the owner, staff holding `downloads.file.manage`, a module's grant) spends none.

**On hold** (0.1.14, decision 0153). While the buyer's bank has an order's payment (`shop.order.held`), its purchases stand and download nothing: 409 `downloads.held`, in the account and by the key, with no use spent, and staff's Resend is refused too. They open again by themselves when that's over. Nothing is revoked, since a bank can change its mind. Once the bank gives the buyer the money (`lost`, 0.1.17, decision 0164) they stay closed and say that: "Closed" to the buyer, "Chargeback lost" to staff.

**Staff.** Marketplace › Downloads, for staff holding `downloads.file.manage` or `downloads.access.manage`, each card drawn for its own (decision 0097), drawn to VM Website's board: Purchases (who bought what, the order, the downloads used and left, the last download) with Allow more, Resend links and Revoke; Files with Add file and Delete; and Rules. The Dashboard says "Someone used all their downloads" for two weeks after it happens. On shop's Orders (shop 0.1.1 or later, which draws the slot `shop.order.actions`, decision 0089), a paid order with nothing to ship that delivers a file offers "Resend download links" beside Refund, to staff holding `downloads.access.manage`: each of the order's purchases not revoked is mailed again with a new key.

**Given, not sold** (0.1.16, decision 0163). Another module may hand files out from a source of its own, as `download-codes` does for a printed code (`public.py`'s `give`). It's a purchase in every way but two: no key is emailed, and no order is named, so the account says "Yours since March 3, 2026" and staff read "Not sold". One that runs out isn't on the Dashboard: a code is meant to.

## Use when / avoid when

- Use when: a site sells files through shop: music, video, books, sample packs.
- Use when: files are kept private and downloaded a few times each, not streamed or shared.
- Use when: another module grants files (memberships, a course): it gives its own `GRANTS` for `downloads.file`.
- Avoid when: files are public for everyone: use media.
- Avoid when: a file is watched or heard on the site: use media's video and audio-player.

## What it adds

- **Routes**, under `/api/downloads`:
  - public: `GET /keys/{key}` (the key's file, bought, order, uses and left, revoked) and `POST /keys/{key}/link` → `{url, expires_at, uses_left}`, each 20 every 10 minutes; 404 `downloads.key_not_found`, 422 for a key not made of 20 to 64 URL-safe characters, 410 `downloads.revoked`, 409 `downloads.used_up` and `downloads.held`;
  - signed in: `GET /mine` → `{in_account, items}`, one item a file the account holds an unrevoked grant to (its kind and size; its grants' uses and uses left added up; the newest grant's day and order number); `POST /files/{file_id}/link` under `require_access("downloads.file", param="file_id", permission="downloads.file.manage")` → `{url, expires_at, uses_left}` (`uses_left` null when it spends none), 403 `kernel.no_access`, 403 `downloads.not_in_account` for a purchase while `in_account` is off, 409 `downloads.used_up` and `downloads.held`, 503 `downloads.storage_off`;
  - `downloads.file.manage`: `POST /admin/files/uploads` `{filename, content_type, size}` → 201 ticket (413 `downloads.too_large`, 422 `downloads.bad_type`): one PUT to its `url`, or, for a file over 16 MiB, `parts` `{size, count}` and a null `url` (every part is `size` bytes but the last, which is what's left), `POST /admin/files/uploads/{upload_id}/parts` `{numbers}` → `{links: [{number, url}]}`, up to 8 parts' links, each for that part's exact length and good for 15 minutes (0.1.9, decision 0115), `DELETE /admin/files/uploads/{upload_id}`, `POST /admin/files` `{upload_id, title}` → 201, `GET /admin/files?cursor=` (50 a page, newest first, each with the variants that sell it and its grants), `PATCH /admin/files/{file_id}` `{version, title}` (409 `downloads.changed` with the file as it is), `DELETE /admin/files/{file_id}` (409 `downloads.in_use` with `uses` and `grants`);
  - `downloads.access.manage`: `GET /admin/grants?file=&q=&cursor=` (50 a page, newest first), `POST /admin/grants/{grant_id}/more` `{uses}`, `.../revoke`, `.../resend` (409 `downloads.revoked`, `downloads.held`, `downloads.no_address`), `POST /admin/orders/{order_id}/resend` (404 `downloads.nothing_to_send`, 409 `downloads.held`), `GET` and `PUT /admin/rules` `{version, changes}`.
- **Tables:** `downloads_file`, `downloads_grant`, `downloads_refund` and `downloads_forgotten` (migration `downloads_0001`, branch `downloads`, after `kernel_0017`), and `downloads_hold` (`downloads_0002`, its `lost` `downloads_0003`).
- **Events:** listens to `shop.order.paid` (`downloads.deliver`), `shop.order.refunded` (`downloads.revoke`) and `shop.order.held` (`downloads.hold`), each through its own view, so downloads installs without shop, and to the kernel's `auth.user.verified` (`downloads.join`), joining at the address its version 2 names (decision 0079); emits none.
- **Email:** `downloads.ready`, `downloads.ready_keys`.
- **Jobs:** `downloads.delete_files`, a deleted file's key out of the bucket.
- **Dashboard:** the item `downloads.used_up` ("Someone used all their downloads"), for holders of `downloads.access.manage`.
- **Hooks:** entitlements (`GRANTS`: purchases of `downloads.file`), refs (`REFS`: `downloads.file`), privacy, proof of a sale (hook 16: each file, and how many times its link was given), the site's options (`SITE_OPTIONS`), and server copy (the key page, `noindex`).
- **Web:** Marketplace › Downloads (`/admin/downloads`); the account's Downloads section; the key page at `/downloads/:key`. `public.ts`: `useMyDownloads`, `useDownloadLink`, `useKey`, with `follow`, `size`, `described`, `usesLeft`, `closedWords` (what a held purchase says to its buyer) and the answers' types.
- **Permissions:** `downloads.file.manage` (admin, editor), `downloads.access.manage` (admin).
- **Export and erase:** a person's purchases (`downloads`: the file, when, the order, the name and address, the downloads used and left); erasing deletes their grants, and keeps the erasure without a name or address (the account's id, the address's SHA-256), so a purchase they paid before it and heard after makes nothing: 30 days at least, and longer while a delivery enqueued before it may still run (`jobs.oldest`, decision 0100). The files are the site's and stay.

## Settings and env vars

Rules, on Downloads or the admin's Settings: `per_purchase` (5, 1 to 100: a new purchase's downloads, and what Allow more adds), `link_minutes` (5, 1 to 360), `email_guests` (true), `in_account` (true: an account lists its purchases and downloads them; off, only the emailed keys do). The bucket is the kernel's storage (`STORAGE_ENDPOINT_URL`, `STORAGE_ACCESS_KEY_ID`, `STORAGE_SECRET_ACCESS_KEY`, `STORAGE_BUCKET`; `docs/HOST-VARIABLES.md`): without it, Download is 503 `downloads.storage_off`.

The site's option:

- `Options(path="/downloads")` in the site's `app/site/options.py` (hook 12): where an emailed key's page is. downloads draws one at `/downloads/<key>`; a site whose page is elsewhere (Vibrant Mindz's `/marketplace/downloads`) draws its own from `useKey` and gives its path.

## Install notes

`mechframe add downloads`. It needs the kernel 0.1.0-dev.32 or later, which `add` checks (decision 0102): on an older one, run `mechframe upgrade kernel` first. With shop, a variant's Delivers offers downloads' files once downloads is in: upload a file on Marketplace › Downloads, then pick it on the variant. Check the Rules before the first sale. The browser's upload is a PUT straight to the private bucket, so before the first one that bucket needs a CORS policy for the site's address too: PUT, with the headers `content-type` and `content-disposition` (the owner's step at the provider, as media's public bucket has; kernel decision 0080). A download needs none: it's the browser going to a signed link.

A site that draws its own account Downloads page from `useMyDownloads` leaves downloads' card off the Account page with `defineSite({ ..., leaveOff: { "account.section": ["downloads"] } })` in its `site.ts` (kernel decision 0093).

## Extension points

- A module that grants files (memberships, a course): give `GRANTS` for `downloads.file` (hook 9); a person it grants downloads by `POST /files/{file_id}/link` and spends no use.
- A module that hands files out a few times each without selling them (`download-codes`): list `downloads` in `requires` and call `public.py`: `give(db, source, file_ids, uses=, name=, user_id=)`, once a file for a source; `given(db, source)`; `link(db, source, file_id)`, which spends one; `allow_more(db, source, uses)`; `own(db, source, user_id)`; `in_account(db)`. None commits. Name the source `<module>.<thing>:<id>`.
- Backend `public.py`, for a site: `Options`, `key_page()`.
- Web `public.ts`, as above.

## Known limits

- An upload stops when its tab is closed or reloaded while the file is being sent, which the browser asks about first; the file then has to be added again. Going to another of the site's pages, by the browser's Back, lets it finish, and a note there says it's in the private files; one that fails after its page is left says nothing. Dismissing Add a file stops it.
- A file's delete waits for shop's save of a variant that delivers it only with shop 0.1.4 or later, which pins what it stores (decision 0092). With an older shop, the file can be deleted all the same as the variant is saved; a paid order then delivers nothing of it, and the admin's Activity says so. Upgrade shop with downloads. A manifest's `conflicts` names modules, not versions, so nothing stops the older pair.
- "Resend download links" on shop's order needs shop 0.1.1 or later, which draws the slot. downloads declares no range for shop, since it runs without shop (hook 9's grants), so with shop 0.1.0 the part is registered and never drawn; Purchases' Resend links does each purchase there.
- It's on an order with nothing to ship only: an order that also ships offers Mark as shipped instead, and Purchases' Resend links does its downloads.
- It's offered only to staff holding `downloads.access.manage`: someone who manages orders without it (`shop.order.manage` alone) sees Refund and not the resend, as the route would refuse them.
- A refund revokes the whole order's grants: refunds are whole (shop). A bank's hold is the whole order's too.
- A purchase keeps how many times its link was given and when last, not each one's own time or address, nor whether the file then came down, so that's all it can show a bank.
- A chargeback lost before 0.1.17 goes on saying On hold here, unless the bank changes its mind: shop told of it once, before there was a word for it, and nothing tells of it again. Orders says it was lost.
- A link is a signed URL for `link_minutes`: whoever has it in that time downloads with it. Uses count links made, not bytes received.
- An account deleted unverified (the kernel's 7-day prune) leaves its purchases to their address, where its emailed keys still work.
- `GET /mine` is one item a file, not a purchase each: a file bought twice shows once, its grants' uses added up, with the newest order's number and day, so it isn't a purchase history (staff see each grant under Marketplace › Downloads). It answers all of an account's files at once, without the cursor SPEC 7 gives every list (`?cursor=&limit=`, at most 100): an account's files are few, and a site's own Downloads page reads them whole.

## Source and license

New code for MechFrame, written to the Marketplace's contract (`dev plans/contracts/marketplace.md` §2 C, decision 0088) and VM Website's Downloads board. The owner's code, proprietary (decision 0008).
