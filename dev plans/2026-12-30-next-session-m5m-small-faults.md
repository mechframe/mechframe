# Main lane (M5m): small faults, then the owner's pick

Written 2026-12-30 at M5l's close.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its `docs/HANDOFF.md`; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Staging's Stripe takes real money.** Never place an order or a refund, and never press Open it: the owner does all three.
- Never type a key for the owner or ask for one in chat. Never sign up, seed or list variables on staging.
- **What changes how a page looks lands only after VM Website measures it.** Each merge has the owner's yes, asked with each option's pros and cons.
- **A public GitHub reply needs the owner's yes for that PR.** Resolve a review's thread by its id, and give the reason in the commit.

## 3. The state (2026-12-30: check it first)

- **`main`:** a0b4ec87 (#351) when this was written. Kernel `0.1.0-dev.15`, SPEC 1.9.
- **The beat store is built** (licensing 0.1.3). It waits for a lawyer's agreements and for the owner to put it on vybesite.com.
- **Staging** runs `main` at 33546a01.

## 4. The job, in order

1. **What VM Website sends,** whenever it comes: a failing test first.
2. **Small faults, if the owner said yes** (asked in the project chat, 2026-12-30: look there first). Each was read in the code that day, none reproduced yet. See each fail in a test, then fix them in small PRs, one subject each:
   - "Use theirs" for every field leaves the question open: `if (sent.length === 0) return onto;` in blog's `AdminPost.tsx`, discography's `AdminRelease.tsx` and `AdminTracks.tsx`, and pages' `AdminPage.tsx` never calls `setConflict(null)`, as the other nine editors do (#337, #342);
   - Settings says "Choose which values to keep", and audio-player, campaigns, contact, portfolio, roster and social draw no choice. Licensing's section does (`LicensingSettings.tsx`);
   - shop drops a product's tags past `MAX_TAGS` without a word (`tagsFrom` in `editing.ts`);
   - "Load more" says nothing when it fails, in shop's lists and other modules'. The beat store's does (`Beats.tsx`);
   - downloads' part of the account shows nothing while it loads or when it fails, and its `KeyPage.tsx` puts a second `<main>` on the page;
   - audio-player, community and embeds read tokens some themes don't have (`ONLY_IN_SOME` in `tests/test_themes.py`).
3. **These change a look, so ask first:** shop's product link is 18 px tall; the accent pill's contrast is low in Machined Light; the kit's note with a button is squeezed on a phone.
4. **Then the owner's pick** from `docs/plans/module-roadmap.md`.

## 5. Ask the owner, don't decide

- The questions in `docs/HANDOFF.md`, and any change to the three licenses, their prices or what they allow.

## 6. Environment and traps

- Python by path, `C:\DEV\AI-DevKit\.venv\Scripts\python.exe -m …`, with `MECHFRAME_REQUIRE_DB=1`: without it a busy PC skips every database test and pytest still passes.
- Vitest: `node node_modules/vitest/vitest.mjs run <paths> --pool=threads --maxWorkers=2`.
- Before a push: the changed modules' tests, `tests/`, `kernel/tests/contract/`, lint and types; then `python -m tools.updates --since origin/main` and each generator's `--check` (`docs/COMMANDS.md`).
- `web/schema.ts` files show as changed after `npm run api:types`: line endings only, don't commit those.
- A worktree's browser tests need a throwaway config (`CLAUDE.md`, "Two lanes"). One run at a time on this PC.

## 7. IDs

- Decisions 0119 and 0120 are free. Past those, read `docs/decisions/` on `main` and in the open PRs. PR numbers come from GitHub just before each push.

## 8. Promotion candidates (the owner approves)

- What a buyer is shown beside an agreement comes from the agreement's own answer (`stripe-shop-fulfillment`).
- A dialog opened by a slow answer counts its turns, so a closed one stays closed (`verify-real-pass`).
- A review bot's green check may be a skip: read which commit it reviewed (`git-and-ci-traps`).

## Result (2026-12-30)

The owner's yes came the same day ("Fix them next"), with three more VM Website found while drawing Undo and trash. Each was seen failing in a test before its fix; one PR, a commit for each. The checks moved the write-up:

- **"Use theirs"** already closed the question when it was picked for every field. It stayed open when their words were typed into the form and Save was pressed: the same line, in the same four editors.
- **Settings' choice** was missing in five sections, not six: social's saves alone and says so itself. Settings' own sentence beside the choice said to reload; it says to choose now. `tests/test_settings_sections.py` holds every section to it.
- **"Load more"** took every row away and blamed the whole list in 34 of 42 lists. Five kept the rows and blamed the whole list, and three said nothing at all: Trash, an editor's History, and a conversation's Earlier messages. `tests/test_next_page_words.py` holds whatever asks for a next page.
- **downloads'** part of the account did say when it failed. It was blank only while it loaded.
- **`ONLY_IN_SOME`** is gone: a stylesheet reads only what every theme defines, or has a fallback.
- **The three more:** an empty table's words touched a flush card's edge; the newsletter's five dialogs had their buttons the other way round; History's refusal said "Here is how it reads now." with nothing after it.

**Seen, not touched:** contact's "Delete this message?" and media's delete dialogs have their buttons the other way round too. VM Website's boards draw those pages, so they wait for its measure. Blog's post editor scrolls 2 px sideways at 390 px, before these fixes and after.

**Fixed after it** (the owner's yes, the same day): both of those. media's were its two questions about something typed, not a delete: media asks nothing before one. The blog's editor slid on a computer too, its cards 46px wider than their column.

**The last of the buttons** (the owner's yes, the same day): Moderation's Ban and Filters, a person's roles, a role's editor and media's image picker. With them, three things in Trash and History that didn't match their drawings: a kind's weight in Trash, its empty state's box, and History's type and notes inside a card.
