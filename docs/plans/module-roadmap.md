# Module roadmap after v1.0

The owner picked the modules on 2026-11-13 from a backlog of about 140 ideas (Must, Want, Later or Nah per module); the owner's picks and answers are the source of truth, and decision 0018 records them. Change a pick and this plan gets redone.

**The count:** 78 Must (76 picked, plus `maps` and `invoices` promoted on 2026-11-13), 17 Want, 39 Later, 4 Nah, plus `sms` marked "yes, but not via Twilio". All 7 framework tools are Must. The 12 contract hooks were settled separately (below).

**The second round (2026-12-29):** the owner rated 32 new ideas: 23 Must, 6 Want, 3 Later, none Nah. Their Musts are marked **new** in the waves below, which gain two: **Care**, before wave 1, and **Food**, beside it. With the first round's, that makes 101 Must plus `sms`.

Everything below runs after the Vibrant Mindz build in the module plan (kernel → content → community → payments/shop/downloads → v1.0 gate and launch → licensing and audio-player → print-on-demand). Each wave ends by running on a real site.

---

## The owner's answers (2026-11-13)

1. **Hooks.** The 10 hooks that Must modules need are Must. **i18n:** v1 adopts a "no hard-coded UI strings" rule; full translations are Later. **Flags:** Later, until A/B testing (`experiments`) is wanted; VybeSite's parts switch covers on/off meanwhile.
2. **SMS provider: chosen at wave 3b,** from a comparison researched then (the owner, 2026-11-13). `sms` is built as a provider adapter either way, so nothing waits on it until then.
3. **`maps` and `invoices` promoted to Must.** `maps` lands in wave 3b ahead of `directory` and `events`; `invoices` lands in wave 3a ahead of `client-portal`. `proposals` stays Later.
4. **No migration for Vibrant Mindz.** The new Vibrant Mindz site is built from scratch, so `migrate` stays in wave 3a for client sites.

---

## Wave 0: contract hooks (before v1.0 freezes)

| Hook | Musts that need it | Call |
|---|---|---|
| Search index | site-search, semantic-search, concierge, docs | Must |
| Consent categories | consent, analytics-adapters, social-feeds, video | Must |
| Entitlements | memberships, video member-only streams, ai-studio | Must |
| Bot check | bot-shield, forms, reviews, submissions | Must |
| Export and erase | privacy-center | Must; already in SPEC 5 and 10 (`data_hooks`), needs only an export contract test |
| Content lifecycle | editorial-calendar, drops, podcast, changelog, announcements | Must |
| Taxonomy | directory, recipes, docs, wiki | Must |
| Profile tabs | profiles | Must |
| Dashboard cards | setup-wizard, fleet | Must; builds on the `admin.dashboard.widget` slot (SPEC 8) |
| Seed data | catalog-site, visual-regression, theme-generator | Must |
| i18n | none | Rule now (no hard-coded UI strings); full i18n Later |
| Flags | experiments (Later) | Later |

Gate: each hook in SPEC.md with a passing contract test. Each one lands with the `mechframe-hook-designer` skill: one repo decision record for the batch, one PR per hook.

## Framework tools: when each lands

| Tool | When | Why then |
|---|---|---|
| `provenance-scan`, `quality-gate` | Now, during v1 extraction | Code is being lifted from VybeSite right now |
| `visual-regression`, `catalog-site` | After wave 1 | Enough modules and seed data to show |
| `theme-generator`, `fleet` | Wave 3a | Second and third sites appear |
| `platform-bridge` | After wave 5 | Opens the desktop phase |

---

## Care: keep live sites safe

First, because sites are live now and what's in them can't be made again. Proves it on: the first site with real content.

| Module | Effort | Needs | What it does |
|---|---|---|---|
| `backups` **new** | M | kernel storage and jobs | Copies the database and the buckets' files to a second place on a schedule, and proves a copy restores |
| `mail-log` **new** | S | kernel email | Whether each email went out, bounced or failed. The kernel never logs an address or a body, so its contract first says what may be kept, for how long, and who sees it |
| `revisions` **new** | M | a contract hook | Older versions of any content, and a 30-day trash. Each module fills the hook, so every module built before it is one more to retrofit |

## Wave 1: foundations every site uses

Small, mostly S/M, and they unblock everything after. Proves it on: Vibrant Mindz right after launch.

| Module | Effort | Needs |
|---|---|---|
| `forms` | M | bot check hook |
| `bot-shield` | S | bot check hook |
| `consent` | M | consent hook |
| `analytics-adapters` | S | consent |
| `privacy-center` | M | export and erase hook |
| `legal` | S | none |
| `security-center` | M | kernel auth and audit |
| `account-center` | M | kernel auth |
| `site-search` | M | search hook |
| `redirects` | S | none |
| `data-grid` | M | UI kit |
| `import-export` | M | data-grid |
| `command-palette` | S | admin shell |
| `setup-wizard` | M | dashboard cards hook |
| `image-pipeline` | M | media library |
| `ai-gateway` | M | none |
| `seo` **new** | M | kernel server copy |
| `link-check` **new** | S | kernel jobs |
| `site-remote` **new** | M | API keys (K2 step 10, part B), which it's the first to need |

Build `forms`, `consent`, `analytics-adapters` and `site-search` first: every site needs them. The kernel already holds groundwork for `consent`, `site-search`, `bot-shield`, `privacy-center`, `security-center`, `account-center` and `setup-wizard`.

- `seo`: how each public page looks in search and when it's shared, what's missing, and its share picture.
- `link-check`: dead links, missing pictures and embeds that stopped playing.
- `site-remote`: an AI agent the owner trusts works the site's admin under its own key and permissions. `agent-ready` (wave 5) is for visitors' agents.

Wants that fit here: `maintenance`, `jobs-dashboard`, `impersonation`, `a11y`, `cost-watch` (what a site spends on AI, storage and email, with a limit).

## Food: beside wave 1

Small and self-contained, so the side lane can take it while wave 1 runs. Proves it on: a food site.

| Module | Effort | Needs |
|---|---|---|
| `allergy-filter` **new** | M | dishes, with its allergens as a list too |
| `pantry` **new** | S | dishes |

- `allergy-filter`: a visitor sets what they avoid once, and every dish with it is flagged. It never calls a dish safe, and a dish with nothing signed off says so. A dish's allergen line is free text today, which can't be matched safely, so `dishes` gains a list the sign-off covers first.
- `pantry`: pick what's in the kitchen, see which dishes use it.
- `cook-mode` needs steps and amounts, which `dishes` never holds, so it waits for `recipes` (wave 3b).

## Wave 2a: sell more

Proves it on: the Vibrant Mindz store and fan memberships.

| Module | Effort | Needs |
|---|---|---|
| `memberships` | M | entitlements hook, payments |
| `credits` | M | payments |
| `discounts` | M | shop |
| `drops` | M | shop, lifecycle hook |
| `tips` | S | payments |
| `shipping` | M | shop |
| `pricing-table` | S | payments |
| `waitlist` | S | invites |
| `bundles` **new** | M | shop |
| `returns` **new** | M | shop, and part refunds in payments (only whole ones today) |
| `gift-cards` **new** | M | shop, payments |
| `loyalty` **new** | M | shop |
| `product-feeds` **new** | M | shop |

- `gift-cards`, `loyalty` and `credits` each keep a balance that must never drift: settle one ledger for the three before building the first.
- `product-feeds`: the shop's products in outside catalogs and AI shopping assistants. Check each catalog's rules when it's built.

Wants that fit here: `courses` (after memberships), `restock-alerts` (with a wishlist), `merch-table` (selling at shows from the same stock).

## Wave 2b: fans and community

Proves it on: the Vibrant Mindz community, with beat and rap battles.

| Module | Effort | Needs |
|---|---|---|
| `profiles` | M | profile tabs hook |
| `follows` | S | profiles |
| `feed` | L | follows |
| `groups` | L | community |
| `polls` | S | port of VybeMindz polls |
| `bookmarks` | S | none |
| `reviews` | M | kernel moderation |
| `submissions` | M | forms, moderation |
| `open-calls` **new** | M | submissions |
| `galleries` **new** | S | media |
| `contests` | L | submissions |
| `live` | M | community chat |
| `rooms` | L | port of an existing voice and video stack (`docs/private/inventory.md`) |

`open-calls`: an artist posts what they need and people answer with a clip. `galleries`: photo albums by event, uploaded in bulk.

Wants that fit here: `web-push`.

## Wave 2c: music and media

Proves it on: the Vibrant Mindz music side.

| Module | Effort | Needs |
|---|---|---|
| `video` | M | memberships (member-only playback) |
| `radio` | M | audio-player |
| `podcast` | M | audio-player, lifecycle hook |
| `music-import` | S | discography |
| `press-kit` | S | none |
| `short-links` | S | analytics |
| `social-feeds` | S | consent |
| `transfer` | S | port of existing burn links (`docs/private/inventory.md`) |
| `listening-party` **new** | M | audio-player, community |
| `stem-player` **new** | M | audio-player |
| `visualizer` **new** | M | audio-player |
| `splits` **new** | L | licensing, payments |

- `listening-party`: everyone hears a release at the same moment, with live chat.
- `stem-player`: fans mute and solo a song's parts; `contests` can use it for remixes.
- `splits`: who owns what share of a song or a product, and paying each their cut. It moves money to other people, so its contract starts with the payout provider's rules.

Wants that fit here: `ab-player` (two versions of a sound, one button, the same place).

## Wave 3a: agency handoff

Proves it on: the first agency client site.

| Module | Effort | Needs |
|---|---|---|
| `migrate` | L | redirects |
| `invoices` | M | payments |
| `client-portal` | L | invoices |
| `white-label` | S | themes |
| `onboarding-tours` | M | none |
| `crm` | L | contact, campaigns, shop |
| `reports` | M | analytics |
| `email-builder` | M | campaigns |
| `announcements` | S | lifecycle hook |
| `editorial-calendar` | M | lifecycle hook |
| `zapier` | M | spec events |

Wants that fit here: `preview-links`, `client-mode`, `automations`. Framework tools: `theme-generator`, `fleet`.

## Wave 3b: service businesses

Proves it on: a booking site (tattoo or studio).

| Module | Effort | Needs |
|---|---|---|
| `maps` | S | none |
| `booking` | L | payments |
| `events` | M | maps |
| `directory` | L | taxonomy hook, maps |
| `recipes` | M | taxonomy hook |
| `google-business` | S | none |
| `sms` | S | kernel notifications; provider TBD (decision 2) |
| `estimator` **new** | M | forms, contact |
| `review-requests` **new** | S | google-business |
| `cook-mode` **new** | S | recipes |

`estimator`: a visitor chooses options, gets a price range, and the lead lands in the Inbox.

Wants that fit here: `calendar-sync`, `classes`, `age-gate`, `walk-ins` (a live line, with sms), `rentals` (L, with booking).

## Wave 4: software products

Proves it on: the CarbonDSP storefront.

| Module | Effort | Needs |
|---|---|---|
| `license-keys` | L | payments, downloads |
| `release-channels` | M | license-keys |
| `beta-program` | S | invites |
| `crash-reports` | M | none |
| `preset-exchange` | M | reviews, downloads |
| `docs` | M | search and taxonomy hooks |
| `faq` | S | none |
| `changelog` | S | lifecycle hook |
| `wiki` | L | taxonomy hook |
| `helpdesk` | L | docs |
| `public-api` | M | none |
| `orgs` | M | port of Basefra.me tenants |
| `enterprise-sso` | L | orgs |
| `status-page` **new** | S | none |

Wants that fit here: `ideas`, `feedback`.

## Wave 5: AI layer

Proves it on: retrofitted into every site so far.

| Module | Effort | Needs |
|---|---|---|
| `semantic-search` | M | site-search |
| `concierge` | M | semantic-search, ai-gateway |
| `agent-ready` | M | search hook |
| `prompts` | M | ai-gateway |
| `ai-studio` | L | credits, ai-gateway |

Wants that fit here: `ai-enrich`, `ai-moderation`, `ai-forms`.

---

## Size check

The first round's 78 Musts are a lot, but 64 of them are S or M, and the extraction pipeline (`mechframe-module-extractor`, `module-contract-lint`) makes those quick. The time goes into the 14 L's: `migrate`, `client-portal`, `crm`, `booking`, `directory`, `feed`, `groups`, `contests`, `rooms`, `wiki`, `helpdesk`, `license-keys`, `enterprise-sso`, `ai-studio`. The second round's 23 add one L, `splits`.

## Parked

**Later (42):** badges, referrals, jobs, link-in-bio, testimonials, collections, qa, commissions, affiliates, crowdfunding, abandoned-cart, marketplace, tickets, waivers, reservations, proofing, before-after, surveys, popups, experiments, takedowns, identity-check, proposals, smart-links, tour-dates, lyrics, fan-requests, flash, aftercare, prints, city-alerts, clips, meal-plans, coaching, menu, locations, discord-sync, esign, accounting; from the second round, quizzes, reader and job-tracker.

**Nah (4):** fan-wall, voice, 3d-viewer, email-sync.

## Skill ideas

`mechframe-hook-designer` (in `skills/`) lands the wave 0 hooks. The skills the later waves want are in `docs/SKILL-BACKLOG.md`.
