# Changelog: roster

## 0.1.5

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): accounts' names and who may edit a profile are read through the kernel's public `kernel.people`, not the kernel's own account and role tables, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.4

- `refs.py`'s `PAGES` (hook 11's account pages, decision 0090): each account's page is its profile's while it's shown, read through `kernel.refs.pages`, so community links an Artist's name to their page without importing roster. Roster's own routes still never answer an account. It names the kernel's new `refs.Pages`, so a site takes the kernel from this release with it (`mechframe upgrade kernel`).

## 0.1.3

- Requires media `>=0.1.4 <0.3`, so a site takes media 0.2.0's videos with it; it uses nothing of media's that changed (decision 0083).

## 0.1.2

- `roster.public` gains the public API's reads as Python, for a site's own Collective page, member pages and ring, and their server copy (VM Website's ask, with the owner's OK): `members(db, discipline=None)`, `member(db, slug)`, `disciplines(db)` and `page(db)`, as `GET /api/roster/profiles`, `/profiles/{slug}`, `/disciplines` and `/page` answer; it exports `Member`, `MemberMoved`, `MemberDiscipline` and `CollectivePage` too.
- The editor's fieldset headings, Disciplines, On this page and Links, in the font's own line, as 0.1.1 did for its card headings (the rest of VM Website's K5).
- The Collective settings are read in one place, `service.settings_of`, by the routes, the server copy and `public.py`.

## 0.1.1

- Collective › Members and a profile's editor drawn nearer VM Website's redrawn AdminMembers and AdminMember boards (its board check of 2026-11-29, D1 to D4 and K3 to K6, sent with the owner's OK):
  - the members' list in the kit's card, its heads and rows sharing one set of columns, so each head sits over its column (D1, K4); the heads 12 px at 600, a name 14 px at 600, the cells 20 px apart (6 px from each other's sides under 48rem);
  - a long name breaks in its cell instead of running into Edit (D2), and Edit is the kit's small button (K3);
  - the two notes 12 px apart and 20 px over the list (D3, as discography's);
  - a work row's words keep the row's width, its buttons on a line under them below 40rem (D4);
  - the editor's card headings in the font's own line (K5) and its side column 320 px (K6, as discography's).
- The e2e spec measures each of them in both themes, at 1440 and 390.

## 0.1.0

- The first build (`dev plans/contracts/roster.md`, decision 0076), from the Vibrant Mindz backend scaffold of 2026-11-15:
  - profiles with a name, an address (old ones moving on), a line, disciplines (the kernel's `roster_discipline`), a bio, a badge, a photo from media, up to eight links, and the account linked to them; hidden until staff show them, in staff's order;
  - a member's work as item references, any module's live things, in tabs named by the settings;
  - two permissions: `roster.profile.edit` (your own profile's photo, line, disciplines, bio, links and work, while you hold it) and `roster.profile.manage` (every profile, its order and its account);
  - Collective › Members, drawn to VM Website's AdminMembers board, and a profile's editor at `/admin/roster/<id>`, drawn to its AdminMember board;
  - the Collective page with its discipline filter and a member's page, drawn to the Collective and Artist boards, with their server copy (`ProfilePage`, `CollectionPage`, the sitemap);
  - search, item references (`roster.profile`), export and erase, and the Settings section "Collective";
  - `public.py`'s `profile_cards`, and `public.ts`'s reads and `MemberChip`.
