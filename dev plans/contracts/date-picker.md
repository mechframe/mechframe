---
feature: date-picker, the kit's day or time picked from plain choices, said in full, and always whose time zone
status: built on its recommended answers (§5), each easy to change; waiting for the owner's yes to merge
approved: the part, by the owner, 2026-12-30 (rated Must); the calls in §5 are this contract's own
plan: `docs/plans/module-roadmap.md`, Kit
pr: with item-picker, sort-list and upload-box, a commit each: a later one can be left out without the ones before it; decision 0158; SPEC 1.26; kernel 0.1.0-dev.31
---

# Contract: `date-picker`

## 1. Goal

"Friday at 9" is how people say when a thing should go out. Sixteen fields in the admin asked for it as eight digits and a clock, and only two of them said whose clock. One field now: a few plain choices, the browser's own field for anything else, and the whole of what was picked in words, the weekday and the time zone with it.

## 2. Interface

From `@/kernel`: `<DatePicker label value onChange>`.

| Prop | What it's for |
|---|---|
| `value`, `onChange` | what the browser's field holds, in the reader's own time: "2027-01-02T09:00", or "2027-01-02" for a day; "" for none |
| `time` | a day and a time; a day alone otherwise |
| `ahead` | only a time still to come will do |
| `required` | the form wants one, and a screen reader says so |
| `plain` | without the choices, for a page with many such fields |
| `label`, `hint`, `error`, `id`, `disabled` | as `Field`'s and `Input`'s |

`onChange(value, problem)` gives only what can be used: for anything else `value` is "" and `problem` says why. `isoOf` and `localOf` take a value to a moment for the server and back; `timeProblem` is the check by itself.

## 3. What it does

- **The choices:** for a time, "Today at 5 PM" until half past four, "Tomorrow at 9 AM", then Friday's and Monday's 9 AM, the nearer first, and neither when it's today or tomorrow. For a day, Today and Yesterday.
- **What's picked, in full:** "Friday, January 1, 2027 at 9:00 AM, in your own time, Eastern Standard Time." The zone's name is that day's, so a date past the clocks' change says so. Before anything is picked it says the zone alone. A day has no zone.
- **What can't be used** stays in the field with the reason under it: one that's gone by, where it must be ahead; one the clocks skip in the spring, which would be saved an hour on. The page is given nothing, so its button waits.
- **A page left open** moves its choices on with the clock.
- **By keyboard and screen reader:** the choices are buttons that say when they're pressed; the words are read out as they change; the field is the browser's own.
- **On a phone** the choices and the field are 44px.

## 4. What moved to it

| Module | Which | What changes |
|---|---|---|
| blog, discography, episodes, galleries, licensing, pages, portfolio | when it goes live, or on sale | the choices, the words, and a time gone by is refused in the page |
| campaigns, social | when it goes out | the same |
| featured | when a player's row starts and ends | the same, but a start gone by is fine |
| episodes, galleries, review-requests | the day it happened | Today, Yesterday, and the weekday |
| nutrition-facts | the day a source's numbers were taken | the weekday, without choices |

Nothing on the server changes, and each still checks what it's sent.

**Say what a change touches:** each of the twelve has a look entry in `updates.json`.

## 5. The calls, and why

1. **The reader's own time zone,** as before. MechFrame has no time zone for a site; if one comes, this is the one place to change.
2. **Nine in the morning, and five today.** Working hours' two ends. The field is there for the rest.
3. **The browser's own field stays.** It has a calendar, a phone's wheels, and works by keyboard in every language. A calendar of our own would have to earn all three.
4. **It hands up nothing it can't stand by.** A page can't schedule for yesterday by leaving out a check.

## 6. Tests

`DatePicker.test.tsx`, in New York's zone; `parts.spec.ts` on the kit's page, its clock and zone set: axe in every theme at 1440 and 390, one gone by, by keyboard alone, 44px on a phone; and each moved module's own tests.
