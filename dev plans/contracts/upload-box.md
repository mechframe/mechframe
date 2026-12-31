---
feature: upload-box, the kit's one place to put files in, and one bar for how far they've got
status: built on its recommended answers (§5), each easy to change; waiting for the owner's yes to merge
approved: the part, by the owner, 2026-12-30 (rated Must); the calls in §5 are this contract's own
plan: `docs/plans/module-roadmap.md`, Kit
pr: with item-picker, sort-list and date-picker, a commit each: a later one can be left out without the ones before it; decision 0157; SPEC 1.25; kernel 0.1.0-dev.30
---

# Contract: `upload-box`

## 1. Goal

A photo is on a phone, a screenshot is on the clipboard, a folder of pictures is open beside the browser. Most of the admin took a file in one way only, a button, and said how far it had got in four bars built four times. One box takes files every way there is, says what it left out and why, and one bar says how far each has got.

It sends nothing. The kernel's `sendFile` (decision 0115) already goes on by itself when a connection drops; the bar says that it does.

## 2. Interfaces

Both from `@/kernel`.

`<UploadBox label onFiles>`:

| Prop | What it's for |
|---|---|
| `label` | its button: "Upload photos" |
| `kinds`, `accept` | what it takes, in words ("PNG, JPEG or WebP") and for the browser |
| `maxBytes` | the most one file may be |
| `multiple` | more than one at a time |
| `onFiles` | the files it took, never none |
| `disabled` | nothing goes in now |
| `hint`, `variant`, `beside`, `startRef` | more words, the button's look, more buttons beside it, and the button itself for a page that gives the focus back |
| children | what's under it: the files on their way |

`<UploadBar doing bytes sent waiting finishing words>`: `doing` is what a screen reader calls it ("Uploading harbour.wav"); `sent` and `waiting` are what `sendFile` tells; `words` adds to "42% of 118 MB".

`fileSize(bytes)` says "48 MB" for both.

## 3. What it does

- **Four ways in:** chosen; dropped on the box; pasted, from anywhere on the page but a text box; and on a phone or tablet, for a box that takes pictures, **Take a photo**, which opens the camera.
- **It says what it left out, by name:** another kind of file, one that's too big, a folder, a second one where it takes one. The rest go in. Past three it counts them.
- **A file dropped beside the box does nothing.** A browser would open it in place of the page, and what was typed there would be gone.
- **With two boxes on a page,** a paste goes to the one the focus is in, and to neither without it.
- **The bar** never says 100% before the last byte is in. "Connection dropped. Trying again." takes the percent's place without moving what's under it, and is read out.
- **On a phone** its buttons are 44px, and it doesn't speak of dropping or pasting.

## 4. What moved to it

| Module | What | What changes |
|---|---|---|
| media | the picture window every editor opens | the box: drop, paste, and a phone's camera |
| galleries | an album's Upload photos | the box; its own drop area is gone |
| downloads | Add a file | the box, and a bar for a line of words |
| media, discography, featured, licensing | a video's, a song's and a beat's file on its way | the bar; their looks stay, but licensing's file name stands over its bar |

Not moved: the one-button uploads on Media's page, Music's and Players', whose boards draw a button and a line of words. Nothing on the server changes.

**Say what a change touches:** media, galleries, downloads and licensing have a look entry in `updates.json`.

## 5. The calls, and why

1. **The box doesn't send.** Each module has its own route, its own finish and its own words when it's refused.
2. **A kind is checked by what the browser says, and by the file's ending.** One the browser can't name goes on to the server, which reads the bytes and is the one that decides.
3. **"Take a photo" only where a finger is the main way of pointing.** Android's own chooser no longer offers the camera for pictures; a computer has no use for it.
4. **No list of files in the kit.** What a file becomes, a track, a row, a photo in an album, is the page's.

## 6. Tests

`UploadBox.test.tsx`; `parts.spec.ts` on the kit's page: axe in every theme at 1440 and 390, a file chosen, dropped and pasted, one dropped beside the box, the camera on a phone, 44px there; and each moved module's own tests.
