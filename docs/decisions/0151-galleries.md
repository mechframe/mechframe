# 0151: `galleries`, photo albums on the media library, whose photos save apart from their words

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner rated the module a must (2026-12-29) and asked for it next (2026-12-30). The calls below are the contract's own (`dev plans/contracts/galleries.md` §8).
- **Context:**
  - After a show, a job or an open day there are eighty photos on a phone. `media` takes them one at a time, and `portfolio` gives each picture a page, an artist and words of its own.
  - Every editor so far has one Save over one `version`. Eighty uploads behind one Save would be eighty lost with a closed tab, and a `version` moved by each upload would refuse the title typed meanwhile.
- **Decision:**
  1. **An album points at the library's images and stores no file.** Each goes through media's own upload, one request a file, so its limits, its cleaning and "Used in" are media's. media 0.2.22 gives other modules that upload, its limits and an image's alt text in its `public.ts`, and `use_all` in its `public.py`.
  2. **The photos are saved as they're changed, the words with Save.** A change to the photos asks for itself ("these, before that one") under the album's row lock and takes no `version`, nor moves it. Two people adding at once both succeed. It keeps a version for History all the same.
  3. **Files land in the order of their names,** two going up at a time: the browser holds each until those before it are in, and passes over one that's refused.
  4. **The uploads live outside the page,** in the module's own store, so going to another admin page doesn't stop them (the owner's rule for videos, 2026-12-24).
  5. **A photo has an address, not a page:** `?photo=<id>` on the album's, whose canonical address has none. Back closes it.
  6. **Rows of one height, none cropped,** made by CSS alone from each photo's shape, which the API answers.
  7. **The address is `/photos`,** and the menu says Photos. `/art` is the portfolio's.
- **Alternatives:**
  - *A gallery block in `pages`:* no address for an album, no order beyond the page's, and eighty image pickers.
  - *Albums in `media` itself:* the library is what a site has, not what it shows. A site with no albums would carry their pages.
  - *One request with eighty files:* one bad file or a dropped line loses them all, and nothing could be said of how far it had got.
  - *A page for each photo:* eighty thin pages an album, which search engines mark a site down for.
  - *A carousel or lightbox library:* the kit's dialog already keeps the focus, closes on Escape and carries the notes; what was left is one screen of code.
- **Consequences:**
  - An album of 500 answers its editor 500 photos at once. That's the most one holds.
  - Alt text belongs to the image, so writing it in an album changes it everywhere the image is placed.
  - Nothing in SPEC or the kernel changes.
- **See:** `modules/galleries/`; `modules/media/web/public.ts` and `backend/media/public.py`.
