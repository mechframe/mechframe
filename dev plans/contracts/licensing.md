---
feature: The licensing module, the beat store: beats sold under license tiers, each sale with its own agreement, private files and a public check page
status: draft
approved: —
plan: `docs/plans/vibrant-mindz-module-plan.md` §6; `skills/beat-license-generator/SKILL.md`; the scaffold `modules/_licensing/`
pr: —
---

# Contract: `licensing`

The owner, 2026-12-27: build it now, without holding the launch. No code until this is approved.

## 1. Goal

A visitor hears a tagged beat, picks a license, reads the exact agreement, pays, and gets the files and the agreement as a PDF. Anyone can check a license at `/license/<id>`. An exclusive sells once. The team adds beats, sets the tiers and sees every license.

## 2. Interfaces

**Requires** the kernel, `payments` and `audio-player`. The scaffold said `shop` and `downloads` too; this drops both:
- payments was made to take money for licensing directly (decision 0086). shop's cart has no place for a buyer's legal name, the agreement they accept, or a hold on a whole beat across its tiers (§8, 2).
- downloads delivers only what `shop.order.paid` names (decision 0088). A license opens its own files, through hook 9.

**HTTP** (`/api/licensing`; models are named in the build's `openapi.json`):

| Route | Access | Does |
| --- | --- | --- |
| `GET /works`, `GET /works/{slug}` | public | Beats for sale, filtered by genre, mood, key and BPM range; one beat with its tiers |
| `POST /works/{slug}/agreement` | public, rate-limited | `{tier, legal_name, artist_name}` → `{text, hash}`, the agreement as it would be sold |
| `POST /works/{slug}/checkout` | public, rate-limited | The same and `{email, hash, accepted: true}` → `{url}`. 409 `licensing.unavailable`; 409 `licensing.terms_changed` when the hash isn't today's |
| `GET /licenses/{license_id}` | public, rate-limited | Beat, tier, artist name, date and status only; one 404 for unknown and malformed |
| `GET /mine` | signed in | The person's licenses |
| `POST /licenses/{id}/files/{format}/link` | `require_access("licensing.license")` | A signed link of 5 minutes: `mp3`, `wav`, `stems` or `agreement` |
| `GET /keys/{key}`, `POST /keys/{key}/files/{format}/link` | public, rate-limited | The same for a guest, by the emailed key; only its SHA-256 is kept |
| `/admin/works`, `/admin/tiers`, `/admin/templates`, `/admin/licenses` | the permissions below | Add, edit, publish and withdraw; new versions; resend, revoke, refund |

**Permissions:** `licensing.work.add` (an artist's own beats, through `require_owner_or`), `licensing.work.manage` (everyone's; the split decision 0074 asked for), `licensing.tier.manage`, `licensing.license.read`, `licensing.license.manage`.

**Events:** hears `payments.checkout.completed`, `.expired` and `payments.refund.issued`, with `purpose` `licensing.sale:<id>`. Emits `licensing.license.issued` and `licensing.work.sold_exclusive`.

**Hooks:** 1 (publishing), 2 (genre and mood), 7 (privacy), 9 (`licensing.license`), 11 (references), 12 (`Options(path="/beats")`), search, server copy, setup and attention.

**Rules the build keeps:**
1. **Terms are frozen at sale:** the text, its SHA-256 and the tier's numbers are stored on the license. Tiers and templates are versioned; an edit never changes a sold license.
2. **A template still holding `[LAWYER:` can't be made active,** and with no active template nothing is for sale.
3. **An exclusive sells once:** its checkout holds the beat for payments' 31 minutes, and no new checkout starts meanwhile. A partial unique index is the last guard; a payment that loses is refunded in full. A lease checkout begun before the hold is honoured as a lease, and the exclusive's agreement must say earlier leases stand.
4. **Full files are private.** Only the tagged preview is public, and it's a separate upload: v1 doesn't tag audio itself.
5. **A full refund revokes the license** and its links. A refunded exclusive's beat comes back `withdrawn`, for staff to list again.
6. **The mail links to the PDF:** the kernel's email takes no attachments.

**New dependency:** `reportlab`, for the PDF. Its license and audit are checked before it's added.

## 3. Data

Branch `licensing`, `licensing_0001`. Every id is a UUID; times are UTC.

| Table | Holds |
| --- | --- |
| `licensing_work` | slug, title, BPM, key, owner, cover, `status` (`draft`, `for_sale`, `sold_exclusive`, `withdrawn`), `held_until`, `held_by` |
| `licensing_file` | work, format (`preview`, `mp3`, `wav`, `stems`), storage key, size; unique by work and format |
| `licensing_tier`, `licensing_template` | key and version (unique together), the terms or the text, active |
| `licensing_price` | work, tier key, price: a beat's own price, when it isn't the tier's |
| `licensing_split` | work, name, share; a work's shares add up to 100 |
| `licensing_sale` | checkout id, work, tier version, template version, names, address, accepted text's hash, time, IP and browser |
| `licensing_license` | public id (80 random bits), sale, work, names, tier and splits as sold, `exclusive`, text, hash, PDF key, key's hash, status (`active`, `revoked`) |

`CREATE UNIQUE INDEX licensing_one_exclusive_per_work ON licensing_license (work_id) WHERE exclusive AND status = 'active'`

## 4. The starting tiers (Q1: drafted for the owner to edit)

Prices and caps are a draft, not advice and not market data. Published guides put a basic lease at about $20 to $30 with 10,000 to 100,000 streams, a premium one at 250,000 to 500,000, and a non-exclusive writing split at 50/50 [sourced: search summaries of TuneCore's, Hypebot's and other guides, 2026-12-27; the pages weren't read in full]. Every other number is mine [inferred].

| | Basic | Premium | Trackout | Unlimited | Exclusive |
| --- | --- | --- | --- | --- | --- |
| Price | $29.99 | $49.99 | $99.99 | $199.99 | set per beat, from $499 |
| Files | MP3 | MP3, WAV | MP3, WAV, stems | MP3, WAV, stems | MP3, WAV, stems |
| Audio streams | 100,000 | 500,000 | 1,000,000 | no cap | no cap |
| Copies sold | 2,000 | 5,000 | 10,000 | no cap | no cap |
| Music videos | 1 | 1 | 2 | no cap | no cap |
| Paid shows | 10 | 50 | no cap | no cap | no cap |
| Term | 2 years | 3 years | 5 years | 10 years | no end |
| Writing split, artist / producer | 50 / 50 | 50 / 50 | 50 / 50 | 50 / 50 | 50 / 50 |
| Film, TV, ads and games | no | no | no | no | ask |
| Credit | "prod. by …" | the same | the same | the same | the same |

**Only a lawyer writes the agreement's words:** the grant, ownership, publishing, restrictions, Content ID and what an exclusive does to earlier leases. The module ships a skeleton with those marked `[LAWYER: …]`.

## 5. The build, a PR each

1. **licensing 0.1.0:** the tables, selling, issuing, the PDF, the check route, guests' keys and hook 9.
2. **0.1.1:** the admin's Beats, Tiers, Agreements and Licenses, from the board "Admin: Marketplace products".
3. **0.1.2:** `/beats`, a beat's page, `/license/<id>` and the account's Licenses. It lands after VM Website measures it.

What VM Website sends comes first between them. Conventions: SPEC 5 to 16; payments' `public.py`; downloads for private files and keys; shop for holds.

## 6. Non-goals (v1)

- No payouts: splits are a report (Q5).
- No quotes for film, ads or games, and no "make an offer" (§8, 3).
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
10. Playwright: hear, choose, accept, pay (the harness's Stripe fake), download, check.

**Done when** those pass, SPEC 16's rows are green, and VM Website has measured the pages. Beats go on sale only once the owner puts the lawyer's agreements in.

## 8. Open questions

1. **The tiers:** are §4's prices, caps, terms and splits right to start from? They can be changed in the admin at any time.
2. **Checkout:** one beat at a time, apart from the shop's cart (recommended), or in the same cart as merch?
3. **Film, TV, ads and games:** a "request a license" form in a later version (recommended), or in the first?
