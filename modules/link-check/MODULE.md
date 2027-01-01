# link-check

Finds the links on the site that go nowhere, the pictures that won't load and the videos and songs that stopped playing, and says which pages they're on, with a way to each one's editor. The contract is `dev plans/contracts/link-check.md`; the kernel's half, a guard for asking an address somebody typed, is decision 0150.

## What it does

**It reads the site.** Each page the sitemap lists is read as a visitor who isn't signed in gets it, inside the site itself (`server_copy.read`, decision 0149), and what its words link to, its pictures and its share picture are written down. It looks each night, a minute after something goes live or comes down, and when staff press the button.

**This site's own addresses** are read in the site too, moves followed. No request is made.

**Other sites are asked** once a week about a good link, and each day about one with trouble. HEAD first, then GET, since some sites answer HEAD badly. An answer's body isn't read, and nothing of the site's goes along.

| It says | When |
| --- | --- |
| Nothing there | An address on this site has no page, or no picture |
| The page breaks | A page on this site fails |
| Goes in circles | More than 10 moves, or a move back to where it was |
| Not a picture | A picture's address answers with a page |
| Gone | Another site answers 404 or 410 |
| No such site | Nobody has the name |
| Browsers stop here | Its certificate has run out, or isn't its own |
| Not on the internet | It's on a private network: `localhost`, `192.168.…` |
| Can't be played | YouTube, Vimeo, SoundCloud or Spotify has nothing there to play |
| Kept back | One of the four won't let it be played on other sites |
| Not answering | Nothing connects, three checks over two days |

**It's careful before it says "broken",** since a checker that's wrong stops being read:

- Trouble at another site is asked about twice, a minute apart, before it counts, however often **Check again** is pressed meanwhile. A site that's down has two days.
- **Turned the check away** (401, 403, 405, 429 and the like), **Has trouble now** (a 5xx) and **No clear answer** (too slow, or unreadable) are "Couldn't tell". They're listed after the broken ones and never on the dashboard.
- Before a site is called down, one that was good is asked whether it still answers. While none does, no other is called down or gone: it may be this host's own network.

**The page,** `/admin/links`: how many links go nowhere, of how many; then the links, the broken ones first, searched by address and filtered. A link opened says what's wrong, what a visitor finds there and what puts it right, and each page it's on with the words it's under.

- **Check again** reads the pages it's on once more and asks the link, now. Once it's off every page it goes from the list.
- **It's fine as it is** takes it off the broken ones until its trouble changes.

## Use when / avoid when

- Use when: an owner wants to know about a dead link before a visitor finds it.
- Use when: the site links out a lot: posts, releases, profiles, videos and songs on other sites.
- Use when: the site is old enough that pages have moved or gone.
- Avoid when: you want to see what a page lacks for Google, or when a listed page doesn't open. That's `seo`.
- Avoid when: you want links changed for you. This says and links, and changes nothing.

## What it adds

- **Routes**, under `/api/link-check/admin`: `GET /summary`, `GET /links` (`show`, `q`, `cursor`; 50 a page), `GET /links/{id}`, `POST /check` and `POST /links/{id}/check` (30 a minute for each account) for `link-check.link.read`; `PUT /links/{id}/fine` for `link-check.link.write`. Refusals: `link-check.link_not_found` (404) and `link-check.nothing_wrong` (409).
- **Tables:** `link_check_link`, `link_check_use` and `link_check_look` (migration `link_check_0001`, branch `link-check`). None says anything about a person.
- **Permissions:** `link-check.link.read` and `link-check.link.write`, admin's and editor's to start with.
- **Jobs:** `link-check.look` (08:40 UTC, after content changes, and when asked) and `link-check.ask` (other sites, 40 addresses at a time while any are due).
- **Dashboard,** under Needs you: a warning when links go nowhere.
- **Audit log:** a link called fine, or not any more.
- **Admin page:** `/admin/links`, Links in the sidebar (slot `nav.admin`). No public or account pages, and no email.
- **Events:** it hears `kernel.content.published` and `kernel.content.unpublished`, and sends none.

## Settings and env vars

None of its own.

## Install notes

`mechframe add link-check`, migrate, deploy, then **Check the links**. It needs the kernel at `0.1.0-dev.37`.

- **A site whose jobs run in a process of their own** gives `create_worker` its pages: in `backend/app/worker.py`, `create_worker(..., site=SITE)`, as `seo` needs too. Without it the page says that its jobs can't read the site.
- **The process that runs the jobs has to reach the internet** on ports 80 and 443.
- The first check of a big site takes a while: 8 other sites at once, and a second between two requests to one of them. The page counts down.

## Extension points

- **"Edit the page"** goes to the editor a module names for the thing: its `revisions.Source`'s `link`, found through its search source (`server_copy.editors`).
- **Another player:** `backend/link_check/players.py`, for a site with an [oEmbed](https://oembed.com/) address that needs no key.
- `public.py` and `public.ts` offer nothing: which links are broken is staff's to see.

## Known limits

- The header and the footer are the site's code, not a page's words, so their links aren't seen. Nor is a page for members only.
- A dead page that answers 200 ("Sorry, nothing here") looks alive to any checker, but for the four players above.
- `mailto:`, `tel:`, links within a page and the site's own API aren't checked. An address with a port or a password in it can't be asked, and is "No clear answer".
- 5,000 pages and 5,000 other addresses. It says when there were more.
- "Check again" reads up to 20 of the pages a link is on.

## Source and license

New code for MechFrame, written to `dev plans/contracts/link-check.md`. The owner's code, proprietary (decision 0008). No new package.
