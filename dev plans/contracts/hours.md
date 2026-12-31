---
feature: hours 0.1.0, when a place is open
status: built to; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; 2026-12-31, picked it to be built next. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 3b; `booking`, `walk-ins` and `pickup` read it later
---

# Contract: `hours`

## 1. Goal

A shop, a studio or a cafe says once when it's open, and the site is right about it from then on: this minute, on Thanksgiving, and on the day the power goes out. People read it on the site, and search engines read the same thing in the form they ask for.

**What MechFrame has today:** nothing. A place writes its hours in a page's text, where nobody can say "open now" from it and a holiday means editing the page twice.

## 2. Interfaces

**The page** `/hours`, for anyone: whether it's open now and until when, the holidays and other days coming up, the week, the address, the phone number and a link to directions. Until somebody says when it's open there's no such page, and no link to it in the header.

**Admin page** `/admin/hours`, "Hours":

- **Closed today:** one switch, for the day that didn't go to plan, with a line to say why if they like. It ends by itself at midnight, where the place is.
- **The week:** each day closed, open 24 hours, or open from one time to another, as many times over as it takes (a lunch break); past midnight too. And which time zone the place is in.
- **Holidays and other days:** a day or a run of days that are closed, have other hours, or are as usual, with a name and a line. US holidays with no answer yet are asked about, one press each.
- **The place:** what kind it is, its address and its phone number.

**The Dashboard** asks about a holiday two weeks ahead, only when the place would be open that day, and lists "Say when you're open" until it's done.

| Route, under `/api/hours` | |
| --- | --- |
| `GET /` | Public: now, the week, the days coming up and the place, each with its words |
| `GET /admin/hours` | The same, and what staff change |
| `PUT /admin/hours` `{version, zone, week, place, holidays}` | Only what's sent is changed: 409 `kernel.settings_conflict` when someone else changed the same part first |
| `PUT /admin/today` `{on, closed, note}` | The switch: 409 `hours.another_day` once that day is over there, 409 `hours.not_set` |
| `POST /admin/days`, `PUT` and `DELETE /admin/days/{id}` | A day or a run of them: 404 `hours.day_not_found`, 409 `hours.day_taken`, 409 `hours.changed` |

One permission, `hours.hours.manage`, admin's and editor's to start with.

**For the site's own pages** (`@/modules/hours/public`): `<OpenNow />`, the line for a header or a footer, `<OpeningHours />`, the week, and `useHours()`, all of it to draw another way.

**For modules** (`hours.public`): `now(db)`, `openings(db, first, last)`, each stretch it's open as two moments, and `zone(db)`.

**Search engines** get the place as a `LocalBusiness`, or the kind it is, in the page's JSON-LD: the address, the phone number, `openingHoursSpecification` for the week, and one more for each holiday with `validFrom` and `validThrough`, as Google's page on it asks (read 2026-12-31).

Nothing new in the kernel.

## 3. How a day is worked out

1. A day's hours are the shortest run of days that has it, else the week's. "Closed today" comes before both.
2. Hours belong to the day they start on: Friday's 6 PM to 2 AM is Friday's, so a closed Saturday leaves it alone. "Closed today" doesn't: it closes at once.
3. Every time is the place's, whatever the clocks do and wherever the reader is. Someone in another time zone is told whose time it is.
4. The page asks again when what it says is about to change, and every five minutes.

## 4. Data

- Settings, all changed on Hours alone: `zone`, `week`, `place`, `holidays`.
- `hours_day`: first and last day, closed, other hours or as usual, the hours, a name, a line, whether it's the switch's, a version. Those over for 90 days are let go of when another is added.

Nothing about a person: no `privacy.py`.

## 5. Limits

- One place. A second needs `locations`, later in the roadmap; the module keeps nothing that would stop it.
- US holidays alone are asked about. Anywhere else, turn that off and add the days by hand.
- Up to five stretches in a day, and 200 days kept.
- It doesn't write to a Google Business Profile, which wants its own sign-in: a place with one changes it there too.
- No appointments: that's `booking`.

## 6. Verify

- The clock, with no database: before opening, open, closing, a lunch break, past midnight into a closed day, open 24 hours, open around the clock, both nights the clocks change, a run inside a longer run, the switch at half past midnight, nothing for months.
- US holidays for several years, checked against a calendar.
- Module: what can't be saved, said at the day it's about; two saves of different parts at once; the switch after midnight; permissions; the JSON-LD against Google's own examples; the server's copy and the page saying the same.
- Playwright: a place set up from nothing, seen on the site; closed today and back; a holiday answered; both themes at 1440 and 390, axe.

## 7. The choices made here, easy to change later

1. **The time zone is the place's,** kept here and not for the whole site: a site has none, and hours without one are wrong for somebody.
2. **"Closed today" closes at once and ends by itself,** so nobody has to remember to turn it off.
3. **"As usual" is an answer too.** People wonder about Christmas Eve, so the page says it.
4. **Editors may change it,** since they're often who's at the counter.
