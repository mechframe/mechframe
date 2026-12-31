---
feature: sort-list, the kit's rows put in order by touch, mouse or keyboard
status: built on its recommended answers (§5), each easy to change; waiting for the owner's yes to merge
approved: the part, by the owner, 2026-12-30 (rated Must); the calls in §5 are this contract's own
plan: `docs/plans/module-roadmap.md`, Kit
pr: with item-picker, upload-box and date-picker, a commit each: a later one can be left out without the ones before it; decision 0156; SPEC 1.24; kernel 0.1.0-dev.29
---

# Contract: `sort-list`

## 1. Goal

Dishes, members, a player's songs and the channels are each in an order someone chose. Each of those four lists had its own drag and drop, built on the browser's, which a finger can't work: on a phone a row could only be sent up or down a place at a time, and Community's channels not at all. One list now, that a finger drags too.

## 2. Interface

From `@/kernel`: `<SortList label items idOf nameOf onMove>{(item, { grip, steps, index }) => …}</SortList>`. It draws the list and each row's box; the page draws what's in the row, and puts the grip and the steps where its board has them.

| Prop | What it's for |
|---|---|
| `label` | what the list is: "Dishes, in order" |
| `items`, `idOf`, `nameOf` | the rows, what tells them apart, and what each is called: "Move Harbour lights up" |
| `onMove` | `(from, to)`: one move. The page keeps the order and saves it, drawing the new one at once |
| `movable` | false for someone who may look but not change it: no grip and no steps |
| `still` | while an order is being saved: nothing moves, and the focus stays where it was |
| `steps` | `shown` (the default): Move up and Move down in every row. `asked`: beside the grip once it's pressed, where a row has no room |
| `className`, `rowClassName` | the page's own classes |

## 3. What it does

- **By finger, pen or mouse.** The grip is dragged; a mouse may drag the row by any part that isn't a control. A finger anywhere but on the grip scrolls the page, as it does everywhere else.
- **While it's held** the row is lifted, the others make room, and the page (or the box the list scrolls in) moves on when the pointer nears an edge on its way there.
- **Where it lands:** past each row whose middle its leading edge has passed.
- **It goes back** on Escape, when the browser takes the touch for something else, and when the list is read again under it.
- **By keyboard,** on the grip: the up and down arrows a place, Home and End to either end. The focus goes with the row.
- **Without dragging at all:** Move up and Move down, one press each (WCAG 2.5.7). At an end the button says so and stays where it is, so the focus isn't lost.
- **To a screen reader,** each move is said: "Harbour lights is number 2 of 5."
- **On a phone** the grip and both steps are 44px. Nothing slides about for someone who asked for less motion.

## 4. What moved to it

| Module | What's in order | What changes |
|---|---|---|
| dishes | the dishes | the dots at a row's start are dragged by a finger too, and take the arrow keys |
| roster | the members | the same |
| featured | a player's songs and videos | the same |
| community | the channels | pressing a grip shows Move up and Move down |

Each says "The new order is saved." once it is.

Not moved: galleries' photos, which stand in a grid; and the short lists inside editors that have Move up and Move down alone (an album's tracks and credits, a dish's lines, a post's related posts, a member's work, a swap's choices, the contact form's topics), which already work on a phone. Each can take it later. Nothing on the server changes.

**Say what a change touches:** each of the four has a look entry in `updates.json`.

## 5. The calls, and why

1. **Pointer events, no library.** The browser's drag and drop never starts from a finger on most phones. A library would be the site's largest for one list.
2. **The grip alone for a finger.** A list you can't scroll past is worse than one you can't sort.
3. **Move up and Move down stay.** Dragging can't be the only way.
4. **The page saves,** not the kit: each list has its own route and its own words when someone else has changed it.
5. **One column.** A grid of pictures lands by both directions; `galleries` has its own way for now.

## 6. Tests

`SortList.test.tsx`; `parts.spec.ts` on the kit's page: axe in every theme at 1440 and 390, a mouse, a real finger (a touch the browser itself makes, so its scrolling is real too), past the screen's edge, by keyboard alone, 44px on a phone; and each moved module's own tests.
