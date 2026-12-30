---
feature: The licensing module, the beat store: beats sold under license tiers, each sale with its own agreement, private files and a public check page
status: approved
approved: 2026-12-28, the owner, with the answers in §8
plan: `docs/plans/vibrant-mindz-module-plan.md` §6; `skills/beat-license-generator/SKILL.md`; built in `modules/licensing/`
pr: —
---

# Contract: `licensing`

The owner, 2026-12-27: build it now, without holding the launch. Approved 2026-12-28.

## 1. Goal

A visitor hears a tagged beat, picks a license, reads the exact agreement, pays, and gets the files and the agreement as a PDF. Anyone can check a license at `/license/<id>`. An exclusive sells once. Someone who wants a beat for a film, show, ad or game sends a request. The team adds beats, sets the tiers, and sees every license and request.

## 2. Interfaces

**Requires** the kernel, `payments` and `audio-player`. The scaffold said `shop` and `downloads` too; this drops both:
- payments was made to take money for licensing directly (decision 0086). shop's cart has no place for a buyer's legal name, the agreement they accept, or a hold on a whole beat across its tiers (§8, 2).
- downloads delivers only what `shop.order.paid` names (decision 0088). A license opens its own files, through hook 9.

**HTTP** (`/api/licensing`; models are named in the build's `openapi.json`):

| Route | Access | Does |
| --- | --- | --- |
| `GET /works`, `GET /works/{slug}` | public | Beats for sale, filtered by genre, mood, key and BPM range; one beat with its tiers, each `available`, or `testable` for staff while the store is shut (0.1.3) |
| `GET /filters` | public | The genres, moods, keys and tempos the beats for sale have (0.1.3) |
| `POST /works/{slug}/agreement` | public, rate-limited | `{tier, legal_name, artist_name}` → `{text, hash, price, currency}`, the agreement as it would be sold |
| `POST /works/{slug}/checkout` | public, rate-limited | The same and `{email, hash, accepted: true}` → `{url}`. 409 `licensing.unavailable`; 409 `licensing.terms_changed` when the hash isn't today's |
| `POST /checkout/end` | public, rate-limited | `{key}`, from Stripe's Back link → 204: that checkout ended early and its hold given back, once Stripe has ended it |
| `POST /requests` | public, rate-limited | `{work, name, email, company, use, project, budget, message}` → 202: a license asked for. `use` is `film`, `tv`, `ad`, `game` or `other` |
| `GET /licenses/{license_id}` | public, rate-limited | Beat, tier, artist name, date and status only; one 404 for unknown and malformed |
| `GET /mine` | signed in | The person's licenses |
| `POST /licenses/{id}/files/{format}/link` | `require_access("licensing.license")` | A signed link of 5 minutes: `wav`, `stems`, `mp3` or `agreement`, whichever the license holds |
| `GET /keys/{key}`, `POST /keys/{key}/files/{format}/link` | public, rate-limited | The same for a guest, by the emailed key; only its SHA-256 is kept |
| `/admin/works`, `/admin/tiers`, `/admin/templates`, `/admin/licenses`, `/admin/requests` | the permissions below | Add, edit, publish and withdraw; new versions; resend, revoke, refund; mark a request answered or closed |

**Permissions:** `licensing.work.add` (an artist's own beats, through `require_owner_or`), `licensing.work.manage` (everyone's; the split decision 0074 asked for), `licensing.tier.manage`, `licensing.license.read`, `licensing.license.manage`, `licensing.request.manage`.

**Events:** hears `payments.checkout.completed`, `.expired` and `payments.refund.issued`, with `purpose` `licensing.sale:<id>`. Emits `licensing.license.issued`, `licensing.work.sold_exclusive` and `licensing.request.received`.

**Hooks:** 1 (publishing), 2 (genre and mood), 7 (privacy), 9 (`licensing.license`), 11 (references), 12 (`Options(path="/beats")`), search, server copy, setup and attention.

**Rules the build keeps:**
1. **Terms are frozen at sale:** the text, its SHA-256 and the tier's numbers are stored on the license. Tiers and templates are versioned; an edit never changes a sold license.
2. **A template still holding `[LAWYER:` can't be made active,** and with no active template nothing is for sale.
3. **An exclusive sells once:** its checkout holds the beat for payments' 31 minutes, and no new checkout starts meanwhile. A partial unique index is the last guard; a payment that loses is refunded in full. A lease checkout begun before the hold is honoured as a lease, and the exclusive's agreement must say earlier leases stand.
4. **Full files are private.** Only the tagged preview is public, and it's a separate upload: v1 doesn't tag audio itself.
5. **A full refund revokes the license** and its links. A refunded exclusive's beat comes back `withdrawn`, for staff to list again.
6. **The mail links to the PDF:** the kernel's email takes no attachments.
7. **A request sells nothing and holds nothing.** It tells the staff, who answer by email; a price agreed there isn't taken by this module in v1.

**New dependency:** `reportlab`, for the PDF. Its license and audit are checked before it's added.

## 3. Data

Branch `licensing`, `licensing_0001`. Every row's id is a UUID (a license also has a public number, below); times are UTC.

| Table | Holds |
| --- | --- |
| `licensing_work` | slug, title, BPM, key, owner, cover, the kernel's lifecycle columns, `sold_exclusive_at`, `held_until`, `held_by`; the state staff see (`draft`, `scheduled`, `for_sale`, `sold_exclusive`, `withdrawn`) is worked out from them |
| `licensing_file` | work, format (`preview`, `mp3`, `wav`, `stems`), storage key, size; unique by work and format |
| `licensing_tier`, `licensing_template` | key and version (unique together), the terms or the text, active |
| `licensing_price` | work, tier key, price: a beat's own price, when it isn't the tier's |
| `licensing_split` | work, name, share; a work's shares add up to 100 |
| `licensing_sale` | checkout id, work, tier version, template version, names, address, accepted text's hash, time, IP and browser |
| `licensing_request` | work, name, email, company, use, project, budget, message, `status` (`new`, `answered`, `closed`) |
| `licensing_license` | public id (80 random bits), sale, work, names, tier and splits as sold, `exclusive`, text, hash, PDF key, key's hash, status (`active`, `revoked`) |

`CREATE UNIQUE INDEX licensing_one_exclusive_per_work ON licensing_license (work_id) WHERE exclusive AND status = 'active'`

## 4. The tiers (the owner, 2026-12-28)

| | Basic | Premium | Exclusive |
| --- | --- | --- | --- |
| Price | $49.99 | $99.99 | set per beat, from $499 |
| Files | WAV, no stems | WAV and stems | all files |

**No tier restricts use:** the owner, "we're not restricting people on any of the streams/copies sold/music videos/etc". So a tier has no caps and no field for one, and the agreement's skeleton says there are none.

Still mine, not the owner's words [inferred]; each is a line on the tier or the template, so it can change without code:
- **No end date** on any tier, read from the "etc".
- **The writing split starts at 50 / 50** on every tier, as in the draft the owner answered.
- **Film, TV, ads and games go through the request form,** on every tier (the third answer). The agreement says so.

**Only a lawyer writes the agreement's words:** the grant, ownership, publishing, restrictions, Content ID and what an exclusive does to earlier leases. The module ships a skeleton with those marked `[LAWYER: …]`.

## 5. The build, a PR each

1. **licensing 0.1.0:** the tables, selling, issuing, the PDF, the check route, guests' keys, hook 9 and the request route.
2. **0.1.1:** the admin's Beats, Tiers, Agreements, Licenses and Requests, from the board "Admin: Marketplace products".
3. **0.1.2:** a fix to the beat editor.
4. **0.1.3:** `/beats`, a beat's page with its request form, `/license/<id>` and the account's Licenses. It lands after VM Website measures it.

What VM Website sends comes first between them. Conventions: SPEC 5 to 16; payments' `public.py`; downloads for private files and keys; shop for holds.

## 6. Non-goals (v1)

- No payouts: splits are a report (Q5).
- No quote or payment for a request inside the module, and no "make an offer" on a tier.
- No free download for an email, no bundles, no upgrade from one tier to another, no audio tagging.
- No legal wording from us.

## 7. Acceptance

Each seen failing first, in `modules/licensing/tests/`:
1. Editing a tier or a template leaves a sold license's text, hash and PDF as they were.
2. A template with `[LAWYER:` can't be active, and a missing field fails to render.
3. A hash that isn't today's is refused at checkout.
4. Two exclusive checkouts at once: one starts, one is 409. Two payments: one license, one refund.
5. A lease begun before an exclusive's hold is still issued.
6. A completed event heard twice issues one license; a refund heard first issues none.
7. No file links before payment, after a refund, or for another person.
8. The check route never gives the legal name, address or price.
9. An artist with `licensing.work.add` can't edit another's beat.
10. A request is stored and tells the staff, holds no beat, and is refused for a beat that isn't for sale.
11. No tier or agreement carries a cap on streams, copies, videos or shows.
12. Playwright: hear, choose, accept, pay (the harness's Stripe fake), download, check.

**Done when** those pass, SPEC 16's rows are green, and VM Website has measured the pages. Beats go on sale only once the owner puts the lawyer's agreements in.

## 8. The owner's answers (2026-12-28)

1. **The tiers:** three, not the five drafted: Basic, Premium and Exclusive, with no usage limits (§4). Trackout, Unlimited and every cap are dropped.
2. **Checkout:** one beat at a time, apart from the shop's cart.
3. **Film, TV, ads and games:** the "request a license" form is in the first version. Leaving it for later lost.
4. **Beats stay on their own page** (2026-12-29): Marketplace › Products lists only the shop's products, though its board draws a beat among them. A settled difference from the board, not a fault to raise.
