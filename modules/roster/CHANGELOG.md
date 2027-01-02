# Changelog: roster

## 0.1.11

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): members' pages are public and the site's own words, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.10

- Changed (the owner's pick, 2026-12-31): on a phone, 600px and under, a member's name on Members stands on a line of its own, under the arrows and Edit, so it shows whole. That was so under 390px alone; at 390px a longer name still broke in the middle of a word. At 601px and wider nothing moves.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: in a browser at 320, 360, 390, 430, 600 and 601px, seen failing first.

## 0.1.9

- Changed: adding work to a member's page is done in the kit's window (`ItemPicker`, decision 0155): every kind of thing is searched at once as it's typed, with a chip for each kind.
- Fixed: on a phone, a member can be dragged by their dots. A finger could only press Move up and Move down.
- Changed: the list is the kit's `SortList` (decision 0156). A member looks lifted while they're held, their dots take the arrow keys, Home and End, and the dots and Edit are 44px on a phone.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.29` or later, so upgrade the kernel first.

## 0.1.8

- Fixed: on a screen narrower than 390px, a member's name stands on a line of its own, under the arrows and Edit. At 320px it had 23px between them and broke after every third letter. At 390px and wider nothing moves.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: in a browser at 320, 360 and 383px, seen failing first.

## 0.1.7

- Fixed: when someone else saved the Collective's settings first, Settings says to choose which values to keep and draws the choice, as every other section does. It said so and drew nothing, so the only way on was to reload.
- Fixed: when **Load more** fails, in a profile's Add to this page, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.6

- Added: **History** in a profile's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through roster's own save, so it's checked as any save is and can itself be undone. What can't come (an address another member took, a photo, a discipline or a thing of their work that's gone, an account that's somebody else's now) leaves the profile as it is now there, and the note names it. A member sees and brings back versions of their own profile; the name, the address, the badge, the account and the ring stay as staff left them. Showing and hiding a page is never part of a version.
- Changed: a deleted profile goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's hidden, with its address, the addresses that led to it, its photo, its work, its account and its place in the order.
- Changed: `roster.profile.deleted` goes out once a deleted profile is gone for good, 30 days later or at Delete forever, not at the delete. So a name in the credits linked to a member stays linked if the profile comes back; until then the Credits board says the member is gone.
- Changed: a deleted profile's photo stays "Used in" that profile until then, so the library keeps the picture.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of roster's own changes.
- **To upgrade:** copy the module's files again over the site's.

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
