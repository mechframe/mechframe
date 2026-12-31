# 0121: episodes, a page for each video, and nothing from YouTube until Play

- **Date:** 2026-12-29
- **Status:** Decided. The owner asked for the module on 2026-12-29; it's built on the contract's recommended answers (`dev plans/contracts/episodes.md` §8), and merged on the owner's yes the same day (#325). Applied with embeds 0.1.3 and episodes 0.1.0.
- **Context:**
  - A site that puts out videos wants a page for each, with an address to share, words a search engine reads and a link to what the video is about. `featured` keeps one player's list with no pages, `portfolio` shows a video as a credited piece of work, and `media` holds the site's own files.
  - embeds' facade is drawn only until a visitor has once allowed YouTube on the site; after that each player loads with its page. An episode has to wait for Play every time.
  - What a video is about lives in another module, one a site may not have.
- **Decision:**
  1. **A module of its own, YouTube only.** An episode has a title, an address, a day, a summary, an optional picture and one optional thing it's about; the kernel's lifecycle, one permission (`episodes.episode.manage`).
  2. **`Embed` takes `facade="always"` and `poster`** (embeds 0.1.3): the facade waits for a press on every page, whatever was granted before and whatever `CONSENT_MODE` says, with the site's own picture behind its words. A page that gives neither is unchanged.
  3. **The thing is an item reference** (`{type, id}`, hook 11), so episodes requires no module that shows things, and works with none. The site's code may name the types (hook 12, `Options(about=)`). It's a link, not a use: deleting the thing drops the link and keeps the episode, and the admin says why nothing shows.
  4. **The public answer names the thing only while its own module shows it.** The admin's says `live`, `hidden` or `gone`.
  5. **The module draws plain pages** at `/episodes` and `/episodes/:slug`, and a site that wants its own look draws the same addresses on the module's public reads.
  6. **With no picture, the JSON-LD's `thumbnailUrl` is YouTube's.** Google requires one of a `VideoObject`; only a machine reads it, and no page draws it.
- **Alternatives:**
  - **`featured` with a page per item.** Rejected: its items are a player's queue, edited as one list and saved at once.
  - **`requires` dishes, and a `dish_id`.** Rejected: a site with no dishes couldn't take the module, and a second thing would need a second column.
  - **Several things per episode.** Not now: it needs a list and an order, and one covers a video per dish.
  - **YouTube's thumbnail on the page.** Rejected: it asks YouTube for something before Play.
  - **Reading the title and date from YouTube.** Not now: it asks Google from the server, and can come later as `featured` does it.
- **Consequences:**
  - A site's page about a thing lists its episodes with one hook, and the episode links back.
  - Comments and reactions can follow later through the slots they have.
- **See:** `modules/episodes/MODULE.md`; `modules/embeds/web/Embed.tsx`; decisions 0055, 0072 and 0082.
