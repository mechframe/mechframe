# Changelog: media

## 0.2.26

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): the library stays.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.2.25

- Fixed: a WebP is taken with Pillow 13.1.0, which MechFrame's pins now name. That release reads an opened WebP's own notes again as it's saved, and this module had just emptied them, so every WebP upload would have failed. The stored file is the same as before.
- A PNG the library had before the upgrade, uploaded again, is kept as a second image: Pillow 13.1.0 writes the same picture in different bytes, and a repeat is found by its bytes. Nothing stored changes.
- **To upgrade:** `mechframe upgrade all`, which takes this and the new pins together. `mechframe upgrade kernel` alone takes the pins and leaves this behind, and every WebP upload fails until it follows. By hand, copy the module's files again over the site's. No migration, and no route changes. It works with Pillow 13.0.0 too.
- Tests: the ones that upload a WebP, seen failing first with Pillow 13.1.0.

## 0.2.24

- Fixed: the picture window every editor opens has **Cancel**, at its end. Escape was the only way out of it, so on a phone it couldn't be left without choosing a picture or reading the page again, which loses what was typed. Whoever is describing a picture goes back to the library first, as before.
- Fixed: a picture still going up when the window is closed is kept in the library and placed nowhere. One the library already had, with its alt text, was placed all the same.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.2.23

- Added: the picture window every editor opens takes a picture dropped on it, pasted, or, on a phone, taken with the camera (the kit's `UploadBox`, decision 0157). It took one by its button alone. One it can't take is named, with why.
- Added for other modules: `IMAGE_KINDS` and `IMAGE_MAX_BYTES` in `public.ts`, what an image may be, in words and in bytes.
- Changed: a video's bar is the kit's `UploadBar`. It never says a percent it hasn't reached: 39.6% is 39%, where it was 40%.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.30` or later, so upgrade the kernel first.

## 0.2.22

- Added, for a module that takes many images at once, such as an album's photos (decision 0151). Its web gets `uploadImage(file)`, `imageTooLarge(file)`, `IMAGE_ACCEPT`, `describeImage(image, { alt, decorative })`, `useImage(id)` and `IMAGE_LIBRARY` from `public.ts`: each file goes up through the library's own upload, and the tab is held while it does. Its backend gets `media.public.use_all(db, image_ids, owner=, label=, link=)`, which is `use` for many images in one statement.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.

## 0.2.21

- Fixed: while the image picker asks "Your alt text isn't saved. Leave it?", its form is away, as it was meant to be. It stayed under the question, which could be scrolled out of sight. The keyboard goes to Keep writing, and back to what it was on after it.
- Added (the owner's pick, 2026-12-30): the video form's YouTube link shows a faint example, `https://youtu.be/…`, while it's empty. It's never saved.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.2.19

- Changed: the image picker's last two pairs of buttons stand as the other modules' dialogs do, at the right with the way back first: Back to the library, then Place it, and in "Your alt text isn't saved", Keep writing, then Leave it. They were at the left, the other way round.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.2.18

- Changed: "Your alt text isn't saved" and, on the Video tab, "Your changes aren't saved" have their buttons as the other modules' dialogs do: at the right, Keep editing first, then Leave it. They were at the left, the other way round.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.2.17

- Fixed: when **Show more** fails, in Media, its Video tab and the image picker, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.2.16

- Fixed: on a site with no storage, the sample content's pictures raised, which undid all of `python -m app.seed`, every module's. They're left out there now, as portfolio's and dishes' are.
- No migration, and no new kernel.

## 0.2.15

- Added: an image that a deleted thing still uses waits with it. While a post is in Trash (the kernel's hook 15, decision 0134), its pictures can't be deleted, so a post brought back has them: the image's "Used in" says "Hello, in Trash" and goes there, and deleting it says to delete the post forever first, or wait its 30 days out. `media.public.names(db, ids)` says images in words, for what changed between two versions of a thing. It requires the kernel `^0.1.0-dev.15`: run `mechframe upgrade kernel` first. No migration.

## 0.2.14

- Fixed: a video with captions and a long file name with no space in it still made its panel, and the page, wider than the window: the Captions row names the file too, and didn't break it (VM Website's UP6). It breaks there now, as in the File row, and Replace and Remove keep their line.
- Fixed: beside those two buttons a captions name had about twelve letters' room in the panel, so one like `my_new_video_final_cut_v2.vtt` was cut in three (VM Website's UP8). A name that can't stand beside the buttons takes a line of its own now, and they go under it; a short one stands beside them, as before.
- Fixed: on a 320px screen in a wide font, a video's Poster row was wider than its panel and took every row under it past the panel's edge: its two buttons couldn't go under the poster. They do now, only where the wider of them can't stand beside it; everywhere else the row is as it was. CI's font found it, through UP6's own test, which now measures in a wide font too.
- Fixed: an image that failed to go up once its page was left said only why, not which file (VM Website's UP7). Its note names it now, as a video's does: "porch.png didn't go up. …" for a new image, and "The new file for door.png didn't go up. …" for a replace, by the image it was for. On its own page the note is as it was.
- No migration, and no new kernel.

## 0.2.13

- Added: closing or reloading the tab while an image or a video is going up gets the browser's own question, on any of the site's pages (the owner, 2026-12-24). A new one goes on when Media is left, as before, and a video that fails then is named in its note. A video already in the bucket isn't asked about, as it's made either way.
- Added: Media asks before a video's replace still going up is left, which stops it: "A file is still going up. If you leave now, it stops", with Stay and Leave anyway. Its two buttons stay where they are until it's answered: once the file is up, only its words change, to "No file is going up" and what leaving would still lose (VM Website's UP5).
- Fixed: a replace still going up was cancelled without a word when another video was opened, when the Images tab was, or when another upload finished and opened its video. Another video asks first now, and the other two leave the replace alone. A title or link typed but not saved is kept over the Images tab too.
- Fixed: alt text typed but not saved was lost without a question when the page was left from the Video tab with a video open. With no video open the question was drawn inside the hidden Images tab: nothing showed, and the page took no click until Escape (VM Website's measure). The page asks one question for both tabs.
- Fixed: "This video's title and link has changes that aren't saved" says "have" (VM Website's V9).
- Fixed: a long file name made the page wider than a narrow phone's screen, as its video was replaced or, with no space in it, in the panel's File row. It breaks there now.

## 0.2.12

- Fixed: a `<video muted>` that the same `useVideo` player swapped for another one muted that one too, though the viewer had touched nothing. A browser tells the page of the mute it was drawn with as it does of a change, so it was kept as theirs (0.2.11; CodeRabbit on #297, seen in Chromium). What the viewer sets is still kept.

## 0.2.11

- Added: a volume control for a site's own video player (the owner, 2026-12-24: the button only muted). `useVideo` gives `volume` (0 to 1, and 0 while it's muted), `setVolume`, `volumeProps` (a bar's words and keys, as `seekProps` has them) and `canSetVolume`. The site draws the bar; one that draws none looks and works as it did.
  - `setVolume(0)` mutes and anything over it unmutes. Unmute brings back how loud it was, and at least 10 %: a bar dragged to nothing passes its quietest steps on the way.
  - `canSetVolume` is false on an iPhone, where Safari leaves how loud a video is to the phone's own buttons, and for a moment after the first render everywhere: draw no bar then. Mute works there.
  - How loud it was, and whether it was muted, is kept for the next `<video>` the same player draws. Until now a new one started unmuted, at full.
- No migration, and no new kernel.

## 0.2.10

- Added (decision 0115, amended): "Upload a video" in another module's picker (`refs.upload`) tells the picker when something waits to be sent again, its connection dropped or quiet or its answer one that's tried again, so its row can say so, as Media's own does. featured 0.2.5 does. An older picker doesn't ask, and nothing changes there.
- Fixed: Media's own row puts "Connection dropped. Trying again." into a status that's there from the start. The status came with its words in it, which some screen readers don't say (CodeRabbit on #293). It looks the same.
- Requires the kernel `^0.1.0-dev.11`, whose `RefUploader` has `waiting` (cubic on #293): run `mechframe upgrade kernel` first. No migration.

## 0.2.9

- Changed (decision 0115, `dev plans/contracts/uploads-in-parts.md`): a video over 16 MB goes to the bucket in parts, three at once, by the kernel's `sendFile`. A part that drops or goes quiet is sent again, and the row says "Connection dropped. Trying again." meanwhile. Until now the whole file went in one PUT, so a line that dropped lost it all, and the bar could sit at 100% with the file not there.
  - A finish that fails once the file is in place leaves it there for the next try, and the ticket's cancel or the kernel's prune takes it. Until now media deleted it, which for a file in parts was its only copy (CodeRabbit on #292).
  - Routes: `POST /admin/videos/uploads/{upload_id}/parts` and `POST /admin/videos/{id}/uploads/{upload_id}/parts`, `{numbers}` → `{links: [{number, url}]}`, each under its ticket's own permission: a new video's route is 404 `kernel.upload_not_found` for a replace's ticket. A ticket has `parts` (`{size, count}`, or null for one PUT), and its `url` is null for a file in parts.
  - Fixed: `POST /admin/videos` makes no video from a replace's ticket (404 `kernel.upload_not_found`). It answered 500 while the video was there, and once it was deleted made it again, for `media.video.upload` alone. A replace's file is now named `replace-<uuid>` under the video's id, so its ticket is known as one with its video gone (CodeRabbit and cubic on #292).
  - `uploadVideo` and `replaceVideo` take a last, optional `waiting`, and tell `finishing` true or false: false when parts the library never got are sent again, so the row has its Cancel back meanwhile. `putFile` is gone from `components/videos.ts`.
- Requires the kernel `^0.1.0-dev.10`: run `mechframe upgrade kernel` and its migration first. The bucket's CORS policy stays as it is.

## 0.2.8

- Changed: a screen reader hears "Replace captions" and "Remove captions" on a video's captions. Their names were "Replace" and "Remove", and "Replace" was also the name of the button that replaces the video's file in the same panel. The words on them stay short, so the row fits.
- Changed: an image's and a video's "Added" day is in US order, "Nov 18, 2026", whatever order the reader's browser writes dates in (decision 0107; the owner's pick).

## 0.2.7

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): uploaders' names are read through the kernel's public `kernel.people`, not the kernel's own account table, so the kernel may change them without breaking this module. Which video a cancelled replacement was for is asked through `kernel.uploads.key_of`, not read from the kernel's upload tickets. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.2.6

- Changed (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): requires the kernel `^0.1.0-dev.1`, the first build with `refs.uses(..., deleting=True)` (decision 0092), which it calls. `mechframe add` and `mechframe check` now refuse it on an older kernel, which it would have failed on without a word; run `mechframe upgrade kernel` first. Nothing else changes.

## 0.2.5

- Fixed (decision 0092, `dev plans/contracts/refs-delete-race.md`): a video's delete reads its uses with `kernel.refs.uses(..., deleting=True)`, after locking its row, so a player saving it meanwhile waits, then finds it gone, and a save already under way is waited for and its placement seen. A video can no longer be deleted as a player places it, against featured 0.2.3 or later, which pins what a player places: a site on an older featured upgrades it too, or the race stays, as the new Known limit says (CodeRabbit on #240).
- Tests: a delete holds off a save placing the video until it ends, seen failing first, and failing again with the lock taken out.

## 0.2.4

- **Replace for a video** (VM Website's ask V1, `dev plans/contracts/video-replace.md`): the open video's panel has Replace between Copy link and Delete, for `media.video.manage`. The new file gets an upload's checks in the browser (MP4 or WebM, 500 MB, H.264 and AAC, that it plays, its first frame) and goes straight to the bucket under the video's own id; its row ("Replacing video-4.webm", the bar, Cancel until the file is in the bucket) holds the preview's place while the panel's buttons wait. The id, title, poster, captions and YouTube link stay, so every page that places it plays the new file; a title or link typed and not saved stays and saves on the new version.
  - Routes: `POST /admin/videos/{id}/uploads` and `DELETE /admin/videos/{id}/uploads/{upload_id}` (the ticket, and its cancel, under the video's id), `PUT /admin/videos/{id}/file` (the new file, 422 `kernel.upload_mismatch` for a ticket begun for another video or for a new one, its landed file deleted). All three take `media.video.manage`; the replace has its own cancel route, so an upload's cancel keeps the access it had.
  - The old file and its frame go to a new job, `media.delete_files`, a day after the replace, so a page already open plays the old file to its end. The new first frame takes the next of `media_file_version_seq`. Audit `media.video.replaced`. No table, column or migration.
  - `replaceVideo(id, file, sent, signal, finishing?)` in `components/videos.ts`, sharing `uploadVideo`'s checks and its PUT to the bucket.
- **V6:** a tile's length chip mixes the theme's well at 86%, not the canvas, as the board's does.

## 0.2.3

- The admin drawn to VM Website's AdminMedia board (its asks V2 to V5, measured on the Video tab and the image panel):
  - **V2:** a video's preview is 14px above the Title, not 16: the poster `<img>` carried the image preview's 2px margin inside the stage, on top of the stage's own 2px and the panel's 12px.
  - **V3:** the Title and YouTube link words sit 1px higher in their fields (the video form's one-line fields take 8px above the line and 10px below, not 9 and 9; the box stays 40px).
  - **V4:** the page's lead reads "Every image and video the site uses. Upload once, use it anywhere."
  - **V5:** Only decoration is the board's plain row (no rule above it, no 12px above and below) in an image's panel and in the picker, which share the form.
- The e2e spec measures each: the preview's gap and the fields' padding on an uploaded video's panel, and the lead and the row on the image panel.
- Not done here: V1, Replace for a video, a new route that waited for a contract (0.2.4).

## 0.2.2

- The Video tab's tiles are named by the words they show, in their order: "3:12 file.webm No captions, Title" (the length, the file, the pill, then the title), where the name was "file.webm: Title, 3:12, no captions". A name has to hold its visible words (WCAG 2.5.3), which axe's `label-content-name-mismatch` found in a browser once the e2e server had a bucket to upload a video to; the Vitest suite couldn't see it. The tile's own text now has the space between the length and the file's name that the name has. No other change.

## 0.2.1

- The player (`dev plans/contracts/video-and-players.md` §2 E): `useVideo(video, {onPlay?})` in `public.ts`, the logic of an uploaded video for the site to draw its own player around, with no look of its own. It gives the callback refs `videoRef` and `stageRef`, the `<video>`'s `props` (`src`, `poster`, `preload="metadata"`, `playsInline`, `crossOrigin="anonymous"` and a hidden captions `<track>`), its `state` (`idle`, `loading`, `playing`, `paused`, `ended`, `failed`), `toggle`, `pause`, `position_ms`, `duration_ms`, `seek` and `seekProps` (audio-player's slider words and keys, copied so media requires neither it nor embeds' player), `captions`, `captionsOn`, `toggleCaptions`, `cue` (the caption showing, its tags removed), `muted`, `toggleMute`, `fullScreen` and `toggleFullScreen` (an iPhone's own full screen for the video alone). `onPlay` is called at each start, so the site's `useExclusive(() => controls.pause())` gives it audio-player's turns. A video taken away (`null`) while the `<video>` stays is paused and its file let go, and the element's last events change nothing; in a full screen of the video alone (no `stageRef`, or an iPhone's) the browser draws the captions, as the site's own cue isn't there to be seen (CodeRabbit on #196). No route, table or migration changes.

## 0.2.0

- Videos (decision 0083, `dev plans/contracts/video-and-players.md` §2 D, VM Website's ask C): Media's Video tab, an MP4 or WebM of up to 500 MB sent from the browser straight to the public bucket through the kernel's tickets (decision 0080), with its progress and Cancel. Before a byte is sent the browser checks an MP4's codecs (H.264 and AAC), measures the file in a `<video>` and draws its first frame, which is kept as the video's own WebP poster. A title, a poster from Images, WebVTT captions and an optional YouTube link; a delete held while another module places it (hook 11's `USES`, decision 0081). The table `media_video` (`media_0002`), the permissions `media.video.upload` and `media.video.manage`, hook 11's `media.video`, the web's "Upload a video" in `refs.upload`, and `useVideos` in `public.ts`. Requires `embeds ^0.1`.

## 0.1.4

- `public.store(db, data, *, filename, alt, by)`: another module's own image, such as blog's generated cover, taken as an upload is and stored with its alt text. The same bytes again answer the image already kept (decision 0065). `public.storage_on()` says whether it can store now, so blog's Draw a cover shows only while a cover could be kept.

## 0.1.3

- Round 3 against the board (canvas version 82, VM Website Dev 10's check): the alt text box draws no resize handle, as the board's draws none; it keeps its 64px least height and two rows. The alert above the library takes the kit's, its "what" now 16px (decision 0042, amended).

## 0.1.2

- Round 2 against the board (canvas version 82, VM Website Dev 09's check): the search row spans the page, so the panel starts level with the grid; a tile's corner is `radius.md` (12px) and its "No alt text" pill spans the tile in 12px words; the alt text a 64px box; the hint under it in weight 400; "Only decoration" in 16px weight 400; "Used in"'s links in `color.info`; the panel's labels and facts in the boards' normal line height, with the kit's (decision 0042, amended).

## 0.1.1

- The admin page drawn to its board (canvas version 82): each image a card with its file name and the "No alt text" pill under the picture, the panel a 320px column with no title, the alt text a three-line box with its hint under it, the facts right-aligned, and the kit's search box (`dev plans/contracts/media.md`, changes after approval).

## 0.1.0

- First version: the library, its upload rules from VybeSite, the admin page, `ImagePicker` and `Picture` (`dev plans/contracts/media.md`, approved 2026-11-21).
