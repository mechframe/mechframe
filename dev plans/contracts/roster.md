---
feature: The roster module, a page per member of the collective (photo, name, what they do, their disciplines, their own words, a badge, links, and their work from the site's music, art and posts), the Collective page filtered by discipline, and Admin › Collective › Members, where staff add, order, show and link members to accounts and a member edits their own (Vibrant Mindz step 3's last; the side lane's M16)
status: approved
approved: 2026-11-29 (the owner: "approve as recommended but the 'disciplines' will still be used as a filter, I can work that out with the VM Website agent"; §8 as recommended, with 5's disciplines kept, as "Changes after approval" says)
plan: `docs/plans/vibrant-mindz-module-plan.md` §2 (its row) and `docs/plans/vibrant-mindz-backend/backend-plan.md` §6 (the artist role); VM Website's boards `design/site/Collective.dc.html`, `Artist.dc.html`, `AdminMembers.dc.html` and `AdminMember.dc.html`; VM Website's `dev plans/2026-11-23-wordpress-addresses.md`; the scaffold `modules/_roster/` (2026-11-15)
pr: one, roster 0.1.0, its number read from GitHub just before the push; decision 0076; migration `roster_0001`
---

# Contract: `roster`

## 1. Goal

Each member of the collective gets a page, without a deploy. The Collective page shows the members in the order staff set. A member's page has their photo, what they do, their own words, their links and their work from the site's music, art and posts, which search engines and AI crawlers read too. Staff add, order, show or hide members and link each one to the member's account. A member edits their own page. The site's homepage ring and its own views draw the same members.

## 2. Interfaces

### roster 0.1.0 (requires the kernel and `media ^0.1`)

**A profile** (content type `roster.profile`, "Members"; `search: true`, `taxonomy: ["roster_discipline"]`, no lifecycle):
- `name`: 1 to 120 characters, the name the member goes by;
- `slug`: its address `/collective/<slug>`, made from the name and editable (120 at most, unique, blog's slug rule held by a CHECK). A changed slug leaves a move, so the old address still opens the page (blog's `slug_move`, §8, 5);
- `line`: what they do, up to 80 characters ("MC, producer and poet"): the boards' `[Role]`;
- its **disciplines**: up to 12 terms of the vocabulary `roster_discipline` ("Disciplines", not hierarchical), set through `taxonomy.tag` (hook 2), for the Collective page's filter;
- `bio`: plain text up to 2,000 characters, line breaks kept;
- `badge`: up to 30 characters or empty, a pill on the card and the page ("Solo work");
- `photo_id`: a media image or none, at least 600 px on its shorter side;
- `links`: up to 8 https addresses in order, each named by its host (Bandcamp, Facebook, Instagram, SoundCloud, Spotify, TikTok, X, YouTube; any other is "Website");
- `work`: up to 48 item references (`{type, id}`, hook 11) in order (§8, 1);
- `user_id`: the account linked to it, or none; one profile per account;
- `shown`: whether the page is public (§8, 3); `on_ring`: whether the homepage ring shows it; `position`: its place in the order;
- `version`.

**Permissions** (§8, 2):
- `roster.profile.edit`: "Edit the profile linked to your account" (admin, editor). A site gives it to its artist role, with `media.image.upload` for a photo.
- `roster.profile.manage`: "Add, order, show, link and delete every profile" (admin, editor).
- Who may change what: staff holding `manage` change every field of every profile. Someone holding `edit` changes their own profile's photo, line, disciplines, bio, links and work, while they hold it; any other field from them is 403 `kernel.forbidden`. The routes read both through `require_owner_or`, and the service checks them on the locked row (portfolio's `router.who` and `service.may_change`).

**HTTP** (`/api/roster`, behind `require_module("roster")`).

**Public reads:**
- `GET /profiles?discipline=` → `{items: [MemberCard]}`: the shown profiles, in order (a site holds 500 at most, as built); with a discipline, those tagged with it. A discipline that isn't one is 404 `roster.discipline_not_found`.
  - `MemberCard` is `{id, slug, name, line, badge, disciplines: [{slug, label}], photo: Picture | null, on_ring, path}`; `Picture` is media's.
- `GET /disciplines` → `{items: [{slug, label}]}`: the disciplines that have a shown member, in the vocabulary's order.
- `GET /profiles/{slug}` → `Member`, or `MemberMoved {moved_to}` for an old slug of a shown profile. A hidden profile, an old slug of a hidden one, or no profile is 404 `roster.profile_not_found`, so a move never gives a hidden profile's address away.
  - `Member` is `MemberCard` plus `bio`, `links: [{url, service}]` and `tabs: [{label, items: [Ref]}]`.
  - `tabs` holds the live things of `work` only, in the member's order, each kind under its tab name (§8, 6); a tab with nothing live is left out. `Ref` is `kernel.refs.Ref`'s `{type, id, title, line, image, path}`.

**Admin routes** (behind the admin gate):
- `GET /admin/profiles` (`edit` or `manage`) → `{items: [AdminProfile], no_photo, no_words}`, in order. Without `manage`: your own profile only, and the two counts are null.
  - `no_photo` and `no_words` count the profiles with no photo, and those missing a line or a bio, for the page's notes.
- `GET /admin/profiles/{id}` (owner holding `edit`, or `manage`) → `AdminProfile`.
  - `AdminProfile` is every field above plus `picture | null`, `account: {id, name, may_edit} | null`, `work: [{type, id, title, line, image, live, gone}]`, `updated_at` and `path` (null while hidden).
- `POST /admin/profiles` (`manage`) takes `NewProfile {name, slug?, line?, user_id?}` → 201 `AdminProfile`, hidden, last in the order.
- `PATCH /admin/profiles/{id}` (owner holding `edit`, or `manage`) takes `{version, ...any field}` → `AdminProfile`.
- `PUT /admin/order` (`manage`) takes `{ids}`, every profile once → `{items: [AdminProfile]}`.
- `DELETE /admin/profiles/{id}` (`manage`) → 204.
- `GET /admin/accounts` (`manage`) → `{items: [{id, name, profile_id | null}]}`: every active account that may edit a profile (an owner, or a role holding `roster.profile.edit`), portfolio's `artists` copied.
- `GET /admin/disciplines` (`edit` or `manage`) → each discipline with its id, position and members, hidden ones too, as portfolio's.
- `GET /admin/kinds` (`edit` or `manage`) → `kernel.refs.types` without roster's own. `GET /admin/pick?type=&q=&cursor=` (`edit` or `manage`) → `kernel.refs.pick`, its live things only.

**Refusals:**
- 409: `roster.changed` (with the profile as it is now), `roster.slug_taken`, `roster.account_taken`.
- 422: `roster.unknown_discipline`, `roster.photo_not_found`, `roster.photo_too_small`, `roster.bad_link` (not https, or more than 8), `roster.unknown_kind`, `roster.work_not_found`, `roster.too_much_work`, `roster.not_a_member_account`, `roster.order_mismatch`, and the schema's own, for lengths.

**What a save does besides:**
- records the photo's place with `media.use(photo_id, owner="roster.profile:<id>", label=name, link="/admin/roster/<id>")`, and `media.release`s the old photo or, on a delete, the photo;
- indexes a shown profile for search (name, line, disciplines, bio), and removes a hidden or deleted one (hook 3, `search.py`);
- tags its disciplines with `taxonomy.tag`, and `taxonomy.untag_all` on a delete;
- audits `roster.profile.created`, `.changed` (the fields' names), `.shown`, `.hidden`, `.linked`, `.unlinked`, `.reordered` and `.deleted`, each holding ids, never words.

**Backend, `roster.public`** (for a site's own code, and for modules listing `roster` in `requires`):

```python
async def profile_cards(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[MemberCard]   # the shown ones, in the order given
# 0.1.2 ("Changes after approval"): the public API's reads, for a site's own pages and their server copy
async def members(db: AsyncSession, discipline: str | None = None) -> list[MemberCard]      # GET /profiles
async def member(db: AsyncSession, slug: str) -> Member | MemberMoved | None               # GET /profiles/{slug}
async def disciplines(db: AsyncSession) -> list[MemberDiscipline]                         # GET /disciplines
async def page(db: AsyncSession) -> CollectivePage                                        # GET /page
```

**Item references (hook 11), `refs.py`:** one type, `roster.profile` ("Members"). Its line is the member's line, its image the photo's smallest copy, its path `/collective/<slug>` while shown, and `live` means shown. `pick` finds profiles by name, hidden ones too. With this, discography's Credits board can link a credit to a member, and featured can feature one, and neither imports roster.

**Server copy (SPEC 9):**
- `/collective` is a `CollectionPage` with an `ItemList` of each shown member.
- `/collective/<slug>` is a `ProfilePage` whose `mainEntity` is a `Person`: `name`, `description` (the line), `image`, `url`, `sameAs` (the links) and `memberOf` (the site, an `Organization`). Its words name the disciplines and list each tab's things as links.
- The sitemap holds `/collective` and each shown profile.

**Settings** (a section "Collective" on Settings, saved under `kernel.settings.manage`):
- `title` (str, "Members", 60 at most) and `lead` (str, "", 300 at most): the Collective page's top;
- `booking_link` (str, ""): a path on the site, such as `/contact`, or an https address. Empty hides "Book {name}";
- `tab_names` (`{type: label}`): what each kind's tab is called on a member's page, its own label when it's left out. Kinds given one name share a tab (§8, 6).

**Hooks:** refs, taxonomy, search, server copy; export and erase (hook 7): an export gives the profile linked to the person, and an erase keeps the page and removes the link (§8, 4). No seed (a site's own seed makes its members and disciplines), no Dashboard card, no job.

**Events:** it emits `roster.profile.deleted` (v1 `{id}`), so a module pointing at a member can let go; since 0.1.6, once a deleted profile leaves the trash for good (hook 15, `revisions.md`). It listens to nothing: the foreign key and hook 7 cover a deleted account, so the scaffold's `auth.user.deleted` and `roster.profile.published` go.

**Web:**
- **`/admin/roster`** (`roster.profile.edit`) is "Members" in the sidebar's Collective section, drawn as the AdminMembers board.
  - With `manage`: the title "Members", the lead "The members of the collective. Drag to set their order on the Collective page and the homepage ring.", "Add a member" and "View the Collective page".
  - **Disciplines** opens a dialog to add, rename, reorder and delete them, as portfolio's (`kernel.taxonomy.manage`).
  - **The notes** (`manage` only): "No member has a photo yet" or "{n} members have no photo", with "Upload the first"; "{n} members have no line or bio", with "Each card shows only the name until it's filled in. Members can fill in their own."
  - **The table:** a drag grip with Move up and Move down (featured's rows), #, the member (photo or initials, name, line), Photo ("No photo"), Account (its name, or "No account"), On the site ("Shown", "Hidden", or "Shown, not on the ring"), Edit. Under it: "Members can edit their own profile. Everything they change is in the activity log."
  - Without `manage`: straight to your own profile's editor, or "No profile is linked to your account yet. Ask an admin to link one."
- **`/admin/roster/<id>`** (owner holding `edit`, or `manage`), drawn as the AdminMember board, on its own path (memory "editor needs own path"):
  - the title is the name, with "Shown on the Collective page at /collective/<slug>" (and "and on the homepage ring"), View profile and Save;
  - **Profile:** the photo (media's `ImagePicker`, "Square, at least 600 px"), Name, Address, What they do, Disciplines (the board's chips, "Used for filters on the Collective page"), Bio and Badge;
  - **On this page:** the work, by tab, each with its picture, title and line, Remove, Move up and Move down; "Not live yet" or "Gone from the site" on one that shows nowhere; Add opens a picker of a kind, then a search;
  - **Links:** up to 8, each named by its service;
  - **Account** (`manage`): a menu of `GET /admin/accounts`, or "No account", and whether it can edit this profile;
  - **On the site** (`manage`): "Show on the Collective page", "Show on the homepage ring", and its place ("1 of 7"), set on the list;
  - Delete (`manage`), the kit's SaveConflict and its unsaved-changes guard. A field the person can't change is shown, not editable.
- **`/collective`**, drawn as the Collective board's top and Members: the `title`, the `lead`, the discipline filter and the cards (the photo at 4 by 5, or initials; the name, the line, the badge). Nothing shown: "Nothing here yet."
  - **The filter:** "All" and each discipline of `GET /disciplines`, as portfolio's chips: each a link to `/collective?discipline=<slug>`, with `aria-current`, and no row while no discipline has a shown member. How it looks is VM Website's to draw (the owner, with its session); this is the plain row until its board says otherwise.
- **`/collective/:slug`**, drawn as the Artist board: the crumbs, the photo, the badge, the name, the line, the bio, "Book {name}" while `booking_link` is set, the links, the tabs (the kit's tabs, with arrow keys), and "Also in the collective" (each other shown member, photo or initials). An old slug moves to the new one.
- **`@/modules/roster/public`:** `useMembers`, `useMember`, `useDisciplines`, `isMoved`, `pathOf`, `MemberChip` and the types `MemberCard`, `Member`, so a site's own Collective view and homepage ring draw roster's members, as VM Website's Music and Blog draw discography's and blog's. The scaffold's `<RosterRing>` goes (§8, 5).

## 3. Data

Branch `roster`, migration `roster_0001`, `depends_on` `kernel_0014` and `media_0001`. It grants its `default_roles`.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `roster_profile` | `id` | uuid | no | PK |
| | `slug` | varchar(120) | no | unique; CHECK the slug rule |
| | `name` | varchar(120) | no | CHECK `btrim(name) <> ''` |
| | `line` | varchar(80) | no | `''` |
| | `bio` | text | no | `''` |
| | `badge` | varchar(30) | no | `''` |
| | `photo_id` | uuid | yes | media's image, no FK (SPEC 10) |
| | `links` | jsonb | no | `'[]'` |
| | `user_id` | uuid | yes | FK `auth_user.id` ON DELETE SET NULL; unique |
| | `shown` | boolean | no | false |
| | `on_ring` | boolean | no | true |
| | `position` | smallint | no | index |
| | `version` | int | no | 1 |
| | `created_at`, `updated_at` | timestamptz | no | now |
| `roster_work` | `profile_id` | uuid | no | FK `roster_profile.id` ON DELETE CASCADE |
| | `position` | smallint | no | PK (`profile_id`, `position`) |
| | `ref_type` | varchar(80) | no | unique (`profile_id`, `ref_type`, `ref_id`) |
| | `ref_id` | uuid | no | index (`ref_type`, `ref_id`) |
| `roster_slug_move` | `slug` | varchar(120) | no | PK |
| | `profile_id` | uuid | no | FK `roster_profile.id` ON DELETE CASCADE |

- **The disciplines** are the kernel's `kernel_term_link`, not a column.
- **The scaffold's** `display_name`, `photo_key`, its `disciplines` column, `visible`, `on_home_ring` and its table `roster_link` go.
- **Export and erase are true:** a profile names the account linked to it.

## 4. Files

- **`modules/_roster/` becomes `modules/roster/`** (`git mv`), its `module.json`, `MODULE.md` and `CHANGELOG.md` saying what's agreed here:
  - `backend/roster/`: `__init__` (`CSP` empty), `models`, `schemas`, `service`, `router`, `public`, `refs`, `search`, `server_copy`, `privacy`, `events`. The scaffold's `jobs.py` goes.
  - `migrations/roster_0001_roster.py`.
  - `web/`: `module.web.ts`, `api.ts`, `reads.ts`, `public.ts`, `pages/RosterAdmin.tsx`, `pages/ProfileEditor.tsx`, `pages/Collective.tsx` and `pages/Member.tsx` (the scaffold's `Public.tsx`), `components/` (the row, the card, `MemberChip`, the work list and its picker, the Disciplines dialog and the filter), `settings/CollectiveSettings.tsx`, `roster.css`.
  - `tests/`: `backend`, `contract`, `web` and `e2e`.
- **Generated again,** each by its own tool (`docs/COMMANDS.md`): `openapi.json`, then `schema.ts` once `package.json`'s `api:*` lines name roster; `catalog.json`; `docs/HOST-VARIABLES.md`; the event's schema; `docs/PROGRESS.md` and the ledger's rows from `docs/progress.json` (step 3's `prs` gains this PR, and step 3 is done).
- **The decision:** `docs/decisions/0076-roster.md`. **Elsewhere:** a row in `dev plans/README.md`. SPEC and the kernel don't change (§8, 1).
- **Not mine:** VM Website's seed gives its artist role `roster.profile.manage`, which opens every profile to every artist. It is to give `roster.profile.edit` and `media.image.upload` instead, and make the seven members; VM Website's session does that, and points its own Collective view and ring at `@/modules/roster/public`. discography's Credits board linking a credit to a member is discography's (the main lane's), through `roster.profile`.

## 5. Conventions this follows

- SPEC 6 to 10 and 14.8; the skills `mechframe-module-extractor`, `alembic-multi-module-migrations` and `module-contract-lint`.
- portfolio's two permissions, its account menu, and its disciplines through taxonomy with their dialog and chips (decision 0074); blog's slug moves and its site-facing `public.ts`; featured's references kept as `{ref_type, ref_id}`, its ordered rows and its picker; discography's photo through `ImagePicker`, `media.use` and `release`.
- The memories `new-module-hidden-tests`, `editor-needs-own-path`, `react-render-time-sync-traps`, `worktree-playwright-config` and `version-bump-regenerates`.

## 6. Non-goals

- **Invites.** ~~"Invite an artist" waits for the kernel's invites (K2 step 10, decision 0029).~~ Dropped ("Changes after approval", 2026-12-20). A member signs up, or staff invite them from People › Invites, and staff link the account.
- **Work gathered by credit without picking** (§8, 1), and the profile-tabs hook (hook 10), which stays before wave 2b's `profiles`.
- **The Videos tab:** no kind credits a video to a person yet. It comes when videos are a kind (the main lane's ask C).
- **"Find {name} in Community":** waits for `community` (step 4).
- **The Collective board's group photo, "Vibrified Music" and "Book the collective",** and the homepage ring's drawing: the site's own views.
- **Redirects from the WordPress site's addresses** (`/solos-by-j-tone/` and the rest): the site's go-live plan.
- **Messages to members** ("Ask the artists"), and the members list's second-factor column (§8, 5).
- **Comments, reactions and sharing** on a profile.

## 7. Acceptance

- **Backend (pytest):**
  - each field's limits, each 409 and 422, and the photo's size;
  - the guard: a member holding `edit` changes their own photo, line, bio, links and work, gets 403 on another profile and on any staff field, and loses their hold when `edit` is taken away; an editor holding `manage` changes everything;
  - a hidden profile is 404 in public, in search and in the sitemap; an old slug answers its move;
  - disciplines through taxonomy: the filter, `GET /disciplines` holding only those with a shown member, a deleted discipline leaving its members unfiltered, and a member tagging their own;
  - the work: only live things in `tabs`, in order, under their tab names; a draft and a gone thing left out; `pick` gives live things only; an unknown kind refused;
  - order: `PUT /admin/order` with every profile once, and 422 otherwise;
  - one profile per account, and accounts that can't edit refused;
  - `media.use` and `release`; `refs`; `search`; `server_copy` (words, JSON-LD, sitemap); export and erase;
  - two saves of one profile at once make one version, a real race checked with a mutant.
- **HTTP contract:** each route's access; the public reads hold no hidden profile, no account and no address.
- **Web (Vitest):** the list (notes, columns, drag and the keyboard's moves, the Disciplines dialog), the editor for staff and for a member (fields they can't change), the work picker, the conflict; the Collective page and its filter; a member's page (tabs and arrow keys, booking link only when set, a move); the settings section.
- **E2E** (from the main checkout, the other lane told before and after): Members, a profile, the Collective page and a member's page in both themes at 1440 and 390, axe clean; a member added, shown, given work and opened at their address.
- **Gates:** `module-contract-lint`; `python -m tools.validate_schemas`; `tests/` and `kernel/tests/contract/`; then on a fresh site `mechframe add roster` and `mechframe check`.

## 8. Open questions for the owner

1. **How a member's work reaches their page.**
   - *Recommended:* item references, picked. The member or staff add their albums, tracks, pieces and posts to the page, in the order they choose, from a picker of everything live on the site. It's one PR, touching no other module and not the kernel. It works for a member with no account yet, and crawlers read each member's work. The cost: a new release shows on a member's page once someone adds it there, not by itself.
   - *The other ways:*
     - **The profile-tabs hook (hook 10) now.** Each module draws its own tab of what's credited to the member's account: portfolio's Art and blog's Posts in their own PRs, discography's Music in the main lane's, since its credits name a member's profile, not an account. It's automatic, as the AdminMember board's "Gathered automatically" says. But it's about five PRs, step 3 waits for all of them, a member with no account shows no work, crawlers don't read the tabs, and decision 0052's open question on the hook (a public name and handle) is asked now.
     - **Automatic by credit, through item references.** Hook 11 gains "what's credited to this account", so it's automatic and crawlers read it. It amends the kernel and SPEC, and portfolio, blog and discography each answer it in their own PRs.
2. **A member's own permission.**
   - *Recommended:* yes, `roster.profile.edit`, apart from staff's `roster.profile.manage`, as portfolio's `add` is. `require_owner_or` lets through anyone holding the permission it names, so an artist role given `manage`, as VM Website's planned seed does, could edit every member (decision 0074's trap). A member changes their photo, line, bio, links and work (and, since approval, their disciplines); staff alone change the name, the address, the badge, showing, the ring, the order and the account.
   - *The other ways:* a member changes their name and badge too; or one permission, and artists edit every profile.
3. **Shown or hidden.** *Recommended:* a new profile starts hidden, and a hidden one has no public page (404, no search, no sitemap). The ring shows only shown members with "Show on the homepage ring". *The other way:* a new profile shows at once.
4. **When a member's account is deleted or erased.** *Recommended:* the page stays, as the collective's, and loses its link to the account; staff delete the page if they're asked. *The other way:* the profile goes with the account.
5. **Smaller calls, each as recommended unless you say:**
   - the boards' `[Role]` is the line "What they do", a field the AdminMember board lacks; the "Solo work" tag is the badge, typed by staff;
   - ~~the AdminMember board's disciplines go~~: kept, as a filter (the owner, 2026-11-29; "Changes after approval");
   - the AdminMembers board's "Invite an artist" is "Add a member" (§6); "Ask the artists", the Second factor column (the kernel's People page shows it) and the Page column go; Account and On the site columns come in;
   - "Can edit: Own profile, portfolio, beats" is whether the account can edit this profile: roster can't speak for other modules;
   - a renamed member's old address keeps working (blog's moves);
   - the homepage ring, and the Collective board's group photo, Vibrified Music and Book the collective, stay VM Website's own views, drawing roster's members; roster gives no ring component;
   - the settings `title`, `lead` and `booking_link`; no seed.
6. **The tabs' names.** *Recommended:* the setting `tab_names`, so VM Website names albums and tracks "Music", pieces "Art" and posts "Posts", as the Artist board does. A tab shows only with something live in it, so the board's empty tabs ("No art from J Tone yet") don't show. *The other way:* each kind's own name (Albums, Tracks, Pieces, Posts), with no setting.
7. **The order of work.** *Recommended:* one PR, roster 0.1.0. Then VM Website's seed change and its views (§4), sent to its session, and discography's "Link it" for a credit, to the main lane.

## Changes after approval

- **2026-11-29, disciplines kept** (the owner, at approval: "the 'disciplines' will still be used as a filter, I can work that out with the VM Website agent"). §8, 5 had dropped them. A profile has any number of the kernel taxonomy's `roster_discipline` terms, staff edit the list as portfolio's, and a member tags their own as they write their own line; the Collective page takes `?discipline=` and draws a plain filter row until VM Website's board draws its own. §2, §3, §4, §6 and §7 say so.

- **2026-11-29, roster 0.1.2, the public reads** (VM Website Dev 32's ask, with the owner's OK; the site's `contracts/roster-pages.md` §8, 1): `roster.public` gains `members`, `member`, `disciplines` and `page`, each the public route's answer as Python, and exports their types (`Member`, `MemberMoved`, `MemberDiscipline`, `CollectivePage`), so a site's own Collective page, member pages and ring, and their server copy, read roster as `discography.public`'s `releases` and `release` read discography. `members` with a discipline that isn't raises the route's `roster.discipline_not_found` (404); `member` answers None where the route is 404.

- **2026-12-20, "Invite an artist" dropped** (the owner: "Drop it"). The kernel's invites came with K2 step 10 (#251, #253, decision 0099), but the Members board no longer draws the button, and roster can't know which role an invite should carry. Staff invite from People › Invites with the role set, then link the account on Members. No roster code changes: the button was never built.

## Changes as built (roster 0.1.0, `claude/roster-contract-owner-a7eeaa`)

None changes what was approved; each says what §2 meant, or adds what a screen needed.

- **The Collective page's words** come from a public `GET /api/roster/page` (`CollectivePage {title, lead, booking_link}`), since the kernel's settings read is the admin's (portfolio's `GET /art`).
- **The answer models are named apart from other modules'**: `MemberDiscipline`, `MemberDisciplineList`, `AdminMemberDiscipline`, `AdminMemberDisciplineList`, `WorkKind` and `WorkKindList`. portfolio's `Discipline` and featured's `Kind` share the site's OpenAPI, and one name in two modules makes it rename both.
- **A staff field sent unchanged by a member passes;** one they change is 403. The editor shows those fields read-only to a member and sends only what changed.
- **New work must be there; work already on the page stays** when its thing is gone or its module is off, shown as "Gone from the site" until it's removed. The picker offers live things only, so a member's page never lists a draft.
- **A profile holds 12 disciplines at most,** each once, where the approved draft said any number: more is 422 `kernel.invalid_request`, the schema's own (§2 says so now).
- **`PUT /admin/order`** answers the whole list as `GET /admin/profiles` does, with the notes' counts.
- **The editor** lists the work in the member's order with each one's kind, not grouped by tab; its Save and View profile sit in the page's head, as the AdminMember board draws them. Added beyond the boards: Remove photo, and Delete this profile for staff.
- **Links** collapse a repeat, and an empty field is left out.
- **The e2e spec** runs on the e2e server's own answers: a profile needs no storage until it has a photo.
- **Codex on #177:**
  - the admin list's lookup of every profile's work asks `kernel.refs.find` in batches of 200 at most, each id once, so many profiles' work can't break the list or the order;
  - the picker reads past a source's pages of drafts (five at most) for live things, and Load more follows its cursor;
  - a role that manages profiles holds `roster.profile.edit` too: an admin route and a sidebar link name one permission each in the kernel, so Members names `edit` (MODULE.md's install notes).
- **cubic and CodeRabbit on #177** (each behaviour with a test seen failing first):
  - **a site holds 500 members at most:** every list answers all of them and an order names each, so the 501st is 422 `roster.too_many_profiles`. It replaces the draft's 200 on the public list, which left staff unable to order a site past 200;
  - a link that won't parse is 422 `roster.bad_link`, a booking link needs a host of its own, and a tab name's kind must be `<module>.<name>`;
  - the export holds the whole profile (its disciplines, photo, work and places); the server copy draws "Book {name}" while the setting has a link;
  - roster's own downgrade test takes its rows from the kernel's tables and media's while they stay;
  - the web: a hand-typed `?discipline=` that isn't a slug is not found; a filter loading draws no "Nothing here yet."; tab ids are their index; another member loading draws nothing rather than an error; the page doesn't wait for the others; the words' read can be retried; the picker stops at 48; a card's photo is decoration inside its link; initials by code point; the form's slug, link and accent rules as the server's; a body's `body.<field>` errors beside their field; a conflict answered with theirs throughout closes; the profile, Members and the Disciplines dialog say when the disciplines don't load; the dialog's Rename and Delete name their discipline, and a discipline typed while one is added stays; Settings' tab names keep their order and say their error once;
  - **`public.ts` gives more than §2 listed:** `useCollectivePage`, `COLLECTIVE`, `initialsOf`, and the types `MemberCards`, `MemberLink`, `MemberMoved`, `MemberPhoto`, `MemberDiscipline`, `WorkItem` and `WorkTab`, for a site's own pages; MODULE.md's Extension points list them all.
