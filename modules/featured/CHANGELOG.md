# Changelog: featured

## 0.2.11

- Fixed: Add track offers Upload a track alone, and Add video offers Upload a video alone. Since 0.2.10 each drew every upload the site has, a kind the player doesn't take among them.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.2.10

- Changed: Add track, Add video and Add album are the kit's window (`ItemPicker`, decision 0155): it looks as it's typed, and where a player takes more than one kind they're searched together, with a chip for each. Files going up have a list of their own over the search, whatever kind is chosen.
- Fixed: on a phone, a player's songs and videos can be dragged by their dots. A finger could only press Move up and Move down.
- Changed: the list is the kit's `SortList` (decision 0156). A row looks lifted while it's held, its dots take the arrow keys, Home and End, and are 44px on a phone.
- Changed: the bars in Add track and Add video are the kit's `UploadBar` (decision 0157). They look as they did, and never say a percent they haven't reached: 39.6% is 39%, where it was 40%.
- Changed: a row's Starts and Ends are the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of their own, then the whole of it in words, the weekday and the time zone with it. A start that's gone by is still fine.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.2.9

- Fixed: when **Load more** fails, in Add track, Add video and Add album, what's shown stays and a note beside it says what didn't come, with Try again. It said the whole list couldn't be loaded before, over the rows that were there.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.2.8

- Fixed (the owner's upload test on staging): Add track (Add video, Add album) said "Added" on a thing's row, and nothing in the window said the list still had to be saved, so it was closed with the player left empty on the site. It says now, from the start: "What you add isn't in the site's player until you press Done, then Save and go live." The words are at the window's top, under its Upload, as a long list or a phone puts its foot out of view (VM Website's UP9).
- Tests: a song uploaded from the picker, saved before its stream file is made, is in the player's live list once it is.

## 0.2.7

- Fixed: Players' question about a file still going up turned into the one about unsaved changes as the file landed, with "Leave without saving" where "Stay" had been: a press meant for Stay left the page and lost the list's changes (VM Website's UP5). Its two buttons stay where they are until it's answered, and only its words change, to "No file is going up" and what leaving would still lose, which a screen reader says. A file that fails meanwhile is no longer called an unsaved change there.

## 0.2.6

- VM Website's board check of the pop-ups (`AdminPlayers.dc.html`, F7), with the owner's call to meet the board: 16 px between a pop-up's parts, not 20, and Upload a video (Upload a track) and Search 38 px tall, not 34. The buttons at a pop-up's foot and each row's Add stay 34. The pop-ups with no board (a placement's dates, a new player's form and its Remove step) take the same 16 px; Remove's paragraph had the browser's own margins too, 32 px over its buttons, and has none now. The boards spec measures every one of them, with the Spotlight's settings and Add track, in both themes at 1440 and 390 (cubic on #294).
- Fixed (VM Website's F8, on main before #294): on a tablet or a phone, a line kept on one line widened a pop-up or a player's own list past the screen instead of being cut short. Add track with a track that isn't on the site yet ran 208 px over at 390, with Search, Add and Done off the edge, and a player's list with long credits 234 px. The boards spec holds both at 768, 390 and 320.

## 0.2.5

- Added (decision 0115, amended; VM Website's note on #292): a file going up from the picker says "Connection dropped. Trying again." on its row while something waits to be sent again, its connection dropped or quiet or its answer one that's tried again, then its percent once it moves. The bar only stood still before. The row keeps its height meanwhile, so Cancel and the list under it stay where they were on a phone too (VM Website's measure of #293, the owner's choice). The words go into a status that's on the row from the start, so a screen reader says them (CodeRabbit on #293). media 0.2.10 says when; Music's "Upload a track" goes in one request that isn't tried again, so its row never does.
- Requires the kernel `^0.1.0-dev.11`, whose uploaders take `waiting`: run `mechframe upgrade kernel` first. No migration.

## 0.2.4

- Changed (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): requires the kernel `^0.1.0-dev.1`, the first build with `refs.find(..., pin=True)` (decision 0092), which it calls. `mechframe add` and `mechframe check` now refuse it on an older kernel, which it would have failed on without a word; run `mechframe upgrade kernel` first. Nothing else changes.

## 0.2.3

- Fixed (decision 0092, `dev plans/contracts/refs-delete-race.md`): a player's save pins each thing it places (`kernel.refs.find(..., pin=True)`), so a delete of one under way meanwhile makes the save wait, then find it gone, and a delete asked meanwhile waits for the save, then sees the placement.
- Tests: a save holds what it places until it ends, seen failing first, and failing again with the pin taken out.

## 0.2.2

- VM Website's board check of 0.2.1's Players (`AdminPlayers.dc.html`), with the owner's calls: YouTube's mark and a picture with nothing to show keep their 1 px border inside the box, so the mark is the board's 78 by 44 and a video's row 69 px at 1440, not 71 (F5); covers, posters and the mark take `--mf-radius-sm`, 8 px in both themes, and the mark and an empty picture are filled night where the theme has it (`--mf-color-palette-night`, Vibrant Mindz), the kit's well elsewhere (F6). The boards spec measures each in both themes at 1440 and 390.

## 0.2.1

- The picker's uploads (`dev plans/contracts/video-and-players.md` §2 G, decision 0084): it draws the `refs.upload` entries of the type it adds (decision 0081) for a person holding the entry's permission and `featured.placement.manage`: the button and hint at its top, a row per file with its percent and Cancel, then the thing made added to the list, its words from the entry's `readiness` until that answers null. Files go one at a time, go on after the picker closes, and the page asks before it's left while one is going.
- Kinds on items: `RefIn.kind` and `RefShown.kind`, checked against the player's kinds as a link's is; a row of an item has the kind select where its player has kinds. A save that leaves `kind` out keeps a placement's own.
- Hook 11's `USES` (`refs.py`): where featured places another module's item, one use for each player holding it, whatever its dates, so media shows "Used in" for a video and holds its delete.
- A video type's pictures are 16 by 9.
- VM Website's board check of 0.2.0: the strip's words at 16px (F1); where a player shows, what it takes, a row's line and a named player's facts at the font's own line (F2); the settings' foot right under the Dashboard mark's row (F4). F3 is the kit's, and the board moved to it.
- The picker's "Added" button's name begins with "Added", so what's heard holds what's seen (WCAG 2.5.3).
- Migration `featured_0003`: an item's placement may hold a kind.

## 0.2.0

- Players the site names (VM Website's ask P2; `dev plans/contracts/video-and-players.md` §2 G, decision 0082): a site names its players and where each shows in its `app/site/options.py`, `featured.public.Players` of `Player(key, label, accepts, shows_on, kinds=(), on_dashboard=False)`, featured's `SITE_OPTIONS` (hook 12). Each checks itself as it's made: a bad or repeated key, an empty or repeated `accepts`, a name or place too long, or a bad kind is a `ValueError` at the site's import.
- Players' reads and saves make each named player's missing row (`INSERT ... ON CONFLICT DO NOTHING`), so they exist on a fresh database with no seed, and bring its `accepts`, `kinds` and `shows_on` from the code; its name and Dashboard mark are set when it's made, then stay the owner's. A slot with the same key keeps its list. A row the code stops naming loses `shows_on` and can be removed again. The public read of a named player with no row yet answers it empty and writes nothing.
- While the site names any, `POST /admin/slots` is 409 `featured.site_names_players`, and a named player's `PATCH` of `accepts` or `kinds`, and its `DELETE`, are 409 `featured.site_named`. A site that names none keeps New player.
- `AdminSlot.shows_on` and `AdminSlots.site_names`. Players draws "Shows on [where]." with the home icon above each named tab's intro, and has no New player; a named player's settings have its name and Dashboard mark, with "Shows on" and "Takes" as facts and the board's note, and no key and no Remove (VM Website's `AdminPlayers.dc.html`, "Spotlight settings").
- The Dashboard's setup step isn't done while a named player has no row yet.
- Migration `featured_0002`: `featured_slot.shows_on`.

## 0.1.0

- Built to `dev plans/contracts/featured.md` §2, "featured 0.1.0" (decision 0073): slots an admin makes on Players, each a list in order of other modules' items (through `kernel.refs`, hook 11) or YouTube links (read by `embeds.public.recognise`), with optional dates; live worked out at each read, with no job.
- `GET /api/featured/slots/{key}`, cached a minute, `featured.public.live` and the web's `useFeatured`.
- Players at `/admin/featured`: a tab per player, the strip, the rows with drag and Move up and down, the picker, the dates and Paste links dialogs, a player's settings for admins, and a single save bar that saves every list changed, each in turn, with theirs or mine on a conflict.
- The Dashboard's card for each player marked to show there, the two-day warning and a setup step.
- Requires `embeds ^0.1`. The scaffold's job `announce_boundaries` and its server copy are gone: nothing is announced, and featured has no public pages.
