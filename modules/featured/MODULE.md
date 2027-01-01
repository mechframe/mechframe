# featured

The site's players as staff choose them: named slots, such as the homepage's Spotlight, each holding a list in order of another module's items or of YouTube links, any of them given a start and an end. The contract is `dev plans/contracts/featured.md`; decision 0073 records the module, and decision 0072 the hook it points through.

## What it does

An admin makes a slot on Admin › Homepage › Players: its name (its tab), the key the site's code reads (`spotlight`), what it plays (the types the modules on give through `kernel.refs`, such as discography's tracks or media's videos, and YouTube links), a video's kinds (Music video, Rap battle, Poetry) and whether the Dashboard shows it. Staff then fill each tab: Add track opens a picker over the site's things, drafts too, a page at a time; Paste links reads one or several YouTube links at once, titled from YouTube's oEmbed while `oembed_titles` is on. Each row can be dragged or moved with Move up and Move down, given dates, given one of the player's kinds (a link, or an item), or removed. "Save and go live" saves every changed list, each in one save, and the site shows it at once.

**Uploads in the picker** (0.2.1, decision 0084). Where a module offers to make the picked type from a file (`refs.upload`, hook 11: media's "Upload a video", discography's "Upload a track"), its button and hint are at the top of the picker that adds that type, for a person holding both the entry's permission and `featured.placement.manage`. Each file has a row: its percent and Cancel while it goes up (Cancel stops once every byte is in), "Connection dropped. Trying again." while something waits to be sent again, its connection dropped or quiet, or its answer one that's tried again (408, 429, a 5xx, or a part's 403, whose link may have run out), the row as tall as it was (0.2.5; a video from Media, not a track from Music), then the thing made, added to the list, with the words of its `readiness` until that answers null. Files go one at a time. Closing the picker or changing tabs stops nothing; leaving the page does, and the page asks first. What lands while a save is on its way stays as a change for the next save.

What's live is worked out at each read, with no job. A placement is live while `starts_at <= now < ends_at`, an open end counting as always; an item only while its own module says it's on the site. Every live thing plays, in order. Players shows each row as Live now, Up next (the soonest to start), Scheduled, Ended, Not on the site (a draft, or its module switched off) or This item was removed. A save keeps a placement whose module is off as it is, and leaves out one whose item is gone. Two saves of one slot at once make one version: the other is asked theirs or mine.

The site's pages read a slot with `useFeatured(key)` (or `featured.public.live` on the server) and draw it themselves: featured never decides how a player looks.

**Players the site names** (0.2.0, decision 0082). Since a page of the site draws each player, the site's code may name its players and where each shows, in its `app/site/options.py` (hook 12). Then they come with the site: each exists on a fresh database at Players' first read, with no seed, and the public read answers it empty before then. That admin read is the one kind of GET that may write (SPEC 7, decision 0077): it makes or brings up to date only what the code names, the same whoever reads, and a second read writes nothing. Players says "Shows on [where]." on each, and has no New player; a named player's settings change its name and Dashboard mark only, showing where it shows and what it takes as facts. The code's `accepts`, `kinds` and `shows_on` reach the row at each read of Players; its name and mark stay what the owner set. A site that names none makes its players on Players, as before.

## Use when / avoid when

- Use when: the homepage or a page shows hand-picked items that staff reorder or schedule.
- Use when: staff need to swap featured content on a date without a deploy.
- Use when: a page plays a list of YouTube videos that staff choose.
- Avoid when: the list is simply the newest items; query the module that owns them instead.
- Avoid when: each item needs its own fields and pages; build it in its own module.

## What it adds

- **Routes**, under `/api/featured`:
  - public: `GET /slots/{key}` (`LiveSlot {key, label, kinds, items}`, each item a `ref` or a `link`, either with its `kind`, only what's live now; `Cache-Control: public, max-age=60`; 404 `featured.slot_not_found`);
  - `featured.placement.manage` (admins and editors): `GET /admin/slots` (`{items, types}`), `GET /admin/slots/{key}` (`FullSlot`, every placement with its state), `PUT /admin/slots/{key}/placements` (the whole list; 409 `featured.changed`; 422 `featured.not_accepted`, `not_found`, `not_youtube`, `no_title`, `unknown_kind`, `bad_dates`, `too_many`), `GET /admin/slots/{key}/pick?type=&q=&cursor=` and `POST /admin/youtube` (`{urls}`, 20 at most; 120 an hour an account);
  - `featured.slot.manage` (admins): `POST /admin/slots` (409 `featured.key_taken`, 422 `featured.unknown_type`; 409 `featured.site_names_players` while the site names its players), `PATCH /admin/slots/{key}` (409 `featured.in_use` for a type or kind still used; 409 `featured.site_named` for a named player's `accepts` or `kinds`) and `DELETE /admin/slots/{key}` (409 `featured.site_named` for a named player).
- **Tables:** `featured_slot`, `featured_placement` (migrations `featured_0001` to `featured_0003`, branch `featured`).
- **Web:** `/admin/featured` (Players, under the sidebar's Homepage) and the Dashboard's "Now in the {player}" card for each slot marked to show there.
- **Dashboard:** "Needs you" two days before a Dashboard slot goes empty ("{title} leaves the {label} in 2 days"), and the setup step "Put something in each homepage player".
- **Item references (hook 11):** `refs.py`'s `USES`: every placement of another module's item, whatever its dates, one `Use("<player's name> player", "/admin/featured?slot=<key>")` for each player holding it, so its module can show "Used in" and hold a delete.
- **Events:** emits `featured.placement.changed` (v1 `{slot_key}`) on each save, a slot's change and its delete; listens to nothing.
- **Permissions:** `featured.placement.manage`, `featured.slot.manage`.

## Settings and env vars

- `oembed_titles` (bool, default `true`): fill a pasted YouTube link's title from YouTube's oEmbed.

No env vars. YouTube's oEmbed is asked from the server only, about `https://www.youtube.com/watch?v=<id>` built from the link's id, with a second for each lookup.

## Install notes

`mechframe add featured` (it needs `embeds`). It needs the kernel 0.1.0-dev.31 or later, which `add` checks (decision 0102): on an older one, run `mechframe upgrade kernel` first. No slot is made by the migration. Name the site's players in its `app/site/options.py`, or let an admin make them on Players. Vibrant Mindz's three:

```python
from featured.public import Player, Players

OPTIONS: dict[str, object] = {
    "featured": Players((
        Player("spotlight", "Spotlight", ("discography.track",),
               "the homepage, in the Spotlight bar", on_dashboard=True),
        Player("releases", "Releases", ("discography.release",),
               "the homepage, in the Releases deck"),
        Player("videos", "Videos", ("youtube", "media.video"),
               "the homepage's Videos player and the Videos page",
               kinds=(("music-video", "Music video"), ("rap-battle", "Rap battle"), ("poetry", "Poetry"))),
    )),
}
```

`shows_on` follows "Shows on", so it starts in lowercase. A type a module doesn't give yet (`media.video` before media 0.2.0) shows as its name on Players until it does.

## Extension points

- Backend `public.py`: `async def live(db, key) -> LiveSlot | None`, what `GET /slots/{key}` answers; `Players` and `Player`, the players the site's code names.
- Site options (hook 12): `__init__.py`'s `SITE_OPTIONS` is `Players`, given in the site's `app/site/options.py` as `OPTIONS["featured"]` (see Install notes).
- Web `public.ts`: `useFeatured(key)`, and the types `LiveSlot`, `LivePlacement`, `LinkShown` and `Kind`.
- A module whose things a slot may take gives them in its own `refs.py` (hook 11, decision 0072); featured never imports it. One that can make a thing from a file gives a `refs.upload` entry in its web binding (decision 0081), and the picker draws it.
- A kept placement's kind stays when a save's `ref` leaves `kind` out, as Players does for an item whose module is off, while its player has that kind (else 422 `featured.unknown_kind`); `"kind": null` clears it.
- A type named `<module>.video` is drawn with a 16 by 9 picture, as a video's.

## Known limits

- A pasted link is YouTube's only, with no poster, length or date: on the site YouTube's thumbnail is the poster, and Players shows YouTube's mark, so nothing loads from YouTube in the admin.
- No live preview of the homepage on Players: "Open homepage" opens the real one.
- No restore of an earlier list: the audit log keeps each save (`featured.slot.saved`), cut short past 4 KiB.
- The Dashboard's dates are the server's, in UTC; Players shows dates in the viewer's own time.
- When the site's code stops a named player taking a type or a kind, what its list holds of that type or kind stays there, and the next save refuses it by name (`featured.not_accepted`, `featured.unknown_kind`) until it's removed from the list.

## Source and license

New code for MechFrame, proprietary (decision 0008).
