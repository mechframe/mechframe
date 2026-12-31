# download-codes

A code on a CD, a tag or a card: whoever has it gets the files, with no account. The files are kept and handed out by `downloads`. The contract is `dev plans/contracts/download-codes.md`; decision 0163.

## What it does

**The page,** `/code`, for anyone. They type the code, or scan its QR code and find it in the box, and press Open it. Then each file, its size, how many downloads are left, and Download. Coming back with the same code opens the same files with what's left of them. Signed in, they're in the account's own Downloads too.

**A code** is twelve letters and numbers, `K7TM-2XWP-9BHQ`: no vowels, so it never spells a word, and none that's mistaken for another. Typed in small letters, with spaces or with no dashes, it still works.

**The admin page,** Marketplace › Download codes:

- **Make codes:** what they're for, the files, and either *a different code on each*, up to 5,000 at once, or *one code for everyone*, for as many people as you say. How many downloads each person has of each file (5), a last day to open them if there is one, and a line for whoever does.
- **Get the codes:** cards to print at home, a PDF of ten business cards to a US Letter page, each with its QR code, for up to 500; and the list for a print shop, a CSV of each code, its link and the day it was opened. A code everyone shares has its QR code as a picture that prints at any size, and its link to copy.
- **Look up a code,** for whoever writes that theirs doesn't work: what it's for, when it was opened, what's left, and as many downloads again with a press.
- **Change** what they're for, the files, the downloads each and the last day, after they're printed too. A file added later is there for whoever opens the code again; one taken off stays with those who have it.
- **Stop,** and Start again. What somebody opened already stays theirs. Codes nobody has opened can be deleted.

**A different code on each** is its own key: whoever types it, on any device, has the same downloads and what's left of them. So one posted online gives away a handful of downloads, and no more. **One code for everyone** gives each browser, or each account, a place of its own, until the places are gone.

## Use when / avoid when

- Use when: something sold by hand, a CD, a tape, a shirt or a book, comes with files too.
- Use when: files go to a room full of people: a card at a show, a code on a flyer, a thank-you in a package.
- Use when: each code should work for one person, or one code for only so many.
- Avoid when: the files are sold on the site. `shop` and `downloads` deliver them by email.
- Avoid when: anyone may have them. Link them from a page.
- Avoid when: you want a code that takes money off an order. That's `discounts`.

## What it adds

- **Page:** `/code` (route `download-codes.code`), with its server copy, `noindex` and out of the sitemap: it's for whoever holds a card.
- **Admin page:** `/admin/download-codes`, Download codes under Marketplace (slot `nav.admin`).
- **Routes,** under `/api/download-codes`:
  - for anyone, 300 every 10 minutes from one address, so a room on one connection fits: `POST /open` `{code, key}` and `POST /link` `{code, key, file_id}` → `{url, expires_at, uses_left}`. 404 `download-codes.not_found`; 410 `download-codes.stopped` and `download-codes.ended`; 409 `download-codes.all_used` and `download-codes.not_opened`; and downloads' own 409 `downloads.used_up`, 410 `downloads.revoked` and 503 `downloads.storage_off`;
  - `download-codes.batch.manage`: `GET` and `POST /admin/batches`, `PUT` and `DELETE /admin/batches/{batch_id}`, `POST .../stop` and `.../start`, `POST .../cards` and `.../list` (a PDF and a CSV, in the answer as base64), `POST /admin/find` and `/admin/more` `{code}`, `GET /admin/files`. 404 `download-codes.batch_not_found`; 409 `download-codes.changed`, `download-codes.opened` and `download-codes.too_many`; 422 `download-codes.not_usable`, by its field.
- **Permission:** `download-codes.batch.manage`, an admin's alone to start with: it gives away what the shop sells.
- **Tables:** `download_codes_batch`, `download_codes_code` and `download_codes_claim` (migration `download_codes_0001`, branch `download-codes`).
- **Hook 11:** the files its codes give can't be deleted, and Downloads says which codes give them.
- **Activity:** codes made, changed, got, stopped, started and deleted, and more downloads allowed. Never a code.
- **Export and erase:** which codes an account opened, and when. An erasure takes the account off them; its downloads are downloads' to erase. Nothing else about a person is kept: no name, no address, no IP address.
- No setting, job, email or event.

**Where a code is kept.** The site looks a code up by its hash, and keeps the code itself sealed (`kernel.crypto`) so staff can print it again. It's sent in a request's body, and in a QR code's link it's after the `#`, which a browser sends to nobody, so no log holds one. On the visitor's own browser: the last code opened, until the tab is closed, and for a shared code the key that brings them back to their place.

## Settings and env vars

None of its own. The files are in downloads' private bucket, so the site needs the kernel's storage (`docs/HOST-VARIABLES.md`), and how long a link works is downloads' rule.

## Install notes

`mechframe add download-codes`, migrate, deploy. It needs the kernel at `0.1.0-dev.33`, and downloads at 0.1.15 or later: `add` checks both.

Before printing hundreds, print one page, open one of its codes on a phone and download a file. The cards and the QR codes hold the site's address (`SITE_URL`), so make them once the site is at the address it will keep: codes keep working after a move, but a printed link still goes to the old name (`redirects` can bring it along).

Print the PDF at 100%, not "fit to page". It fits US Letter sheets of perforated business cards, two across and five down, 3.5 by 2 inches each, and has small crosses to cut by on plain paper.

## Extension points

- **For a site's own page** (`@/modules/download-codes/public`): `useCode()`, what a code opens, with `open`, `download` and `close`; and `lastOpened()`, the code open in this tab.
- The look is in `web/download-codes.css`, by the theme's tokens.

## Known limits

- Whoever has the code has the files. That's what a printed code is.
- One code for everyone counts browsers, not people: someone who clears theirs takes another place.
- A code can't be chosen: a word people could guess would be guessed.
- The cards have the site's name for the codes in black on white, with no picture. A print shop does more with the list.
- A letter Inter hasn't, an emoji or a script beyond Latin, Greek and Cyrillic, is left off the cards. The site shows it.
- US Letter, not A4.

## Source and license

New code for MechFrame, written to `dev plans/contracts/download-codes.md`. The owner's code, proprietary (decision 0008). The cards are made by ReportLab (BSD), set in Inter (SIL Open Font License 1.1, `backend/download_codes/fonts/LICENSE.txt`).
