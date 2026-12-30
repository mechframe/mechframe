# roster

A page per member of a collective, band or team: their photo, what they do, their disciplines, their own words, a badge, their links and their work from the rest of the site, shown in staff's order on the Collective page. The contract is `dev plans/contracts/roster.md`; decision 0076 records the module and its two permissions.

## What it does

A profile has a name, an address under `/collective/` (made from the name, editable; an old one moves on to the new), a line saying what they do, up to 12 disciplines, a bio, a badge (such as "Solo work"), a photo from the media library (at least 600 px on its shorter side), up to eight https links (each named by its host: SoundCloud, Instagram and the rest), and its work: other modules' things through item references (hook 11), in the member's order. It's hidden until staff show it; a hidden profile has no public page. The disciplines are the kernel's taxonomy (`roster_discipline`): staff holding `kernel.taxonomy.manage` add, rename and delete them on Members.

**Who may change a profile** (decision 0076): someone holding `roster.profile.edit`, such as a site's artist role, changes the profile linked to their account (its photo, line, disciplines, bio, links and work) only while they hold it. Staff holding `roster.profile.manage` change everything: the name, the address, the badge, showing it and putting it on the homepage ring, the order, and the account it's linked to. The kernel's `require_owner_or` lets through anyone holding the permission it names, so an artist role must hold `edit`, never `manage`.

Collective › Members lists every profile in order, dragged (or moved with Move up and Move down) to set it, with notes while photos, lines or bios are missing. A profile's editor has its own address, `/admin/roster/<id>`; a member holding `edit` alone goes straight to theirs. A save someone else got to first asks which to keep. The editor's History (0.1.6) lists the last 50 saves and brings one back, and a deleted profile waits in Trash for 30 days: both through the kernel's hook 15.

The Collective page, `/collective`, shows the shown members as cards, with a filter by discipline (`?discipline=<slug>`) while any discipline has a shown member. A member's page, `/collective/<slug>`, has their photo, badge, name, line, bio, "Book {name}" while the settings have a booking link, their links, their work in tabs (each kind named by the settings, a tab only with something live in it), and "Also in the collective".

## Use when / avoid when

- Use when: the site represents a group, such as a collective, band or team, whose members each need their own page.
- Use when: members should edit their own page, and staff choose who shows and in what order.
- Use when: a member's page should show their music, art or posts from the rest of the site.
- Avoid when: every signed-up visitor needs a profile; use profiles.
- Avoid when: it's a single artist with one about page; use pages.

## What it adds

- **Routes**, under `/api/roster`:
  - public: `GET /profiles?discipline=` (the shown members in order; 404 `roster.discipline_not_found`), `GET /profiles/{slug}` (a member's page, or `{moved_to}` for an old slug; 404 `roster.profile_not_found`), `GET /disciplines` (those with a shown member) and `GET /page` (the settings' title, lead and booking link);
  - `roster.profile.edit` or `roster.profile.manage`: `GET /admin/profiles` (every profile for `manage`, with `no_photo` and `no_words`; else yours), `GET` and `PATCH /admin/profiles/{id}`, `GET /admin/disciplines`, `GET /admin/kinds` and `GET /admin/pick?type=&q=&cursor=` (a kind's live things);
  - `roster.profile.manage`: `POST /admin/profiles`, `DELETE /admin/profiles/{id}`, `PUT /admin/order` and `GET /admin/accounts`;
  - refusals: 403 `kernel.forbidden`; 409 `roster.changed` (with the profile now), `roster.slug_taken` and `roster.account_taken`; 422 `roster.unknown_discipline`, `photo_not_found`, `photo_too_small`, `bad_link`, `unknown_kind`, `work_not_found`, `too_much_work`, `not_a_member_account` and `order_mismatch`.
- **Tables:** `roster_profile`, `roster_work` and `roster_slug_move` (migration `roster_0001`, branch `roster`). The disciplines are the kernel's `kernel_term_link`.
- **Web:** `/admin/roster` (Members, under the sidebar's Collective), a profile's editor at `/admin/roster/<id>`, the Collective page at `/collective`, a member's page at `/collective/:slug`, Collective in the site's header, and the Settings section "Collective".
- **Hooks:** taxonomy (`roster_discipline`), search (`roster.profile`, shown ones), item references (`refs.py`, `roster.profile`, "Members", and `PAGES`, a shown profile as its account's page), server copy (a `ProfilePage` whose `mainEntity` is a `Person` for a member, a `CollectionPage` for the list, the sitemap), export and erase (the profile linked to a person; erase keeps the page and removes the link), and versions and the trash (0.1.6, hook 15: `roster.profile`, every save of what the editor saves but whether it's shown, seen and brought back by staff holding `manage`, and by a member for their own; a deleted profile held for 30 days, its photo with it).
- **Events:** emits `roster.profile.deleted` (v1 `{id}`) once a deleted profile is gone for good, 30 days in the trash later or at Delete forever; listens to nothing.
- **Permissions:** `roster.profile.edit`, `roster.profile.manage`.

## Settings and env vars

- `title` (string, default `Members`): the Collective page's title.
- `lead` (string, default empty): the line under it.
- `booking_link` (string, default empty): where "Book {name}" goes, a path on the site such as `/contact` or an https address; empty hides it.
- `tab_names` (json, default `{}`): what each kind's tab is called on a member's page, by type (`{"discography.release": "Music", "discography.track": "Music", "portfolio.piece": "Art"}`); kinds given one name share a tab, and a kind left out is called by its own label.

They're saved on Settings under `kernel.settings.manage`, as every module's are. No env vars: photos are media's.

## Install notes

`mechframe add roster` (it needs `media`, 0.2.15 or later, since a profile's versions name its photo with `names`). The migration makes no profile and no discipline: add them on Members, or in the site's seed. A site's artist role takes `roster.profile.edit` and `media.image.upload` (to upload a photo), never `roster.profile.manage`. A role that manages profiles holds `roster.profile.edit` too, as admins and editors do from the migration: Members and a profile's editor name `edit`, since the kernel's `defineModule` gives an admin route and a sidebar link one permission each (Codex on #177). A member's account is linked from their profile's editor once they've signed up, or accepted an invite staff sent from People › Invites with their role set.

## Extension points

- Backend `public.py`: `async def profile_cards(db, ids) -> list[MemberCard]` (shown ones, in the order given, never an account). For a site's own Collective page, member pages and ring, and their server copy (0.1.2), the public API's reads as Python: `members(db, discipline=None) -> list[MemberCard]` (`GET /profiles`; a discipline that isn't raises its 404 `Problem`), `member(db, slug) -> Member | MemberMoved | None` (`GET /profiles/{slug}`, None where it's 404), `disciplines(db) -> list[MemberDiscipline]` and `page(db) -> CollectivePage`; it exports those four types too.
- Web `public.ts`: `MemberChip`, `useMembers({ discipline })`, `useMember(slug)`, `useDisciplines()`, `useCollectivePage()`, `pathOf`, `initialsOf`, `isMoved`, and the types `MemberCard`, `Member`, `MemberCards`, `MemberLink`, `MemberMoved`, `MemberPhoto`, `MemberDiscipline`, `WorkItem` and `WorkTab`, so a site's own Collective view and homepage ring draw roster's members.
- `refs.py` gives `roster.profile` to any module that points at things through `kernel.refs`: discography's credits, featured's slots.
- `refs.py`'s `PAGES` gives each account its shown profile as its page, through `kernel.refs.pages` (decision 0090): community links an Artist's name to it. It tells the site's own modules which account a shown page belongs to; roster's own routes still never answer an account.

## Known limits

- A site holds 500 members at most: the lists answer every one, and an order names each.

- A member's work is picked, not gathered by credit: a new release shows on their page once someone adds it there (decision 0076). The profile-tabs hook (hook 10) waits for wave 2b's `profiles`.
- No Videos tab: no kind credits a video to a person yet.
- "Find {name} in Community" waits for `community`.
- No "Invite an artist": staff invite from People › Invites with the artist's role set, then link the account to its profile on Members (the owner, 2026-12-20).
- The homepage ring is the site's own drawing, from `useMembers()`; roster gives no ring component.
- The members list's second-factor column is the kernel's People page's, not roster's.

## Source and license

New code for MechFrame, proprietary (decision 0008).
