# Changelog: discography

## 0.1.14

- Changed: linking a credited name to a member is done in the kit's window (`ItemPicker`, decision 0155), with a Choose button on each member. They had round radio buttons and a Link button at the foot.
- Changed: a song's bar is the kit's `UploadBar` (decision 0157). It looks as it did, and never says a percent it hasn't reached: 39.6% is 39%, where it was 40%.
- Changed: when a release goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.13

- Fixed: with the question about someone else's save open, typing their words into a release or a track and pressing Save said "Saved." and left the question open. It closes.
- Fixed: when **More tracks, Older releases or a member picker's Load more** fails, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.12

- Added: **History** in the album editor and in a track's panel (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version, which can itself be undone. A track's words are its own, so its versions are too; a release's hold its tracks' order. Bringing one back never adds a track or takes one off: tracks added since go last. An uploaded file, a release day and whether it's live are in no version. What can't come (an address another took, or that leads to another now, a cover or a role deleted since, a track taken off) leaves the release or the track as it is now there, named in the note.
- Changed: a deleted release goes to **Trash** for 30 days with its tracks, and a deleted track by itself, and their delete dialogs say so. The note after it has Undo. A release restored is a draft with its tracks, their files, their plays, the addresses that led to it and its names' links to members. A track has no draft of its own: it goes back on its release where it was, so on a live one it's on the site at once. One whose release is in the trash too waits for that to be restored first.
- Changed: a deleted release's covers stay "Used in" it, and its files stay in the bucket and its plays in audio-player, until it's gone for good. `discography.release.deleted` and `discography.track.deleted` go out then, not at the delete. An upload replaced, or removed from its track, is still gone at once.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of discography's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.11

- Added: closing or reloading the tab while a song is going up gets the browser's own question, on any of the site's pages (the owner, 2026-12-24). An album's songs and a track's new file went on when their page was left, and still do, the songs after the one on its way too; the album's hint says "Keep this tab open until they're up". A song whose track is being made isn't asked about, as it's made either way.
- Fixed: an album's song that failed once its page was left was never told: the reason went to the page's own list. A note names it and its release now, and the one for songs that are up names the release there too.
- Fixed: a track's panel opened again while its new file was still going up kept the old file, and its next save met a conflict. It takes the new one in beside what's typed.

## 0.1.10

- A live release says its `id`, on its card (`GET /releases`) and its page (`GET /releases/{slug}`), as its tracks do, so a site's release page can ask another module what is about it: shop's `useProducts({ about: "discography.release:<id>" })` (VM Website's SP15). No migration.

## 0.1.9

- A song's file may be 500 MB, up from 60, and goes straight to the private bucket, one over 16 MB in parts (decision 0117, `dev plans/contracts/masters-in-parts.md`, approved 2026-12-24; the owner, on staging). A part that drops is sent again. Migration `discography_0004` keeps what a file's name called its new track (`file_named`), for the tags' title below.
- **Changed:** `POST /admin/releases/{id}/tracks/upload`, `POST /admin/singles` and `PUT /admin/tracks/{id}/audio` take `{upload_id}` in place of a multipart file. New, all for `discography.release.manage`: `POST /admin/uploads` (`{filename, size}`, a ticket), `POST /admin/uploads/{id}/parts` and `DELETE /admin/uploads/{id}`. discography lists no `BODY_LIMITS` now.
- **Changed:** a song over an hour, at a rate MP3 can't hold, or that breaks off is a failed track with the reason on it, a single kept as a draft; it was refused before a track was made. A file that isn't audio at all still makes none (415).
- A track's title from the file's tags comes with its stream file, by Try again too, unless someone changed it meanwhile. A replaced file's tags name nothing, and a single keeps its file's name, as before.
- Music's album editor and Tracks show each upload's bar, percent and Cancel, and "Connection dropped. Trying again."; Save and Publish work meanwhile, and a new order saved just as a song joins the release keeps it, the song last. Files for a release go one after another, each cancelled alone or all at once, save one whose track is already being made. On Tracks a new file goes on while another track is picked.
- An upload's row keeps its height while it finishes, and stays until its track is in the list, so nothing under it jumps between two songs. The keyboard's place goes from a Cancel to the next song's, then back to the button that starts an upload (VM Website's UP1 and UP2).
- Fixed: the note that a track can't play says its upload failed, and why, where it said the track had no audio file or link: over the album and over Tracks. The dashboard's says its upload failed, beside the item that says why (VM Website's UP3).
- "Upload a track" on Players says when its connection drops too (`RefUploader`'s `waiting`).
- Requires the kernel `^0.1.0-dev.11`: run `mechframe upgrade kernel` first. The private bucket's CORS policy must allow PUT from the site's address, as downloads needs.

## 0.1.8

- "Link it" (`dev plans/contracts/discography-link-it.md`, approved 2026-12-01): a credited name links to one of the site's members, item references' `roster.profile` (hook 11), so discography still doesn't require `roster`. No migration: `discography_person`'s `member` profile and `roster_profile_id` have been there since `discography_0001`.
- While the member is shown, each credit to the name on a release's or a track's page, and in their server copy, links to the member's page. The public reads' credits gain `path` (null otherwise), so `public.release` and `public.track` answer it too. A site's own Release and Track views link the name where it's set.
- The Credits board, while the site has members: the note's "Link it" opens its name at a member search (hidden members included, a page at a time), "A member's profile" can be picked in any name's editor, and a linked name says its member and why there's no link (hidden, gone, or the members off). Today's disabled menu goes.
- `GET /api/discography/admin/members?q=&cursor=` is new. `GET /admin/people` gains `members_on` and each name's `member`. `PATCH /admin/people/{id}` takes `member_id`, with 422 `discography.member_not_found` and `discography.members_off`; a `profile` and a `member_id` together are refused.
- A listener, `discography.forget_member`, on `roster.profile.deleted`: the member's names go back to unlinked.
- `discography.public.link_member(db, name, member_id)` for a site's seed: it links only a name still unlinked.

## 0.1.7

- Requires media `>=0.1 <0.3`, so a site takes media 0.2.0's videos with it; it uses nothing of media's that changed (decision 0083).

## 0.1.6

- A single from a file (`dev plans/contracts/video-and-players.md` §2 F, approved 2026-11-29; VM Website's ask P1; migration `discography_0003`): `POST /api/discography/admin/singles` (`discography.release.manage`, multipart `file`, `BODY_LIMITS` 64 MB) answers 201 `FullTrack`, a draft release of kind `single` and its one track, both named after the file without its extension, whatever its tags say. The file is judged and stored as `POST …/tracks/upload` does it, with the same refusals (413, 415, 422, 503), and a file refused leaves no release.
- "Live when ready": the release's new `publish_when_ready` is set on such a single. When `discography.process_track` commits the stream file, a release with it set is published in the same transaction (`kernel.content.published`, then discography's own announcement) and the flag cleared. A stream file that fails leaves the single a draft, its track failed and flagged as any failed upload is; Try again puts it live once the file is made. Whoever publishes, schedules or unpublishes it first clears the flag, so the job leaves it as they left it.
- A title is read from the file's whole name, before the name kept for its master is cut to 150 characters, so an earlier dot in a long name isn't taken for its extension: a single's, and an upload's with no title in its tags (CodeRabbit on #187).
- `FullTrack` gains `release_status` and `publish_when_ready`, so "Upload a track"'s readiness promises the site only while the job will publish the single or it's live, and calls it a draft only while it is one (CodeRabbit on #187).
- The job's finish now holds the release before the track, as a reorder, a save and a delete do, so publishing can't deadlock with them.
- The web: `refs.upload` (hook 11, decision 0081) gets "Upload a track" ("WAV, AIFF, FLAC, Ogg or MP3, up to 60 MB each. Each one goes into Music as a single, named after its file.", into "Music", several at once), for `discography.release.manage`. Its uploader, `web/singles.ts`, sends each file by XMLHttpRequest, the one way a browser tells a body's progress, refusing one over 60 MB before it's sent; its `readiness` reads `GET /admin/tracks/{id}`: "A new single in Music. Making the stream file 64%: it's on the site once that's done.", "A new single in Music, kept as a draft." with the failure's words, then null once the stream file is made. featured 0.2.1's picker draws it.

## 0.1.5

- Bandcamp's own player (`dev plans/contracts/bandcamp-player.md`, approved 2026-11-28; decision 0075; migration `discography_0002`): a track's and an album's "Bandcamp player" field takes Bandcamp's embed code, read on the server through embeds 0.1.2's `from_bandcamp_code` and kept as the page's link with the player's id in its fragment. It takes that link again too, as the field shows it; anything else is 422 `discography.not_bandcamp` on the field.
- A play sent for a track in Bandcamp's own player isn't counted: its frame says nothing back (cubic on #174).
- A track with no upload or SoundCloud link plays in its own Bandcamp player, else its album's, and counts as playing everywhere: `plays_from` is `"bandcamp"` and takes the release, and every read with `soundcloud_url` carries `bandcamp_url` beside it (`TrackLine`, so the release, track and by-id reads; `public.Card`; the admin's `TrackAudio` and `FullRelease`).
- `playerItem` is null for such a track and `playerQueue` leaves it out (§8, 1); `bandcampPlayer(track)` and `SOURCE` are in `public.ts`. A site's code that maps tracks to items now has to say what a Bandcamp track does.
- The Release and Track pages draw its Listen, then embeds' `EmbedFrame`, taking turns with audio-player through `useExclusive` (§8, 2). Tracks' list says "Bandcamp", and the admin's notes name Bandcamp's player, in the boards' words.

## 0.1.4

- Tracks' panel's "Open the release" is the kit's `QuietLink` (#165; VM Website's K11): the info colour at the small size, underlined only when hovered, at least 24 px each way beside the panel's buttons.
- The end-to-end spec is three tests run in order for each theme, the editor's release, the Tracks and Credits boards, and the visitor's pages, so each ends within its 30 seconds at the end of a full run. One test took 34 to 35 seconds there once 0.1.3 checked axe at each width. The Tracks and Credits boards are now checked in the theme, as a page loaded afresh starts in the default one.

## 0.1.3

- Tracks' and Credits' tables name each row by its track or person, through the kit's `rowHeader` (#158; VM Website's K6): the name is the row's header, at 600, and the track that's open is 700, as the Tracks board draws it.
- VM Website's board check of 0.1.2 (P1 to P6): a `<p>` laid out as a row keeps no margins, so the Publish card's status line and the panel's Audio line sit where the boards put them (P1); the Music settings' switches are the kit's switch rows, touching (P2); a credit's row stacks wherever it's narrow, its role on a line of its own and its name the row's width beside its remove button, on a phone and always in Tracks' panel (P3); the panel's Save and Discard are small (P4); P5 and P6 are the row names above.
- #145's review items left for later (CodeRabbit), each with a test seen failing first, or against a mutant where the code was right:
  - a master whose upload or replace doesn't commit is deleted from the private bucket in the background once the transaction ends, unless a track names it then: a rollback, a savepoint rolled back inside a commit, and a put that stored the file and then failed all count. A commit that raised keeps it, as the server may still have taken it, its reply lost. It's best effort;
  - a reindex reads a page's tracks, credits and lyrics setting once, not once a release (`service.documents`);
  - credit, streaming-link and role rows keep their own keys as the rows before them go, and a removal puts the focus in the row that took its place, or on Add (`web/rows.ts`);
  - discography's downgrade alone, with the shared tables kept, takes its search documents, covers' uses and grants, and leaves blog's;
  - a master replaced after its job has read it never takes that job's result.

## 0.1.2

- `refs.py` (hook 11, decision 0072; `dev plans/contracts/featured.md` §2, "discography 0.1.2"): `discography.release` ("Albums") and `discography.track` ("Tracks"), drafts too, each `live` while the site plays it, with its line and its release's cover; picked by title, newest edit first, a page at a time. featured's players can hold them now.
- Reads by id for a homepage: `GET /api/discography/releases?ids=` and `GET /api/discography/tracks?ids=` (50 at most, the live ones in the order given), with `useReleases({ ids })` and `useTracks(ids)` in `@/modules/discography/public`; an empty `ids` is an empty answer, with no request (Codex on #159).
- The admin drawn nearer its boards (VM Website's parity ask, its boards' items D1 to D4, K2, K3, K6 and K8): the Credits and When groups labelled as fields are, with no outline (D1); a credit's role as wide as its words (D2); 20 px under a page's note (D3); a release's track rows and covers whole at 390 (D4); a track that can't play is a red note everywhere and Credits' note amber (K2); a track that plays is "Live" and "Tracklist to come" amber (K3); Tracks' and Credits' tables in a card (K6); Tracks' panel 340 px and Credits' Roles 280 px (K8).

## 0.1.1

- Plays through `audio-player`, which it now requires (`dev plans/contracts/audio-player.md` §2, "discography 0.1.1"; decision 0071): the Release page's Play album and each row's play, the three bars by the row that plays and the Player docked after the footer; the Track page's bar with its waveform. If the modules read says `audio-player` is off, both pages keep the browser's own player.
- `POST /api/discography/tracks/{id}/plays` (public, 60 an hour from one address) counts a live track that plays through `audio_player.public.count`, and answers 204 whether it counted or not. A tracklist's lines carry each track's `id`.
- The Dashboard's "Plays this week" (`admin.dashboard.widget`, for `discography.release.manage`), from `GET /admin/plays`: the last seven days' plays, the change on the seven before, and the track that leads.
- Deleting a track or a release forgets its plays in the same transaction. The seed gives each track it makes two weeks of daily plays, ending on the day it's run.
- `web/public.ts` gains `playerItem(track, release)` and `playerQueue(release)`.

## 0.1.0

- The music library, built to its approved contract (`dev plans/contracts/discography.md`; decision 0070; migration `discography_0001`): releases with a kind (album, EP, single), their tracks in order, credits as rows of a role and a name, streaming links from nine platforms, and front and back covers from media.
- Uploads judged by their bytes with `soundfile`; the job `discography.process_track` makes each master a constant-bitrate MP3 under an unguessable key, with its length and 1,000 peaks. A SoundCloud track or playlist plays where there's no finished stream file (an upload still being made, or one that failed, plays from the link, and a replaced upload's old stream plays until the new one is ready); a track with neither is hidden from the site and flagged in the admin.
- A release holds 100 tracks at most, as many as a save orders. Search follows the lyrics setting when it's saved. A job's last try that fails says so on the track, and a stream file it couldn't save is deleted again.
- The admin's Albums (with the Music settings), the album editor, Tracks and Credits boards; the site's `/music`, `/music/:release` and `/music/:release/:track`, an upload in the browser's own player and a SoundCloud track as a link; the server copy with `MusicAlbum`, `MusicRecording` and `ItemList` JSON-LD.
- `public.py` (`track_cards`, `release_cards`, `releases`, `release`, `track`, `path`) and `web/public.ts` for `audio-player`, `featured` and a site's own pages.
- Hooks: lifecycle, search, seed, server copy and dashboard.
