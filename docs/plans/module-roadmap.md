# Module roadmap after v1.0

The owner picked the modules on 2026-11-13 from a backlog of about 140 ideas (Must, Want, Later or Nah per module); the owner's picks and answers are the source of truth, and decision 0018 records them. Change a pick and this plan gets redone.

**The count:** 78 Must (76 picked, plus `maps` and `invoices` promoted on 2026-11-13), 17 Want, 39 Later, 4 Nah, plus `sms` marked "yes, but not via Twilio". All 7 framework tools are Must. The 12 contract hooks were settled separately (below).

**The second round (2026-12-29):** the owner rated 32 new ideas: 23 Must, 6 Want, 3 Later, none Nah. Their Musts are marked **new** in the waves below, which gain two: **Care**, before wave 1, and **Food**, beside it. With the first round's, that makes 101 Must plus `sms`.

**The third round (2026-12-30):** the owner rated 50 more ideas, 34 modules and 16 parts for the kit: 45 Must, 1 Want, 4 Later, none Nah. Their Musts are marked **3rd** below, and the parts make a new group, **Kit**. That makes 146 Must plus `sms`. With this many Musts the order is what counts, so a few go ahead of their wave:

1. `chargebacks` (wave 2a), before a site takes real orders in any number: `payments` doesn't listen for Stripe's disputes, so a buyer whose bank takes the money back keeps the license or the download.
2. `item-picker`, `sort-list`, `upload-box` and `date-picker` (Kit): modules have built the first three by hand several times over, and every module after them would build another.
3. `snag-list` (Care): it shortens the checking of everything else.
4. `feeds` (wave 1), `hours` (wave 3b) and `download-codes` (wave 2a): small, and nothing else has to come first.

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
| `snag-list` **3rd** | M | `site-remote`, for an agent to read the list | Staff click what's wrong on the live page and say why; the place, the page and the screen's size are kept as a list to work through |
| `site-watch` **3rd** | M | kernel jobs | Uses each site as a visitor would (pages, a form, a checkout's start) and says when one breaks, or when a domain or certificate is about to run out. It runs somewhere other than the site it watches, since a site that's down can't say so. `status-page` (wave 4) is what the public sees |
| `test-copy` **3rd** | M | `backups` | A private copy of a live site to try an update on: the content real, the people made up before the copy leaves, and its mail and payments off |
| `error-desk` **3rd** | S | none | The errors visitors' browsers hit, grouped, with the page and the kind of device, and nothing that says who. `crash-reports` (wave 4) is for a site owner's own apps |

## Kit: the parts modules share

The kernel's UI kit has none of these. Each lands with the first module that needs it, apart from the first four, which replace what's there and come first. A part that replaces hand-built ones moves those modules to it, or there are just more of them.

| Part | Effort | First needed by | What it does |
|---|---|---|---|
| `item-picker` **3rd** | S | now: eight modules have their own | One search that finds a song, product, post or photo and puts it in |
| `sort-list` **3rd** | S | now: community, dishes, featured and roster have their own | Rows put in order by touch, mouse or keyboard |
| `upload-box` **3rd** | S | now: discography, featured, licensing and media each draw their own progress | Drop, paste or photograph a file, over `kernel.uploads` |
| `date-picker` **3rd** | S | now: ten forms use the browser's own | Plain choices for a day and a time, with the time zone said |
| `menus-tips` **3rd** | S | `data-grid` | A row's menu of further actions, and short hints |
| `charts` **3rd** | M | `analytics-adapters` | Lines, bars and small trends on the theme's tokens, with the same numbers as a table |
| `calendar-view` **3rd** | M | `editorial-calendar`, `booking`, `events` | A month, a week or a list, its things moved by dragging or by keyboard |
| `visual-editor` **3rd** | L | `email-builder` | Formatting shown as it's typed. What's kept stays Markdown (decision 0055) |
| `motion` **3rd** | M | any site | Moves between pages, things easing in on scroll, numbers counting up; still under `prefers-reduced-motion` |
| `shelf` **3rd** | S | any site | A row to swipe, with arrows on a computer |
| `zoom-viewer` **3rd** | M | `galleries`, portfolio | A large picture looked at up close, only the part in view loaded |
| `moving-backgrounds` **3rd** | M | any site | Slow light, smoke and grain in the theme's colours, easy on a phone's battery, still under `prefers-reduced-motion` |
| `countdown` **3rd** | S | `drops` | Counts down to a moment, then becomes the button |
| `waveform-editor` **3rd** | M | licensing, `stem-player` | Trim, fade, and choose the part people hear before they buy |
| `bracket` **3rd** | S | `contests` | Who meets whom, filled in as each round is decided |
| `print-view` **3rd** | S | `recipes`, `invoices`, shop's orders | A clean page on paper |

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
| `feeds` **3rd** | S | none; `podcast` (wave 2c) needs it |
| `content-collector` **3rd** | M | forms |
| `phone-app` **3rd** | S | none |
| `glossary` **3rd** | S | none |

Build `forms`, `consent`, `analytics-adapters` and `site-search` first: every site needs them. The kernel already holds groundwork for `consent`, `site-search`, `bot-shield`, `privacy-center`, `security-center`, `account-center` and `setup-wizard`.

- `seo`: how each public page looks in search and when it's shared, what's missing, and its share picture.
- `link-check`: dead links, missing pictures and embeds that stopped playing.
- `site-remote`: an AI agent the owner trusts works the site's admin under its own key and permissions. `agent-ready` (wave 5) is for visitors' agents.
- `feeds`: a site's posts, episodes and releases as RSS. No module has a feed today.
- `content-collector`: a link that asks one person for just what's missing (a photo, a bio, lyrics), their answers kept as drafts for staff to publish.
- `phone-app`: the site on a phone's home screen with its own icon, and a page for when it's offline. An iPhone shows a site's notices only once it's been added this way, so `web-push` (wave 2b) needs it.
- `glossary`: a word explained once, and opened wherever it's used.

Wants that fit here: `maintenance`, `jobs-dashboard`, `impersonation`, `a11y`, `cost-watch` (what a site spends on AI, storage and email, with a limit).

## Food: beside wave 1

Small and self-contained, so the side lane can take it while wave 1 runs. Proves it on: a food site.

| Module | Effort | Needs |
|---|---|---|
| `allergy-filter` **new** | M | dishes, with its allergens as a list too |
| `pantry` **new** | S | dishes |
| `label-check` **3rd** | M | the kernel's AI |
| `made-it` **3rd** | S | dishes, media, kernel moderation |
| `kitchen-converter` **3rd** | S | none |

- `allergy-filter`: a visitor sets what they avoid once, and every dish with it is flagged. It never calls a dish safe, and a dish with nothing signed off says so. A dish's allergen line is free text today, which can't be matched safely, so `dishes` gains a list the sign-off covers first.
- `pantry`: pick what's in the kitchen, see which dishes use it.
- `label-check`: a visitor pastes or photographs an ingredients label, and the site's own rules point out what to look at. Like `allergy-filter`, it never calls a food safe.
- `made-it`: a visitor's photo and note after making a dish, shown once staff approve it.
- `kitchen-converter`: cups to grams for each kind of flour, one pan's size to another's, and oven temperatures.
- `cook-mode` needs steps and amounts, which `dishes` never holds, so it waits for `recipes` (wave 3b).

## Wave 2a: sell more

Proves it on: the Vibrant Mindz store and fan memberships.

| Module | Effort | Needs |
|---|---|---|
| `chargebacks` **3rd** | M | payments, hearing Stripe's disputes; downloads and licensing, pausing what was sold |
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
| `download-codes` **3rd** | S | downloads |
| `stock-room` **3rd** | M | shop |
| `auctions` **3rd** | L | shop, payments |

- `gift-cards`, `loyalty` and `credits` each keep a balance that must never drift: settle one ledger for the three before building the first.
- `product-feeds`: the shop's products in outside catalogs and AI shopping assistants. Check each catalog's rules when it's built.
- `chargebacks`: when a buyer's bank disputes a payment, the site pauses what was bought and gathers the proof before Stripe's deadline: the order, the receipt, and downloads' record of what was fetched.
- `download-codes`: a code printed on a CD, a tag or a card, and whoever has it gets the files, through hook 9's grants.
- `stock-room`: low-stock warnings, a record of what came in and went out, and stock in more than one place. A variant holds one number today.
- `auctions`: timed bids for one-of-a-kind pieces. Its contract starts with how long a card can be held, and what happens when the winner doesn't pay.

Wants that fit here: `courses` (after memberships), `restock-alerts` (with a wishlist), `merch-table` (selling at shows from the same stock), `repeat-orders` (the same thing shipped every month; `memberships` sells access).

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
| `giveaways` **3rd** | M | forms, bot check hook |
| `find-a-time` **3rd** | S | none |

`open-calls`: an artist posts what they need and people answer with a clip. `galleries`: photo albums by event, uploaded in bulk. `giveaways`: a winner drawn at random, with a record of the draw; the rules for one differ by place, so its contract starts there. `find-a-time`: a few dates offered, each person marks the ones that work, and it picks the best.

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
| `flyer-maker` **3rd** | M | media, social |
| `mix-notes` **3rd** | M | audio-player |
| `release-planner` **3rd** | M | discography |
| `sample-pads` **3rd** | M | audio-player, downloads |
| `transcripts` **3rd** | M | media; a speech-to-text provider, chosen then |
| `certificates` **3rd** | S | portfolio |
| `screens` **3rd** | M | none |
| `site-widgets` **3rd** | M | audio-player, shop |

- `listening-party`: everyone hears a release at the same moment, with live chat.
- `stem-player`: fans mute and solo a song's parts; `contests` can use it for remixes.
- `splits`: who owns what share of a song or a product, and paying each their cut. It moves money to other people, so its contract starts with the payout provider's rules.
- `flyer-maker`: a post, release or product as a finished picture in each network's size, in the theme's look. `social` can't post where a picture is required without one.
- `mix-notes`: an unreleased track shared by a private link, with notes left on the second they're about, and its versions side by side.
- `release-planner`: from a release date back to what has to be done by when, and by whom.
- `sample-pads`: a sample pack played on the page, its loops in time with each other, before it's bought.
- `transcripts`: a video's captions and the words of a recording, written for staff to fix, then searched by visitors.
- `certificates`: a numbered certificate for a painting or a print, with a public page that says it's real, as a license has.
- `screens`: full-screen pages for a shop's TV or a live stream.
- `site-widgets`: a site's player, product or sign-up on another site. A page may not be framed today, so its contract starts there.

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
| `approvals` **3rd** | M | lifecycle hook |
| `claims-check` **3rd** | M | the kernel's AI |

- `approvals`: a draft waits, with notes on it, until someone who may publish says yes.
- `claims-check`: reads a draft for health promises, prices and guarantees with nothing behind them. It was put off when `social` was built (2026-11-22).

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
| `hours` **3rd** | S | none |
| `services` **3rd** | S | none; `booking` reads it |

`estimator`: a visitor chooses options, gets a price range, and the lead lands in the Inbox. `hours`: when a place is open, with holidays and a closed-today switch, for people and for search engines; no setting holds it today. `services`: what's offered, for how much and how long, with photos.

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

The first round's 78 Musts are a lot, but 64 of them are S or M, and the extraction pipeline (`mechframe-module-extractor`, `module-contract-lint`) makes those quick. The time goes into the 14 L's: `migrate`, `client-portal`, `crm`, `booking`, `directory`, `feed`, `groups`, `contests`, `rooms`, `wiki`, `helpdesk`, `license-keys`, `enterprise-sso`, `ai-studio`. The second round's 23 add one L, `splits`, and the third's 45 add two, `auctions` and `visual-editor`.

## Parked

**Later (46):** badges, referrals, jobs, link-in-bio, testimonials, collections, qa, commissions, affiliates, crowdfunding, abandoned-cart, marketplace, tickets, waivers, reservations, proofing, before-after, surveys, popups, experiments, takedowns, identity-check, proposals, smart-links, tour-dates, lyrics, fan-requests, flash, aftercare, prints, city-alerts, clips, meal-plans, coaching, menu, locations, discord-sync, esign, accounting; from the second round, quizzes, reader and job-tracker; from the third, name-your-price, pickup, read-aloud and weekly-rundown.

**Nah (4):** fan-wall, voice, 3d-viewer, email-sync.

## Skill ideas

`mechframe-hook-designer` (in `skills/`) lands the wave 0 hooks. The skills the later waves want are in `docs/SKILL-BACKLOG.md`.
