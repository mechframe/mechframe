# Changelog: licensing

## 0.1.9

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): buyers' and askers' names, addresses and words are made up. Each license gets another number, its agreement's text is made up and its PDF doesn't come along, since a license's number says whose it is on the live site. Beats, prices, agreements and who shares a beat stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.8

- Fixed: a license whose chargeback was lost says so. It went on saying "On hold", and told its buyer that their bank was still looking into the payment. The buyer reads that their bank gave them the payment back, and staff **Chargeback lost**, with how to sell an exclusive's beat again (decision 0164). What was closed stays closed.
- Changed: the public page at `/license/<number>` says **Not valid** for one, as for a license that was refunded or ended, where it said On hold. It doesn't say which: anyone may read that page.
- Added: `lost` beside `held` on a buyer's license, beside `held_at` on staff's, and on the 409 `licensing.held`. `public.ts` gains `LOST`.
- **To upgrade:** upgrade payments first (it requires `^0.1.13`), then copy the module's files again over the site's. No migration: licenses already lost say so at once. A site that draws its own license pages may show `lost`; one that draws them with `LicenseFiles` has it.
- Tests: each seen failing first.

## 0.1.7

- Added: **a license whose buyer's bank took the money back is on hold** (decision 0153). The buyer's files answer 409 `licensing.held`, its public page at `/license/<number>` says On hold, and Resend is refused. Staff can still open its files, to answer the bank. It opens again by itself if the bank decides for the owner. An exclusive's beat stays off the site meanwhile.
- Added: what licensing knows of a sale, for whoever answers the bank (`proof.py`, hook 16): the beat, the license, the agreement the buyer accepted, when and from where, and the license issued.
- Changed: an amount is written by `payments.public.money`, where this module had its own copy. The words are the same.
- **To upgrade:** `mechframe upgrade kernel` first (it requires the kernel `^0.1.0-dev.32`), then payments 0.1.12 and this, then migrate: `licensing_0002` adds `licensing_license.held_at`. A site that draws its own license pages may show `held`.
- Tests: held on an open or lost one, let go on a won one, one heard before its payment, and staff's own way in.

## 0.1.6

- Changed: a beat's files on their way have the kit's bar (`UploadBar`, decision 0157), the file's name over it and its percent under. The name and the percent stood on one line. Nothing about selling changes.
- Changed: when a beat goes on sale is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page. Nothing about selling changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.5

- Fixed: a rarer accent mark in a beat's title goes from its address and its letter stays, as the server does it. Such a mark cut the word in two with a hyphen. A license's key does the same.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.1.4

- Fixed: when **Load more** fails, in Beats, Licenses and Requests, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.3

The public's pages, so the store can sell once a lawyer's agreements are in use and the Marketplace is open.

- `/beats`: every beat for sale, newest first, each played where it's listed. A chip for each genre, and Tempo, Key and Mood, all kept in the address. Beside the list, where there's room, the licenses of the beat picked.
- `/beats/<slug>`: a beat's preview, makers and licenses, and buying one: the names, the agreement read and accepted, then Stripe's page. Under it, "Request a license" for a film, a TV show, an ad or a game.
- `/beats/thanks`; `/beats/files/<key>`, the page the mailed link opens; and `/license/<number>`, where anyone can check a license.
- Licenses in the account, with each one's files and its agreement.
- "Beats" in the site's header. A site leaves it out, or names it otherwise, as it does any module's link.
- Beats are in the site's search, a crawler reads the store and each beat's page with its real words and a true 404, and another module can show a beat through `kernel.refs` (`licensing.work`).
- `GET /filters`: the genres, moods, keys and tempos the beats for sale have. A beat's license says `testable` when only staff can buy it, to try a sale while Stripe is connected and the store is shut.
- `POST /works/{slug}/agreement` answers the price and currency the agreement was written with too, so what a buyer is asked for is what they accept.
- Its four emails have names of their own in the site's email log, such as "License ready" (decision 0128).
- **To upgrade:** `mechframe upgrade kernel` first, since it requires the kernel `^0.1.0-dev.14`, then copy the module's files over the site's. No migration. Beats already for sale join the site's search as each is next saved; for all of them at once, queue the job `kernel.search_reindex` (`jobs.enqueue(db, "kernel.search_reindex", {})`). The site's header gains Beats and `/beats` is public at once, with "No beats are for sale yet." until there's one.

## 0.1.2

A fix. The public's pages come in 0.1.3, so still don't put an agreement in use on a public site.

- Fixed: "A new genre…" picked in the beat editor while a save was on its way, just as someone else's save of another field came in, cleared the beat's genre. It asks for the new one's name now, and sends nothing until it has it.
- Fixed: "Use theirs" picked over a new genre, where theirs is none, saved nothing and left the question open. The rest is saved now.
- Fixed: for a beat with no genre, a new one's box opened during a save closed when the save came back.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.1

The staff's pages. The public's come in 0.1.3, so don't put an agreement in use on a public site before then.

- Beats: the list, and an editor with the files, the makers' shares, the prices, a genre and moods of its own, a cover, and Put on sale, Schedule and Take off sale.
- License types, Agreements with what a lawyer still has to write, Licenses sold with Resend, Refund and End license, and Requests.
- Beats and License types say why nothing sells, each with the page that fixes it. `GET /admin/store` answers it.
- The credit line in Settings, and Dashboard cards for requests waiting and for a buyer still owed a refund after a day.
- An agreement's heading is drawn as one in the PDF when it's indented or right under a line. It printed its `##`.
- Text with a NUL character, which Postgres can't hold, is refused with 422. It was a 500.
- One license and one request have an address of their own: `GET /admin/licenses/{id}` and `GET /admin/requests/{id}`.

## 0.1.0

The backend (decision 0118, `dev plans/contracts/licensing.md`). The admin's pages come in 0.1.1 and the public's in 0.1.3.

- Beats with a tagged preview, a WAV, stems and an MP3, the makers' shares, a genre and moods, published through the kernel's lifecycle.
- Three licenses to start with: Basic, Premium and Exclusive, none with a limit on use. Each is versioned, and so are the agreements.
- The buyer reads the agreement and accepts it before paying, and what's accepted is what's sold: its words, its hash and its PDF never change.
- An exclusive holds its beat while it's paid for and sells once. A second payment is refunded in full. A refund Stripe refuses or fails is asked for again, and the buyer is told once the money is back.
- Private files by signed links, for the account or by the key mailed for the license; a public check of any license; requests for film, TV, ads and games.
