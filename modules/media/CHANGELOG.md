# Changelog: media

## 0.2.3

- The admin drawn to VM Website's AdminMedia board (its asks V2 to V5, measured on the Video tab and the image panel):
  - **V2:** a video's preview is 14px above the Title, not 16: the poster `<img>` carried the image preview's 2px margin inside the stage, on top of the stage's own 2px and the panel's 12px.
  - **V3:** the Title and YouTube link words sit 1px higher in their fields (the video form's one-line fields take 8px above the line and 10px below, not 9 and 9; the box stays 40px).
  - **V4:** the page's lead reads "Every image and video the site uses. Upload once, use it anywhere."
  - **V5:** Only decoration is the board's plain row (no rule above it, no 12px above and below) in an image's panel and in the picker, which share the form.
- The e2e spec measures each: the preview's gap and the fields' padding on an uploaded video's panel, and the lead and the row on the image panel.
- Not done here: V1, Replace for a video, a new route that waits for a contract.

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
