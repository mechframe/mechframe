# 0081: Hook 11 gains uses and uploads, so a module that points can say where, and make a thing from a file

- **Date:** 2026-11-29
- **Status:** Decided. The owner approved `dev plans/contracts/video-and-players.md` on 2026-11-29 as recommended ("Approve as recommended", its seven answers), whose second and third answers are this one. It extends decision 0072. Applied with its own PR, before media 0.2.0 (decision 0083) and featured 0.2.0 (decision 0084) fill it. **Amended by decision 0115 (2026-12-23):** an uploader's `upload` takes a last, optional `waiting`.
- **Context:**
  - VM Website's ask C has Media list where each video is used and hold its delete while it is; featured's Players places media's videos, and featured doesn't require media (decision 0072). media's own `media_use` rows are written by modules that require media.
  - P1 and C put "Upload a track" and "Upload a video" at the top of featured's picker. Each file must go through its own module's checks: a track's master through discography's (60 MB through the app), a video straight to the bucket through media's (decision 0080). featured knows neither.
- **Decision:**
  1. **Uses, on the server.** A module that points at other modules' things MAY give `USES` in its `refs.py`, each a `refs.Pointer` answering `async def uses(self, db, type, ids) -> dict[uuid.UUID, list[refs.Use]]`, `Use(label, link)`: where each thing of `type` among `ids` is placed, a link on the admin. `await kernel.refs.uses(db, type, ids)` asks the pointers of the modules that are on and merges their answers; a pointer's error is the caller's, so a delete it guards fails rather than lose a use. A module that points at nothing gives none.
  2. **Uploads, in the web.** A new slot, `refs.upload`, read with `useSlot`, never a `SlotOutlet`: an entry offers to make a thing of its `type` from a file, with the picker's words (`label`, `hint`, `into`), the file input's `accept` and `multiple`, the `permission` it needs, and `lazy`, which loads a `RefUploader`: `upload(file, sent, signal, waiting?)` sends one file through the module's own routes and answers `{id, title}`, `waiting` told true while something waits to be sent again (decision 0115); `readiness(id, signal)`, if given, answers how far the thing is from ready, null once it is. The module that points draws the entries of the type it adds.
  3. **No new kernel route or table:** the module that points answers through its own routes, and each upload goes to the module that makes the thing.
- **Alternatives:**
  - `refs.Source.make(db, file)` on the server, with every file through a route of the module that points. Rejected (§8, 2): a 500 MB video would pass through the app, which decision 0080 avoids, and featured would hold every module's limits and errors.
  - No uses: a deleted video shows "Removed" on Players, as a deleted track does now. Rejected (§8, 3): the board holds a video's delete while it's placed.
  - Every module that points requires the modules it points at, to call their `public.use`. Rejected: the reason for hook 11.
- **Consequences:**
  - SPEC 6's refs row gains `Pointer`, `Use` and `uses`; SPEC 7 `refs.py`'s `USES` and the hooks index's row; SPEC 8 the slot `refs.upload`.
  - `InstalledModule.pointers`, found from `refs.py` as `REFS` is; `module-contract-lint` gains a line, and the owner's account copy needs the same edit (`docs/SKILL-BACKLOG.md`).
  - featured 0.2.0 is the first pointer; media 0.2.0 the first to read `uses`; discography 0.1.6 and media 0.2.0 the first uploaders.
- **See:** `dev plans/contracts/video-and-players.md` §2 B and §8, 2 and 3; decisions 0072, 0080, 0083 and 0084.
