---
feature: download-codes 0.1.0, a code printed on something, and whoever has it gets the files
status: built to; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; 2026-12-31, picked it to be built next. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 2a, on `downloads`
---

# Contract: `download-codes`

## 1. Goal

A band sells a CD, a tape or a shirt, and the card inside gives the buyer the files too. The card has a code, or a QR code that holds it. They open it on their phone, press Download, and never make an account.

**What MechFrame has today:** `downloads` keeps private files and hands them out by links that work for minutes, but only for what `shop` sold. Nothing gives a file to someone who paid at a merch table.

## 2. Interfaces

**The page** `/code`, for anyone:

- A box for the code, filled in already for whoever scanned the QR code: the code is after the `#` of its address, which a browser never sends, so it's in no log.
- Then what it opens: each file, its size, how many downloads are left, and Download.
- Signed in, the files join the account's own Downloads. Nobody has to be.

**Admin page** `/admin/download-codes`, "Download codes", under Marketplace:

- **Make codes:** what they're for, the files, and either *a different code on each* (how many, up to 5,000) or *one code for everyone* (for how many people). How many times each person may download, and a last day if there is one.
- **Get them:** cards to print on a home printer (a PDF, ten business cards a sheet, each with its QR code; up to 500), and the list for a print shop (a CSV: each code, its link, and when it was opened). One code for everyone also has its QR code as a picture that prints at any size.
- **Look up a code:** someone writes that theirs doesn't work: what it's for, when it was opened, what's left, and as many downloads again with a press.
- **Stop them,** and start them again. What somebody opened already stays theirs.

| Route, under `/api/download-codes` | |
| --- | --- |
| `POST /open` `{code, key}` | Public: what the code opens. 404 `download-codes.not_found`, 410 `download-codes.ended`, 410 `download-codes.stopped`, 409 `download-codes.all_used` |
| `POST /link` `{code, key, file_id}` | Public: a link that downloads the file for a few minutes, and spends one use: 409 `download-codes.not_opened`, and downloads' own `downloads.used_up`, `downloads.revoked` and `downloads.storage_off` |
| `GET /admin/batches`, `POST`, `PUT /{id}`, `DELETE /{id}` | The batches: 409 `download-codes.changed`, 409 `download-codes.opened` for a delete once somebody opened one |
| `POST /admin/batches/{id}/stop`, `/start` | |
| `POST /admin/batches/{id}/cards`, `/list` | The PDF and the CSV, in the answer for the page to save: 409 `download-codes.too_many` for more cards than a home printer should be given |
| `POST /admin/find` `{code}` | One code, and what became of it |
| `POST /admin/more` `{code}` | As many downloads again for whoever has it: 409 `download-codes.not_opened` |
| `GET /admin/files` | A page of downloads' files to choose from (hook 11) |

One permission, `download-codes.batch.manage`, an admin's alone to start with, as who may download what is in `downloads`.

**For a site's own page** (`@/modules/download-codes/public`): `useCode()`, to draw `/code` another way.

## 3. What downloads gives (0.1.16)

Opening a code makes a grant in `downloads` for each file, from the source `download-codes.claim:<id>`. So what's opened is behind hook 9 like any purchase, and downloads' own page already lists it, allows more, revokes it, exports it and erases it. For that, `downloads.public` gains:

- `give(db, source, files, uses=, name=, user_id=)`, a grant for each file, once;
- `given(db, source)`, each file and what's left of it;
- `link(db, source, file_id)`, a link, one use spent;
- `allow_more(db, source, uses)`, more of each file;
- `own(db, source, user_id)`, a guest's become an account's.

A file given and never bought says "Yours since March 3, 2026", where it said "Bought". On staff's Downloads it says it wasn't sold, and has no links to send again. A code that runs out isn't on the Dashboard: it's meant to.

## 4. How it works

1. **A code** is twelve letters and numbers, `K7TM-2XWP-9BHQ`, from 28 that can't be mistaken for each other. It has no vowels, so it never spells a word. That's 2 × 10^17 of them, and a rate limit on trying.
2. **Its hash is what's looked up.** The code itself is sealed (`kernel.crypto`), only so staff can print it again.
3. **A different code on each:** the first person to open it has it. Typed again, on any device, it opens the same downloads with what's left of them. So one posted online is worth a handful of downloads.
4. **One code for everyone:** each person who opens it takes one place, until they're gone. The browser keeps a key, so coming back takes no second place, and neither does an account.
5. **A batch's files can change after it's printed.** A bonus track added later is there for whoever opens the code again. One taken off stays with those who have it.
6. **A last day** is for opening. What was opened before it still downloads.

## 5. Data

- `download_codes_batch`: what it's for, its files, one or many, uses each, a line for whoever opens it, the last day, stopped or not, a version.
- `download_codes_code`: its batch, hash, sealed code, how many may open it and how many have.
- `download_codes_claim`: one opening: its code, when, the account if there was one, and the hash of the browser's key.

About a person: which codes an account opened. Exported and erased (hook 7). No address, no name, no IP address.

A file that a batch gives can't be deleted (hook 11's `USES`).

## 6. Verify

- Two people opening one code at the same instant; the last place of a shared code; a second open on another device; signed in after opening as a guest; a file added later; a stopped, an ended and a used-up batch.
- Nothing about a code in a log line, an address the server sees, or an audit row.
- The PDF read back: its text, ten a page, and one of its QR codes read by a scanner.
- Playwright: codes made, one opened from its QR code's link by a stranger, downloaded, looked up by staff, stopped; both themes at 1440 and 390, axe.

## 7. The choices made here, easy to change later

1. **No account needed, and no email asked for.** A form between a fan and the record they bought loses them.
2. **Five downloads each,** as `downloads` gives a purchase, and a number on each batch.
3. **`/code`,** short enough to say from a stage and to print small.
4. **An admin's alone:** it gives away what the shop sells.
5. **Codes are made, never chosen.** A word people could guess would be guessed.
