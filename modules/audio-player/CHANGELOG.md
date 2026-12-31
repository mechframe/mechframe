# Changelog: audio-player

## 0.1.4

- Fixed: **when a visitor takes back their yes to outside players, SoundCloud's hidden player leaves the page.** It stayed, still loaded, until the page was. A SoundCloud track that's playing stops, and waits at its start for a press of Play, which asks again. A file of the site's own plays on.
- Changed: the hidden player goes too when the page that played it is left, and is made again at the next press of Play. An output may give `close`, which takes what it put on the page away.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.3

- Fixed: when someone else saved the player's settings first, Settings says to choose which values to keep and draws the choice, as every other section does. It said so and drew nothing, so the only way on was to reload.
- Fixed: the playing bars move in every theme. The stylesheet read a motion that Vibrant Mindz doesn't name, so there the bars stood still, and shadows and a corner that some themes leave out. Each has a fallback now: no shadow, 6px, `ease-in-out`.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.2

- The bar's and the dock's artist line, the dock's count, a track's note and the Player section's Loading line are the theme's small size, as the boards draw them. Their `font-size: var(--mf-type-small)` was invalid, since that token is a whole `font`, so they took the page's size (VM Website Dev 22's K12). The Loading line is in the font's own line in the admin, like the admin's hints.
- The Player section spaces its parts 18px apart, as the kernel's form cards do (R3).

## 0.1.1

- The Settings section ("Player" on Settings › Site) spans its card, as the other sections do. Its 640px cap is gone, and the card itself stops at 760px. At 1440, its hint fits on one line, as the board draws it.

## 0.1.0

- The player, built to its approved contract (`dev plans/contracts/audio-player.md`; decision 0071; migration `audio_player_0001`): one audio element and one hidden SoundCloud widget for the app, the queue, one thing playing at a time with `useExclusive` for embeds' YouTube player, and a page move stopping it.
- `PlayButton`, `Waveform` (a Seek slider for what plays), `PlayerBar` (the Spotlight's), `PlayerDock` (the Release board's, with its queue and volume) and `Equalizer`, styled by tokens only.
- SoundCloud in the consent category `media`, its Play the visitor's consent, "on SoundCloud" by its title, and the widget itself when a browser won't start it hidden.
- Plays counted once per listener per item per UTC day, the listener an HMAC under a daily salt deleted the next day, daily totals kept two years (`public.count`, `forget`, `plays`, `add_daily`; the job `audio-player.prune`).
- `GET /api/audio-player/settings`, and the section "Player" on Settings, Site.
- The scaffold's `audio-player.stats.read`, `rollup_plays`, `server_copy.py` and `events.py` went.
