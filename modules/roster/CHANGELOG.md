# Changelog: roster

## 0.1.0

- The first build (`dev plans/contracts/roster.md`, decision 0076), from the Vibrant Mindz backend scaffold of 2026-11-15:
  - profiles with a name, an address (old ones moving on), a line, disciplines (the kernel's `roster_discipline`), a bio, a badge, a photo from media, up to eight links, and the account linked to them; hidden until staff show them, in staff's order;
  - a member's work as item references, any module's live things, in tabs named by the settings;
  - two permissions: `roster.profile.edit` (your own profile's photo, line, disciplines, bio, links and work, while you hold it) and `roster.profile.manage` (every profile, its order and its account);
  - Collective › Members, drawn to VM Website's AdminMembers board, and a profile's editor at `/admin/roster/<id>`, drawn to its AdminMember board;
  - the Collective page with its discipline filter and a member's page, drawn to the Collective and Artist boards, with their server copy (`ProfilePage`, `CollectionPage`, the sitemap);
  - search, item references (`roster.profile`), export and erase, and the Settings section "Collective";
  - `public.py`'s `profile_cards`, and `public.ts`'s reads and `MemberChip`.
