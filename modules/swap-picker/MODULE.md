# swap-picker

A section where a visitor picks one of 2 to 6 choices, such as a base or a swap, and its picture, color, words and allergen line change with it. The contract is `dev plans/contracts/swap-picker.md`; decision 0122 records the module.

## What it does

The site's code names each **place** a picker goes, since one of its pages draws it. Staff fill the place in from the admin, on a phone if they like: a title, and for each choice a name, a picture (one of the site's own renders, or a photo), a color, up to two short notes and an allergen line. A press, or an arrow key, changes the section to that choice, and a screen reader hears its name, notes and allergens.

- **Each choice's allergen line is a person's words,** and covers everything in what the visitor would get with that choice, not only the swapped part. The module never adds lines together, never takes one away and never guesses. An empty line isn't "none": a picker with one can't go live.
- **A choice may be something else on the site,** such as a dish's version (item references). The editor and "Put it live" then show that thing's own allergen line beside the choice's. They compare nothing: a person does.
- **When that thing changes later** (its module says when, as `dishes` does from 0.1.1), a live picker is flagged in its editor, in the list and under "Needs you" on the Dashboard. It stays up until someone who may put one live looks: "It's still right", or a save, clears it for the thing as it stood on their screen.
- **No field holds an amount or a ratio,** and a body with one is refused.
- **Earlier saves and the trash** (0.1.2, the kernel's hook 15): the editor's History lists the last 50 saves and brings one back, on the site only for someone who may put one live. A choice linked to a dish that comes back other than it is now is flagged for another look, since its allergen line was written for the dish as it was then. A deleted draft waits in Trash for 30 days, and comes back to its place unless the place has a new one.

## Use when / avoid when

- Use when: a page lets visitors pick one of a few choices and see each one's picture and words.
- Use when: each choice has its own allergens, written by a person, that must never go live blank.
- Use when: staff should change the choices with no deploy.
- Avoid when: visitors pick two things at once and something is worked out from the pair: a picker takes one choice.
- Avoid when: the choice is bought. That's `shop`, whose products have kinds of their own.
- Avoid when: it's a dish's own versions, on that dish's page. That's `dishes`.

## What it adds

- **Routes**, under `/api/swap-picker`:
  - public: `GET /pickers/{place}`, the live picker, or `{empty: true}` while the place has none on the site (a draft included), so a page that asks logs no error in the browser; 404 `swap-picker.picker_not_found` for a place the code doesn't name. `picture` has `dishes`' shape, so one component draws both. A live picker is cached for a minute, an empty place not at all;
  - either permission: `GET /admin/pickers` (every place the code names with its picker or none, any picker whose place the code has dropped, and the site's renders and colors) and `POST /admin/pickers/{place}/unpublish`;
  - `swap-picker.picker.manage`: `GET /admin/about?type=&q=&cursor=` (what a choice may be), `PUT /admin/pickers/{place}` (the whole picker, with `version`, 0 at its first save) and `DELETE /admin/pickers/{place}` (a draft, into the trash);
  - `swap-picker.picker.publish`: `POST /admin/pickers/{place}/publish` and `/still-right` (`{version, seen}`, `seen` being each linked choice's thing's `changed` as it was read);
  - refusals: 409 `swap-picker.changed` (with the picker as it is now, or null when it's gone), `swap-picker.live`, `swap-picker.not_live` and, for one restored from the trash, `swap-picker.place_taken`; 403 `swap-picker.needs_publish`; 422 `swap-picker.not_ready` (each thing missing, by choice), `swap-picker.unknown_place`, `.unknown_color`, `.unknown_render`, `.unknown_choice`, `.image_not_found`, `.blink_size`, `.about_not_found` and the schema's own.
- **Public pages:** none. A site's page draws a picker ("Extension points", below).
- **The admin pages**, under the sidebar's Content: `/admin/swap-picker` (each place, where it is and how it stands) and `/admin/swap-picker/:place`, the editor, with the kit's unsaved-changes guard and save conflict. A picker's id in the place's stead goes on to its place, as the trash's links do.
- **Tables:** `swap_picker_picker` and `swap_picker_choice` (migration `swap_picker_0001`, branch `swap-picker`). A choice's photos are placed with `media.use`, so media says where each is and won't delete one in use.
- **Permissions:** `swap-picker.picker.manage` (admin, editor), every draft; `swap-picker.picker.publish`, what's on the site, for owners alone until an owner gives it to a role. Either takes a picker down.
- **Hooks:** lifecycle (`swap-picker.picker`), item references (what a choice is), the site's options, the Dashboard's "Needs you", versions and the trash (0.1.2, hook 15: `swap-picker.picker`, every save of what the editor saves; a deleted picker held for 30 days, its photos with it) and the seed (one live picker with invented words, in the first place the code names, once it gives a render).
- **Events, jobs, notifications, search, server copy of its own:** none.

## Settings and env vars

None. The site's code says where pickers go, in its `app/site/options.py` (hook 12):

```python
from swap_picker.public import Color, Options, Place, Render

OPTIONS: dict[str, object] = {
    "swap-picker": Options(
        places=(Place("base", "the home page, under Pick your base"),),
        colors=(Color("mint", "Mint", "#bfe8d0"),),
        renders=(
            Render("oat-base", "Oat base", "/renders/oat-base.webp", 1200, 900,
                   alt="A round loaf, whole", blink="/renders/oat-base-blink.webp"),
        ),
    ),
}
```

With no `places` there's nothing to fill in. A render takes the fields `dishes` takes, so a site lists its renders once and makes both from them. A color is a name the site's CSS maps to its own token; the hex only paints the admin's swatch.

## Install notes

`mechframe add swap-picker` (it needs the kernel's `0.1.0-dev.28`, and `media` 0.2.15 or later), then the migrations, the options above and a page that draws each place. Give `swap-picker.picker.publish` to a role if someone besides an owner should put pickers live.

## Extension points

- **Web, `@/modules/swap-picker/public`:**
  - `useSwapPicker(place)` draws nothing and answers `{picker, picked, isPending, error, groupProps, choiceProps(choice), panelProps}`. The page spreads the props on its own buttons and panel, and the arrow keys, the focus and what a screen reader hears come with them:

    ```tsx
    const { picker, picked, groupProps, choiceProps, panelProps } = useSwapPicker("base");
    if (!picker || !picked) return null;
    return (
      <>
        <div {...groupProps}>
          {picker.choices.map((choice) => {
            const { ref, ...props } = choiceProps(choice);
            return <button key={choice.id} ref={ref} {...props}>{choice.name}</button>;
          })}
        </div>
        <div {...panelProps}>{picked.allergens.text}</div>
      </>
    );
    ```

    Everything that changes with the choice, its allergen line first, goes inside the panel, or a screen reader won't hear it;
  - `SwapPicker` (`place`, `level` for its heading, `className`), a plain one in the theme's tokens, with `data-color="mint"` on each choice and the panel for the site's CSS to color;
  - the types `LivePicker`, `LiveChoice`, `SwapPicture` and `SwapNote`.
- **Backend, `swap_picker.public`:** `words(db, place)`, every choice with its notes and allergen line, for the server copy of the page that draws it; `picker(db, place)`, as the public read answers it; and `Options`, `Place`, `Color` and `Render`.

## Known limits

- The module makes sure there's an allergen line, not that it's right.
- Two places can say what's in one food: a dish's allergen line and a choice's. The module shows them side by side and says when the dish has changed; a person decides whether both are right.
- Someone could still type an amount into a note.
- The public read is cached for a minute, so a picker taken down can show for up to a minute more.
- One picker for each place, and one choice at a time: no pair of choices, no link that opens the page with one picked, nothing saved for the visitor.
- `SwapPicker` doesn't draw a picture's second frame (`blink`); a page of the site's own can.
- A thing's module that doesn't say when it changed (`Ref.changed`) never flags a picker.
- A new place is a deploy, since a page has to draw it.
- A version is what the editor saves, so bringing one back never puts a picker up or takes it down.

## Source and license

New code for MechFrame, proprietary (decision 0008).
