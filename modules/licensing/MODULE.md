# licensing

Sells beats under license tiers. The contract is `dev plans/contracts/licensing.md`; decision 0118 records the module and what differs from the contract. Nothing sells until an agreement written by a lawyer is put in use and the Marketplace is open.

## What it does

**Beats.** Staff add a beat with its tempo, key, cover, genre, moods and its makers' shares, which add up to 100. Its files go straight to the bucket through `kernel.uploads`: the tagged preview (an MP3, up to 50 MB) in the public half, the WAV, stems (a ZIP) and MP3 (up to 2 GB each) only ever in the private half. It's published, scheduled or withdrawn through the kernel's lifecycle once it has its preview and its shares. An artist holding `licensing.work.add` alone sees and edits only their own.

**Licenses on offer.** Three to start with: Basic ($49.99, WAV), Premium ($99.99, WAV and stems) and Exclusive (from $499, each beat its own price, every file). None limits streams, copies, videos or shows, and there's no field for a limit. A save makes a license's next version; what the last one sold keeps its terms. A beat may set its own price.

**The agreement.** A template is words with `{{ field }}` for a sale's facts, filled by name and never run. An unknown field or a character the PDF's font can't print is refused when it's saved; a fact with no value, or one the PDF can't print, when the agreement is written. A template with a `[LAWYER: …]` mark left can't be made active, and a license without an active agreement can't be bought.

**Buying.** The buyer gives their legal and artist names, reads the whole agreement, accepts it and pays on Stripe's page, one beat at a time. The checkout names the hash of the words they read: other words are 409 `licensing.terms_changed`. The words are kept with the sale, with when and from where they were accepted, and the license copies them. A job makes the PDF once.

**An exclusive** holds its beat for the 31 minutes its payment has, and no checkout of that beat starts meanwhile. Stripe's Back link gives it up early. A lease begun before the hold is honoured. Should two exclusives be paid, the first payment heard has it; the other is refunded in full, and told by email once the money is back. A refund Stripe refuses or fails is asked for again for ten days. An exclusive sold takes the beat off sale.

**After it.** `licensing.ready` mails the buyer a link to their files and agreement. An account sees its licenses, and one bought as a guest joins the account that confirms its address. A download is a signed link of 5 minutes. A refund, or staff ending a license, closes the files. An exclusive ended leaves its beat `withdrawn`, for staff to list again. Anyone can check a license by its number, and learns the beat, the tier, the artist name, the day and whether it stands: never the legal name, address or price. One that stands and was paid with a test card says `test`.

**On hold** (0.1.7, decision 0153). While the buyer's bank has the payment, the license stands and its files are closed to the buyer, 409 `licensing.held`; staff open them, to answer the bank. Its public page says On hold. It opens again by itself when that's over. An exclusive's beat stays off sale: once one is lost, staff end the license on Licenses sold, and may list the beat again. A lost one says so (`lost`, 0.1.8, decision 0164): "Chargeback lost" to staff, that their bank gave them the payment back to its buyer, and on its public page the same as a license refunded or ended.

**Requests.** A form asks for a license for a film, a show, an ad or a game. Staff are told and answer by email; it sells and holds nothing. One that looks like spam is kept with its reason, and nobody is told.

**The staff's pages,** under Beats in the admin's menu: the beats, each with an editor whose files go up by themselves and go on while other admin pages are used in the same tab; License types; Agreements, which list what a lawyer still has to write; Licenses sold, with their files, Resend, Refund and End license; and Requests. While nothing can be sold, Beats and License types say each thing in the way and link to the page that fixes it. Two people saving one beat at once are asked which words to keep.

**The public's pages.** `/beats` lists the beats for sale, each played where it stands, found by genre, tempo, key and mood; the address keeps what was picked. Where there's room, the licenses of the beat picked are beside the list; on a phone a beat's License is a link to its own page. There the buyer picks a license, gives their names and address, reads the agreement in a dialog, accepts it and goes to Stripe. Staff who may take payments can buy while the store is shut, to try a sale, and the page says their card is really charged when Stripe's key is live. Stripe's Back link brings them back with nothing charged and the beat free again.

## Use when / avoid when

- Use when: a site sells beats or compositions under license tiers, some of them exclusive.
- Use when: each sale needs an agreement the buyer accepts and anyone can check.
- Avoid when: the files are sold outright with no usage terms: use shop with downloads.
- Avoid when: the seller has no agreement written by a lawyer: nothing sells until one is active.
- Avoid when: sales have to pay several people: the shares are printed on the agreement, never paid out.

## What it adds

- **Routes**, under `/api/licensing`:
  - public: `GET /works` (24 a page, by `genre`, `mood`, `key`, `bpm_min`, `bpm_max`), `GET /works/{slug}`, `GET /filters` (what the beats for sale can be found by), `POST /works/{slug}/agreement`, `POST /works/{slug}/checkout`, `POST /checkout/end`, `POST /requests`, `GET /licenses/{number}`, `GET /keys/{key}` and `POST /keys/{key}/files/{format}/link`;
  - signed in: `GET /mine`, newest first and paged, and `POST /licenses/{license_id}/files/{format}/link` behind hook 9;
  - staff: `/admin/store` (what's on offer, and why nothing sells), `/admin/works` with its files, `/admin/tiers`, `/admin/templates`, `/admin/licenses` and `/admin/requests`, each with one by id. `openapi.json` has each one's body and answer.
- **Tables:** `licensing_work`, `_file`, `_price`, `_split`, `_tier`, `_template`, `_sale`, `_license` and `_request` (migrations `licensing_0001`, branch `licensing`, and `licensing_0002`, `licensing_license.held_at`).
- **Events:** emits `licensing.license.issued`, `licensing.work.sold_exclusive` and `licensing.request.received`; listens to `payments.checkout.completed`, `payments.checkout.expired`, `payments.refund.issued`, `payments.dispute.changed` and `auth.user.verified`.
- **Email:** `licensing.ready`, `licensing.sold_already`. **Notifications:** `licensing.license_issued`, `licensing.request_received`.
- **Jobs:** `licensing.agreement` (the PDF), `licensing.refund` (a lost exclusive's payment, asked for again until it's back) and `licensing.delete_files`.
- **Hooks:** lifecycle and taxonomy (`licensing_genre`, `licensing_mood`), entitlements (`licensing.license`), privacy, search (`licensing.work`), item references (hook 11, `licensing.work`), proof of a sale (hook 16) and the site's options.
- **Permissions:** `licensing.work.add` (nobody by default: give it to artists), `licensing.work.manage` and `licensing.request.manage` (admin, editor), `licensing.tier.manage`, `licensing.license.read` and `licensing.license.manage` (admin).
- **Pages:** the public's are `/beats`, `/beats/:slug`, `/beats/thanks`, `/beats/files/:key` and `/license/:number`. The staff's are `/admin/licensing/beats` (one at `/:id`, or `/new`), `/tiers` (each opens in a dialog), `/agreements` (one at `/:key`, or `/new`), `/licenses` and `/requests` (one at `/:id`). On a phone each list's rows are blocks, a cell that needs one with its own label. The store and each beat are in the server's copy for crawlers and in the sitemap; the other three ask not to be indexed.
- **Slots:** `nav.public` (Beats), `account.section` (Licenses), `nav.admin` (the Beats section) and `admin.settings.section` (the credit line). On the Dashboard: requests waiting, a buyer still owed a refund after a day, and two setup steps, the agreements in use and a beat on sale.
- **Export and erase:** a person's licenses, checkouts and requests. Erasing deletes the requests and takes the names, address, agreement and PDF off what they bought. The beat, price, day and the agreement's hash stay, so an exclusive stays sold and a buyer's own copy can still be checked.

## Settings and env vars

`credit_line` (empty): the credit every agreement prints; empty prints "Produced by" and the beat's makers. The seller's name on an agreement is the one on payments' settings, and without it nothing can be bought. No env vars of its own: the files need the kernel's storage, both buckets.

The site's option is `Options(path="/beats")` in `app/site/options.py` (hook 12). Stripe returns to `<path>/thanks` and `<path>/<slug>?back=<key>`, and the mailed link is `<path>/files/<key>`. A license's check page is always `/license/<number>`, since it's printed on agreements.

A site whose header stays at the window's top gives its height in its own stylesheet, `--mf-beats-header: 79px`, so the licenses that stay beside a long list of beats stop under it. It's 0 without one.

## Install notes

`mechframe add licensing`, with payments, media and audio-player. Before the first sale:

1. A lawyer writes both agreements, `lease` and `exclusive`, over the skeletons the migration adds, and staff put them in use on Agreements.
2. payments is connected and open, with the seller's name filled in.
3. Both buckets have the CORS rule uploads need: PUT from the site's address, with `content-type` and `content-disposition`.

## Extension points

- The events above, and `licensing.license` through hook 9: another module's `GRANTS` can open a license's files.
- `options.Options`, for a site that draws its store at another address. `public.py` has the server's copy of its pages (`beats`, `listing`, `page`), and `public.ts` the store's reads, its checkout, a buyer's licenses and the parts its pages are made of (`BeatPlay`, `BeatWave`, `LicenseChoice`, `BuyBeat`, `AskForLicense`, `LicenseFiles`), for a site's own pages.
- A beat is `licensing.work` in `kernel.refs`, so another module can show one.

## Known limits

- One beat a checkout, apart from the shop's cart.
- Every payment is refunded whole. A part refunded in Stripe's dashboard leaves the license standing.
- The shares are printed, never paid out.
- Replacing a file replaces it for everyone who holds a license to it.
- A request is answered by email: the module takes no payment for one.
- A beat's waveform is a made-up shape, its own but not measured from its sound.
- `/beats` is one language, and its prices are in payments' currency.
- The agreement's font covers Latin, Greek and Cyrillic. A name in another script is refused before it's paid for, not printed blank.

## Source and license

New code for MechFrame, written to `dev plans/contracts/licensing.md`. The owner's code, proprietary (decision 0008). The PDF is made by ReportLab (BSD), set in Inter (SIL Open Font License 1.1, `backend/licensing/fonts/LICENSE.txt`).
