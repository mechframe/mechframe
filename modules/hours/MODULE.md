# hours

When a place is open: the week, holidays, and a switch for the day that doesn't go to plan. People read it on the site, and search engines read the same thing in the form they ask for. The contract is `dev plans/contracts/hours.md`; decision 0162.

## What it does

**The page,** `/hours`, "Hours", for anyone:

- whether it's open this minute and until when, or when it opens next;
- the days coming up that aren't like the week, twelve at most and up to a year ahead, each with its name and a line;
- the week, today marked;
- where it is, its phone number and a link to directions.

Until somebody says when the place is open, there's no such page and no link to it in the header. A page left open asks again as the place opens or closes, so it never says "Open now" after closing. Someone whose own clock says another time is told whose time it is.

**The admin page,** `/admin/hours`, "Hours":

- **Closed today:** one switch. It closes at once, takes a line to say why, and ends by itself at midnight, where the place is.
- **The week:** each day closed, open 24 hours, or open from one time to another, as many as five times over, so a lunch break fits. Past midnight too: Friday's 6 PM to 2 AM is Friday's. And the time zone the place is in.
- **Holidays and other days:** a day or a run of days that are closed, have other hours, or are as usual. The US holidays of the next three months that nobody has answered are asked about, one press each.
- **The place:** what kind it is, its address and its phone number.

**The Dashboard** asks about a US holiday two weeks ahead, when the place would be open that day, and lists "Say when you're open" until it's done.

**Search engines** get a `LocalBusiness`, or the kind it is, in the page's JSON-LD: the name, address and phone number, the week, and each run of days that isn't like it by its dates, as [Google's page on local businesses](https://developers.google.com/search/docs/appearance/structured-data/local-business) asks.

## Use when / avoid when

- Use when: people come to a shop, a studio, a cafe or an office, or call it.
- Use when: they need to know if it's open now, on a holiday, or when the day doesn't go to plan.
- Use when: its hours should show in search results and in AI answers.
- Avoid when: the business is only online.
- Avoid when: you want people to book a time. That's `booking`.
- Avoid when: there are several places, each with hours of its own. That's `locations`.

## What it adds

- **Page:** `/hours` (route `hours.hours`), with its server copy, its place in the sitemap and its JSON-LD.
- **Admin page:** `/admin/hours`, Hours in the sidebar (slot `nav.admin`). **Header link** Hours (slot `nav.public`), once there's something on the page.
- **Routes,** under `/api/hours`: `GET /` for anyone; and for `hours.hours.manage`, `GET` and `PUT /admin/hours`, `PUT /admin/today`, `POST /admin/days`, `PUT` and `DELETE /admin/days/{day_id}`. What they refuse, by code: `hours.not_usable` (422, with what's wrong by its field), `hours.not_set`, `hours.another_day`, `hours.day_taken`, `hours.changed` (409), `hours.day_not_found` (404), and the kernel's `kernel.settings_conflict` (409) when someone else changed the same part first.
- **Permission:** `hours.hours.manage`, admin's and editor's to start with.
- **Table:** `hours_day`, the days that aren't like the week (migration `hours_0001`, branch `hours`). Those over for 90 days are let go of when another is added.
- **Dashboard** (hook 8): the card `hours.holiday` and the setup step `hours.week`.
- No job, no email and no event. Nothing about a person is kept.

## Settings and env vars

No env var. Four settings, changed on Hours alone: `zone`, the place's time zone by its name (`America/New_York`); `week`, seven days from Monday; `place`; and `holidays`, whether US holidays are asked about (on).

## Install notes

`mechframe add hours`, migrate, deploy. It needs the kernel at `0.1.0-dev.33`.

The time zones come from the machine. Linux and macOS have them; Windows doesn't where Python looks, so `requirements.txt` holds the `tzdata` package for Windows alone. On a site made before it, run `python -m pip install tzdata` on a Windows machine that runs the site.

If the site's owner works from home, leave the street address empty: it's shown to everybody.

## Extension points

- **For the site's own pages** (`@/modules/hours/public`): `<OpenNow />`, the line for a header or a footer, a link to the page unless `link={false}`; `<OpeningHours />`, the week; and `useHours()`, all of it, to draw another way. Each draws nothing until there's something to say.
- **For modules** (`hours.public`): `now(db)`, whether it's open and when that changes; `openings(db, first, last)`, each stretch it's open as two moments in UTC, with the clock changes minded; and `zone(db)`. All answer None, or an empty list, until somebody has said.
- The look is in `web/hours.css`, by the theme's tokens.

## Known limits

- One place.
- Holidays are the US's alone. Anywhere else, switch the asking off and add the days by hand.
- It doesn't change a Google Business Profile, which has hours of its own: a place with one changes them there too. Search engines take a while to read the page again, so "Closed today" reaches people on the site and not in search results.
- Up to five stretches in a day and 200 days kept.
- Times are said the American way: 9 AM, noon, Monday first.

## Source and license

New code for MechFrame, written to `dev plans/contracts/hours.md`. The owner's code, proprietary (decision 0008). `tzdata`, on Windows alone, is Apache-2.0.
