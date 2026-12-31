---
feature: item-picker, the kit's one search that finds any of the site's things and puts it in
status: built on its recommended answers (§5), each easy to change; waiting for the owner's yes to merge
approved: the part, by the owner, 2026-12-30 (rated Must); the calls in §5 are this contract's own
plan: `docs/plans/module-roadmap.md`, Kit
pr: with sort-list, upload-box and date-picker, a commit each: a later one can be left out without the ones before it; decision 0155; SPEC 1.23; kernel 0.1.0-dev.28
---

# Contract: `item-picker`

## 1. Goal

An episode is about a dish, a product carries a song, a member's page shows three posts. Each of those editors had a window of its own to find the thing in, eight in all, and most made a person say what kind of thing it was before they could look for it. One window now, in every editor: a search box over every kind of thing the place takes, and Choose.

It draws only. Who may find what stays with the module that asks.

## 2. Interfaces

Both from `@/kernel`:

- `<ItemPicker title kinds find queryKey onPick onClose>`, a dialog.
- `<ItemSearch kinds find queryKey onPick>`, what's inside it, for an editor that searches where it stands.

| Prop | What it's for |
|---|---|
| `kinds` | `[{ type, label }]`, the kinds the place takes, by content type, each with its name for many ("Songs"). None says no module that gives things is on |
| `first` | the kind it opens on; every kind together otherwise |
| `find` | `({ type, q, cursor }) => Promise<{ items, next_cursor }>`: one page of one kind, from the module's own route. An item is `{ id, title, line?, image?, live? }` and whatever else the module's answer holds, handed back as it came |
| `queryKey` | what the answers are kept under: the route, and what else they depend on |
| `onPick` | `(item, type)` |
| `verb` | `Choose` (the default) for the one it's about; `Add` for a list that takes several, where the window stays open and its foot says Done |
| `taken` | whether it's in already: its button says Added or Chosen, and does nothing |
| `leaveOut` | one that isn't offered at all, as a post is never related to itself |
| `full` | why no more can go in, said over the list, every button waiting |
| `busy` | while a pick is being saved |
| `notLive` | what a draft's line ends with: "Not on the site yet" |
| `note`, `instead`, `picture` | more words under a line; what stands in the button's place (a link to the panel it has); its picture, where a square one won't do |
| `none` | what an empty list says, for a kind that needs its own words |

`ItemPicker`'s children stand over the search: featured's uploads.

## 3. What it does

- **Every kind at once.** Each kind's first page is asked for together; five of each are shown under its name, with "More songs" when there are more. A kind with nothing in it isn't shown. A chip for each kind looks through one alone, a page at a time, with Load more. A kind with nothing in it to choose has no chip either: community's messages never have any, and comments and files have none until a site does. The chips are drawn once that's known, so none goes from under a finger. A place that opens on one kind (`first`) keeps a chip for each it takes.
- **As it's typed,** once the typing rests for a quarter of a second; Enter looks at once, and never sends the form it stands in. The last answers stay, dimmed, until the new ones come.
- **A failure is said as one:** one kind that can't be read says so in its own place and leaves the others; a next page that fails keeps the rows there are.
- **By keyboard and screen reader:** how many were found is said as it changes; the focus stays on the button pressed as it turns to Added; "More songs" hands it to the Songs chip; closing gives it back to what opened the window.
- **On a phone** the box, every button and every chip is 44px tall, and nothing is wider than the phone.

## 4. What moved to it

| Module | What it picks | What changes |
|---|---|---|
| blog | a post's related posts | "Add a post" opens the window; it was a search box in the card |
| discography | the member a credited name links to | a Choose button on each, for a round radio button |
| episodes, nutrition-facts, swap-picker | what it's about, or what it is | every kind at once |
| featured | a player's tracks and videos | files going up have a list of their own over the search, whatever kind is chosen; the upload offered is the one its button named: Upload a track in Add track |
| roster | the work on a member's page | every kind at once |
| shop | what a product is about, and what it delivers | every kind at once |

Not moved: `media`'s picture window, where a picture is also uploaded and described. Nothing on the server changes.

**Say what a change touches:** each of the eight has a look entry in `updates.json`.

## 5. The calls, and why

1. **Every kind first, chips after.** A person knows what a thing is called, not always which module keeps it.
2. **Five of each.** Enough to see it's there; the chip has the rest.
3. **One request per kind, no new route.** A site has a handful of kinds. A route over all of them would need its own rule for who sees what.
4. **The module gives `find`.** The kit asks no address, so permissions stay where they are.
5. **No Search button.** It looks as it's typed; eight windows had two habits.

## 6. Tests

`ItemPicker.test.tsx`; `parts.spec.ts` on the kit's page: axe in every theme at 1440 and 390, by keyboard alone, 44px on a phone; and each moved module's own tests.
