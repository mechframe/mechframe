---
feature: discography's "Link it", a credited name linked to one of the site's members, so release and track pages link the name to the member's page (the side lane's M19)
status: approved
approved: 2026-12-01 (the owner: "Approve as recommended", the six answers in §8 as recommended)
plan: `dev plans/done/2026-11-30-side-lane-m19-link-it.md`; `discography.md` ("no Link it until roster") and `roster.md` §2 (`refs.py`) and §8, 7; VM Website's `design/site/AdminCredits.dc.html`; progress step 3
pr: #193, discography 0.1.8
---

# Contract: discography's "Link it"

## 1. Goal

Staff link a name on the Credits board to a member. While that member is shown, the name in a release's or a track's credits links to the member's page (`/collective/<slug>`), on the site and in what crawlers read.

## 2. Interfaces

**The link is on the name** (`discography_person`, one row a name), not on each credit: it covers every credit to that name and stays as credits are edited. A name that loses its last credit goes, link and all, as today. Two names may link to one member (an alias). The credit's name shows as typed, never swapped for the member's.

**discography never imports or requires roster.** It reads members through item references (hook 11, `kernel.refs`), type `roster.profile`. "Members are on" means `refs.types` has that type.

**HTTP** (`/api/discography`; the admin routes need `discography.release.manage`):

| Route | Change |
| --- | --- |
| `GET /admin/members?q=&cursor=` (new) | `{items: [{id, name, line, image, shown}], next_cursor}`: `refs.pick`'s page, hidden members too. Members off: 422 `discography.members_off`. A bad cursor, or `q` past 200: 422 `kernel.invalid_request` |
| `GET /admin/people` | gains `members_on`; each person gains `member: {id, name, line, image, state}` (`shown`, `hidden` or `gone`), null while not linked or members are off |
| `PATCH /admin/people/{id}` | takes `member_id`, which links the name (`profile` becomes `member`). `profile` (`unlinked`, `collective`, `not_member`) unlinks, as now. Both at once: 422 `kernel.invalid_request`. 422 `discography.members_off`, or `discography.member_not_found`. A stale `version`: 409 `discography.changed`, as now |
| `GET /releases/{slug}`, `GET /releases/{slug}/tracks/{track}` | each credit gains `path`: the member's page while they're shown, else null |

**Backend:**
- `discography.public.link_member(db: AsyncSession, name: str, member_id: uuid.UUID) -> bool`, for a site's own seed. It links a credited name (any case) that's still `unlinked`, and answers whether it did: false for a name not credited or already settled, no such member, or members off. So a second run changes nothing and staff's choice stands. It doesn't commit.
- Public reads ask `refs.find` once for a page's linked names; `refs.UnknownType` gives no links.
- A listener, `discography.forget_member`, on `roster.profile.deleted` (v1 `{id}`, read into a model of its own): each name linked to it goes back to `unlinked`, its `version` up. Safe to run twice. A site without roster starts as before.

**Web:**
- **The Credits note:** while members are on, the amber note gains "Link it" for the name it shows: a link to `/admin/music/credits?link=<person id>`, which opens that name's dialog at the member search (the kit's `Attention` takes a link, so no kit change).
- **The Edit dialog:** Profile gains "A member's profile" while members are on, with "Find a member" and its results (picture or initials, name, line, "Hidden"). Pick one, then Save. A linked name shows its member; the other states unlink it. Today's disabled menu and its "comes with the collective's pages" hint go.
- **The table:** "A member's profile", and under it the member's name when it differs from the credit's, plus "Hidden: no link on the site", "Gone from the site" or "Members are off: no link on the site".
- **Release and track pages,** and their server copy: a credit with a `path` has its name linked.

## 3. Data

None. `discography_person.profile = 'member'` and `roster_profile_id` (no foreign key), with the CHECK tying them, have been there since `discography_0001`. Nothing has set them yet.

## 4. Files

- `modules/discography/`: `module.json` (0.1.8, `events.listens` gains the event; `requires` unchanged), `service.py`, `schemas.py`, `router.py`, `public.py`, `server_copy.py`, `events.py`, `web/api.ts`, `web/pages/AdminCredits.tsx`, `Release.tsx`, `Track.tsx`, a new `web/components/MemberPicker.tsx`, `music.css`, tests, `MODULE.md`, `CHANGELOG.md`.
- Generated again: `openapi.json`, `schema.ts`, `catalog.json`, `docs/HOST-VARIABLES.md`, `docs/progress.json` (step 3's `prs`) with `PROGRESS.md` and the ledger's rows.
- `discography.md` gains a "Changes after approval" line pointing here; `dev plans/README.md` lists this file.
- No change to the kernel, SPEC or roster. No new dependency.

## 5. Conventions this follows

SPEC 7, 10 (a stored id, and its delete event listened for) and 11; decision 0072; roster's picker route; featured's and comments' tests with a made-up source through `refs.install`; the memories `editor-needs-own-path`, `version-bump-regenerates` and `board-parity-e2e-pattern`.

## 6. Non-goals

- A linked release appearing on the member's page by itself (§8, 1).
- Links in the artist line (§8, 3).
- Linking from the credit rows in the album editor or the Tracks board.
- Matching names to members by itself; merging two names.
- "The collective" linking to `/collective`.
- Changes to search or JSON-LD, and a "Used in" list for members (nothing reads one yet).

## 7. Acceptance

- **pytest,** with a made-up `roster.profile` source, discography never importing roster:
  - link, relink and unlink; each 422; the 409; `/admin/members` 401 signed out and 403 for a member; hidden members picked; the cursor passed through;
  - a public release and track: a `path` while shown; null while hidden, gone or members off; the server copy links the name only then;
  - the listener unlinks that member's names alone, with a new version, and twice is the same;
  - `link_member` links once and never over staff's choice.
- **Vitest:** "Link it" only while members are on; the search, and a save sending `member_id`; each state's words; the pages' links.
- **E2E** (both modules in the harness; both themes at 1440 and 390, axe clean): a member shown, a name linked from the note, the name on the release page opening `/collective/<slug>`, then the member hidden and the link gone.
- **Gates:** `tests/`, `kernel/tests/contract/`, discography's suites, lint, types, `module-contract-lint`, `validate_schemas`; on a fresh site without roster, `mechframe add discography` and `mechframe check`.
- **Live,** VM Website's session: it takes 0.1.8, seeds petro's link, and links names in its own release view, which draws credits itself.

## 8. Open questions for the owner

1. **Does linking a credit put the release on the member's page?** VM Website's backend plan expects it: its seed links "petro" to petroTHAdestroyer so that Catalyst shows there. In roster as you approved it, a member's work is picked by hand, so a link alone won't.
   - *Recommended:* the link only. VM Website's seed also adds Catalyst to petroTHAdestroyer's work, which roster does today.
   - *The other ways:* hook 11 gains "what credits this member", so roster lists it by itself (kernel, SPEC and roster, the main lane's); or the profile-tabs hook (hook 10) now, instead of before wave 2b.
2. **Name or credit?** *Recommended:* the name, once for all its credits. *The other way:* each credit on its own, which needs a migration and a link made again on every release.
3. **The artist line** ("petro and J Tone, featuring Vibrant Mindz"), which discography's contract also left to roster. *Recommended:* stays plain text; the Credits section carries the links. *The other way:* link the words in it that match a linked name, a guess at free text.
4. **A hidden or deleted member.** *Recommended:* a hidden member keeps the link, which shows once they do, so staff can link first; a deleted one sends the name back to "Not linked", and the note asks again. *The other way:* a deleted member's names become "Not a member".
5. **How it's stored.** *Recommended:* the column that's there, for roster's members only, with no migration. The lane's brief suggested `{ref_type, ref_id}`, as featured keeps one: that needs `discography_0004`, and pays off only if something besides a member can be a name's profile (wave 2b's `profiles` could add it then, in one migration).
6. **Smaller calls, each as recommended unless you say:** anyone who manages releases sees hidden members' names in the search; two names may link to one member; `link_member` is there for a site's seed; the words in §2.

## Changes after approval

None to §1 to §7. As built (`feat/discography-link-it`), what the contract didn't name:

- A gone member answers `member` with `name` and `image` null and an empty `line`.
- A `member_id` that isn't an id is 422 `kernel.invalid_request`.
- The search loads 20 members a page, with "Load more"; with none it says "No member matches that." or "The site has no members yet.". Enter in the search doesn't save.
- The editor says "The name links to the member's page while they're shown.", then "Linked to {name}." or "The linked member is gone from the site."; with the members off, "Members are off: the link stays for when they're back.". Save waits until a member is picked.
- The end-to-end spec runs one test at a time, since the note's "Link it" names the first unlinked name.
