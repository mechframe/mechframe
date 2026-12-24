# 0117: A song's master goes to the bucket in parts, up to 500 MB

- **Date:** 2026-12-24
- **Status:** Decided; applied with its PR. The owner chose it ("Build it"), as recommended, over a larger number sent as before and over leaving it. The contract is `dev plans/contracts/masters-in-parts.md`. It amends decision 0070's item 2 (60 MB), and ends the video contract's non-goal "Audio straight to the bucket".
- **Context:**
  - The owner, on staging (2026-12-24): "the audio has a 60mb limit and most good WAV files are between 60 and 100mb".
  - A stereo WAV at 24 bits and 48 kHz is 17.3 MB a minute, so 60 MB is under four minutes; at 96 kHz, under two.
  - 60 MB was the kernel's 64 MB for a request through the app (decision 0054), less the form's own bytes. Such an upload has no second try.
  - Decision 0115 gave media and downloads uploads in parts. discography was the last to send a big file through the app.
- **Decision:**
  1. **A master goes by `kernel.uploads`, in parts, up to 500 MB,** the most a video may be: about 30 minutes at 24 bits and 48 kHz, 15 at 96. `POST /admin/uploads` gives the ticket, `POST …/{id}/parts` its links, `DELETE …/{id}` gives it up.
  2. **The three routes that took a file take `{upload_id}`:** a release's `tracks/upload`, `singles` and a track's `audio`. discography has no `BODY_LIMITS` any more.
  3. **What's refused, and when.** Its name and size, before it's sent (413, 415). Its first bytes, once it's in the bucket: 415, the file gone and no track made. Whether it reads to its end, its length and its sample rate, in the job, which reads the file anyway.
  4. **So a broken or over-long song is a track that says why,** not a refusal: failed, with the words on it, and Try again and Replace beside them. A single is kept a draft. Before, the app read the whole file while the person waited.
  5. **A track's title from the file's tags is set by the job,** with the stream file's commit, only while the title is still the one the file's name gave. A single keeps its file's name.
  6. **Music's pages show an upload as Media does,** its bar, percent and Cancel, "Connection dropped. Trying again.", and hold nothing else up: Save and Publish work meanwhile.
- **Alternatives:**
  - **About 120 MB, sent as before.** Not taken: it needs the kernel's 64 MB raised for every module, a drop still loses the whole file, and a 96 kHz song of over three and a half minutes still doesn't fit.
  - **Leaving it at 60 MB,** exporting as FLAC. Not taken: it's a step the person has to know about.
  - **Reading the whole file as the ticket is spent,** to refuse it as before. Rejected: the app would fetch up to 500 MB from the bucket while a request waits.
- **Consequences:**
  - A site's private bucket needs the CORS rule downloads already asks for: PUT from the site's address (decision 0080). A site with discography and no downloads adds it.
  - The job makes a 500 MB master's stream file well inside its 30 minutes: 117 seconds for 30.3 minutes of WAV on the owner's PC (2026-12-24), another program working beside it. It reads the file from disk in blocks, so its memory doesn't grow with the song: the process stayed under 182 MB. It needs the disk for the master and its stream file while it runs, about 560 MB for that one.
  - A client written against the multipart routes stops working: `{upload_id}` replaces the file. Only MechFrame's own web and featured's picker called them.
  - The take-back of a master whose upload didn't commit (0.1.3) goes. `kernel.prune_uploads` deletes every ticket a day after it was made, spent or not, and what its own key still holds, so a file that never became a track's goes with its ticket.
- **See:** `dev plans/contracts/masters-in-parts.md`; `modules/discography/backend/discography/service.py`; `modules/discography/web/sending.ts`; decisions 0054, 0070, 0080, 0081 and 0115.
