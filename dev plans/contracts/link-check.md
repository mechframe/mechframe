---
feature: link-check 0.1.0, dead links, missing pictures and players that stopped playing
status: built to; the owner reviews it with its pull request
approved: 2026-12-29, the owner rated the module Must; 2026-12-30, asked for it to be built while away. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 1 (`link-check`, with `seo`)
---

# Contract: `link-check`

## 1. Goal

An owner opens one page and sees every link on the site that goes nowhere, every picture that won't load and every video or song that stopped playing, with the pages each is on and a way to their editors. It's found by the site, not by a visitor.

**What MechFrame already does,** and this doesn't do again: `seo` says when a page the sitemap lists doesn't open, and when a page has no picture. It never looks at what a page links to.

## 2. Interfaces

**Admin page** `/admin/links`, "Links":

- **The top line:** "3 links go nowhere.", of how many on how many pages, last checked when, and **Check now**, which asks everything but what was asked in the last hour.
- **The links:** the broken ones first. Filter: Broken, Couldn't tell, Fine as they are, Every link. Search by address. A row says the address, what's wrong and how many pages it's on.
- **A link opened** (a dialog): why, since when, each page it's on with the words it's under and a way to its editor, and the buttons **Check again**, which reads those pages once more (20 at most) and asks now, and **It's fine as it is** (and back). Once a link is off every page it goes from the list.

| It says | When | Broken? |
| --- | --- | --- |
| There's no page there | An address on this site that answers a 404 | Yes |
| The page breaks | An address on this site that fails | Yes |
| It's gone | Another site answers 404 or 410 | Yes |
| That site doesn't exist | Its name isn't found | Yes |
| Its certificate isn't good | It has run out, or is another site's: a browser would warn and stop. One that only misses a part of its chain isn't: a browser fetches the part | Yes |
| It goes round in circles | More than 10 moves | Yes |
| Nobody outside can open it | An address on a private network (`localhost`, `192.168.…`) | Yes |
| It isn't a picture | A picture's address answers with a page | Yes |
| It can't be played | YouTube, Vimeo, SoundCloud or Spotify says a video or a song is gone, private or not to be played elsewhere | Yes |
| It isn't answering | No connection, three checks over two days or more | Yes |
| Couldn't tell | It turns checkers away (401, 403, 405, 429 and the like, or a circle of moves that sets cookies), breaks on its side (5xx) or is slow | No, and never on the dashboard |

**The rule behind that table:** a site that calls a good link broken stops being read. Anything that could be the other site's guard against robots is "couldn't tell". What's wrong at another site is asked about twice, a minute apart, before it counts, however often somebody presses Check again meanwhile. Before one is called down, one that was good is asked whether it still answers: while none does, no other is called down or gone, since that may be this host's own network.

| Route, under `/api/link-check/admin` | Permission |
| --- | --- |
| `GET /summary`, `GET /links?show=&q=&cursor=`, `GET /links/{id}` | `link-check.link.read` |
| `POST /check` (202), `POST /links/{id}/check` | `link-check.link.read` |
| `PUT /links/{id}/fine` `{fine}` | `link-check.link.write` |

Admin and editor start with both.

**New in the kernel** (an addition, SPEC 1.15, decision 0150, `0.1.0-dev.20`): the guard SPEC 7 has named since v0.1 and nobody had built, `kernel.outside`.

- **`outside.client(timeout=)`**: an httpx client for an address a person typed. Each request's host is looked up first, and it's asked only when every address found is a public one, at that very address, so a name can't answer one thing to the check and another to the connection. That holds for each move too. `http` and `https` on their usual ports alone, no name and password in the address, no proxy, no cookies kept.
- **`outside.Refused`** and **`outside.NoSuchHost`**, both httpx's own errors, so code that catches those is safe already.
- **`outside.use(transport)`** for tests and the harness, where nothing may leave the machine.

**Jobs:** `link-check.look` (08:40 UTC, a minute after content goes live or comes down, and when asked) reads the site's pages and writes down their links. `link-check.ask` asks 40 other addresses at a time and goes again while any are due. **Dashboard:** a warning when links are broken.

## 3. How it checks

- **Which links:** those in each listed page's words as a visitor gets them (`server_copy.read`), its pictures, and its own share picture. `mailto:`, `tel:` and links within the page aren't checked, nor addresses of the site's API.
- **This site's own** are read in the site itself, moves followed, at each look. No request is made. A file in its public bucket is asked like another site's, wherever the bucket answers.
- **Other sites'** are asked once a week, and each day while something's wrong. HEAD first, then GET for any answer but a good one, since some sites answer HEAD badly. The body isn't read.
- **Players:** a link to a video, playlist, track, album or show at the four is asked of its oEmbed, since their pages answer 200 for a video that's gone. 404 is gone, 401 or 403 is private or kept from other sites ([oEmbed 2.3.5](https://oembed.com/)). Bandcamp has none, so it's asked like any link.
- **Manners:** one request at a time to each host with a second between, 8 hosts at once, 10 seconds each, and a name that says what it is (`MechFrame link check`). Nothing of the site's goes with it: no referrer, no address.

## 4. Data

- `link_check_link`: each address once: what it is, how it stands and why, since when, when it's next asked, whether someone said it's fine.
- `link_check_use`: where it is: the page, whether as a link or a picture, and the words it's under.
- `link_check_look`: one row, how the last look went.

Nothing about a person: no `privacy.py`. A link no page has any more goes at the next look.

"It's fine as it is" holds until the link's trouble changes: one that worked again and broke later, or that broke another way, is said again. A day when nobody could tell doesn't end it.

## 5. Limits

- 5,000 pages and 5,000 other addresses. It says when there were more.
- The header and the footer are the site's code, not a page's words, so their links aren't seen.
- A page for members only isn't read.
- A dead page that answers 200 ("Sorry, nothing here") looks alive to any checker, but for the four above.

## 6. Verify

- Kernel: every kind of address that isn't public refused, IPv6's ways of writing one too, by name, by number and after a move; the name looked up once and connected to where it was looked up; a certificate checked against the name; no proxy from the environment.
- Module: each row of the table seen, and each thing that must not be called broken; a link fixed goes from the list; a link on two pages said once with both; what someone called fine; a look with a page that fails; permissions; nothing asked outside by a test.
- Playwright: the page in both themes at 1440 and 390, axe, the dialog by keyboard, a broken link found and gone once fixed.

## 7. The choices made here, easy to change later

1. **It says and links; it changes nothing.** Swapping an address across pages by itself could put a wrong one everywhere.
2. **Careful before it says "broken":** twice for a 404, two days for a site that's down.
3. **No email.** The dashboard says it. An email each week about one old link is how a warning gets ignored.
4. **Once a week for a good link,** each day for one with trouble.
