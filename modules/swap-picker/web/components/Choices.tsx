// The editor's choices (`dev plans/contracts/swap-picker.md` §2), in the order
// the page shows them: each a row with its picture and name, opened to edit,
// moved up or down and removed, from the keyboard and by touch. The first is
// the one picked as the page opens. Where a choice is one of the site's dishes,
// that dish's own allergen line stays in sight beside the choice's: neither is
// worked out from the other.
import { useId, useRef, useState } from "react";

import { Button, Field, Input, TextArea } from "@/kernel";

import type { ColorChoice, RenderChoice, SwapThingType } from "../api";
import { MAX_ALLERGENS, MAX_CHOICES, MAX_HEADING, MAX_NAME, MAX_NOTE, aboutOf, moved, newChoice, type ChoiceForm, type ChoicePart, type Problems } from "../editing";
import { PictureField } from "./PictureField";
import { SwapImage } from "./SwapImage";
import { ThingPicker } from "./ThingPicker";

export type ChoicesProps = {
  choices: readonly ChoiceForm[];
  renders: readonly RenderChoice[];
  colors: readonly ColorChoice[];
  /** The types a choice may be, none while no feature that's on offers any. */
  types: readonly SwapThingType[];
  problems: Problems;
  /** There to read, not to change: every choice stands open, with no button that changes one. */
  readOnly: boolean;
  /** The keys of the choices open to edit. */
  open: ReadonlySet<string>;
  onOpen: (open: ReadonlySet<string>) => void;
  onChange: (choices: ChoiceForm[]) => void;
};

export function Choices({ choices, renders, colors, types, problems, readOnly, open, onOpen, onChange }: ChoicesProps) {
  const id = useId();
  const adder = useRef<HTMLButtonElement>(null);
  const full = choices.length >= MAX_CHOICES;
  function flip(key: string, to: boolean) {
    const next = new Set(open);
    if (to) next.add(key);
    else next.delete(key);
    onOpen(next);
  }
  return (
    <fieldset className="mf-swap-rows">
      <legend>Choices</legend>
      <p className="mf-swap-hint">In the order the page shows them. The first is the one picked as the page opens.</p>
      {choices.length ? (
        <ol aria-label="Choices">
          {choices.map((choice, index) => {
            const called = choice.name.trim() || `Choice ${String(index + 1)}`;
            const isOpen = readOnly || open.has(choice.key);
            const wrong = problems.each[choice.key];
            const parts = `${id}-${choice.key}`;
            const lacks = [choice.picture ? "" : "no picture yet", choice.allergens.text.trim() ? "" : "no allergen line yet"].filter(Boolean);
            return (
              <li key={choice.key} className="mf-swap-item">
                <div className="mf-swap-row">
                  <SwapImage picture={choice.picture?.shown ?? null} />
                  <span className="mf-swap-row-words">
                    <span className="mf-swap-strong">{called}</span>
                    {wrong && !isOpen ? <span className="mf-field-error">Something here needs fixing.</span> : lacks.length ? <span className="mf-swap-hint">{`${index === 0 ? "Picked first. " : ""}Has ${lacks.join(" and ")}.`}</span> : index === 0 ? <span className="mf-swap-hint">Picked first.</span> : null}
                  </span>
                  {readOnly ? null : (
                    <div className="mf-swap-actions">
                      <Button
                        size="small"
                        aria-expanded={isOpen}
                        aria-controls={parts}
                        aria-label={isOpen ? `Close ${called}` : `Edit ${called}`}
                        onClick={() => {
                          flip(choice.key, !isOpen);
                        }}
                      >
                        {isOpen ? "Close" : "Edit"}
                      </Button>
                      <Button
                        size="small"
                        icon="chevron-down"
                        className="mf-swap-up"
                        aria-label={`Move ${called} up`}
                        disabled={index === 0}
                        onClick={() => {
                          onChange(moved(choices, index, index - 1));
                        }}
                      />
                      <Button
                        size="small"
                        icon="chevron-down"
                        aria-label={`Move ${called} down`}
                        disabled={index === choices.length - 1}
                        onClick={() => {
                          onChange(moved(choices, index, index + 1));
                        }}
                      />
                      <Button
                        size="small"
                        icon="close"
                        aria-label={`Remove ${called}`}
                        onClick={() => {
                          onChange(choices.filter((each) => each.key !== choice.key));
                          // The row goes with its button: focus lands on Add, not on nothing.
                          adder.current?.focus();
                        }}
                      />
                    </div>
                  )}
                </div>
                <div id={parts} hidden={!isOpen}>
                  {isOpen ? (
                    <Parts
                      choice={choice}
                      called={called}
                      renders={renders}
                      colors={colors}
                      types={types}
                      wrong={wrong}
                      set={(change) => {
                        onChange(choices.map((each) => (each.key === choice.key ? { ...each, ...change } : each)));
                      }}
                    />
                  ) : null}
                </div>
              </li>
            );
          })}
        </ol>
      ) : null}
      {problems.choices ? (
        <p className="mf-field-error" role="alert">
          {problems.choices}
        </p>
      ) : null}
      {/* Not `disabled` at the limit: focus may be on it. */}
      {readOnly ? null : (
        <Button
          ref={adder}
          icon="plus"
          aria-disabled={full || undefined}
          onClick={() => {
            if (full) return;
            const made = newChoice();
            onChange([...choices, made]);
            flip(made.key, true);
          }}
        >
          Add a choice
        </Button>
      )}
      {full && !readOnly ? <p className="mf-swap-hint">{`A picker holds ${String(MAX_CHOICES)} at most.`}</p> : null}
    </fieldset>
  );
}

type PartsProps = {
  choice: ChoiceForm;
  called: string;
  renders: readonly RenderChoice[];
  colors: readonly ColorChoice[];
  types: readonly SwapThingType[];
  wrong: Partial<Record<ChoicePart, string>> | undefined;
  set: (change: Partial<ChoiceForm>) => void;
};

/** One choice's fields. */
function Parts({ choice, called, renders, colors, types, wrong, set }: PartsProps) {
  const id = useId();
  const [picking, setPicking] = useState(false);
  const { about } = choice;
  return (
    <div className="mf-swap-parts">
      <Field label="Name" hint="Such as: Oat base." error={wrong?.name}>
        <Input
          value={choice.name}
          maxLength={MAX_NAME}
          onChange={(event) => {
            set({ name: event.target.value });
          }}
        />
      </Field>
      <PictureField
        of={called}
        picture={choice.picture}
        renders={renders}
        error={wrong?.picture}
        onChange={(picture) => {
          set({ picture });
        }}
      />
      {colors.length ? (
        <fieldset className="mf-swap-colors">
          <legend className="mf-field-label">Color</legend>
          <div className="mf-swap-swatches">
            {[{ key: "", label: "None", swatch: "" }, ...colors].map((each) => (
              <label key={each.key} className="mf-swap-swatch">
                <input
                  type="radio"
                  name={`${id}-color`}
                  checked={choice.color === each.key}
                  onChange={() => {
                    set({ color: each.key });
                  }}
                />
                <span className="mf-swap-swatch-dot" aria-hidden="true" style={each.swatch ? { background: each.swatch } : undefined} />
                {each.label}
              </label>
            ))}
          </div>
          {wrong?.color ? <p className="mf-field-error">{wrong.color}</p> : null}
        </fieldset>
      ) : null}
      {choice.notes.map((note, index) => {
        const put = (change: Partial<typeof note>) => {
          set({ notes: choice.notes.map((each, at) => (at === index ? { ...each, ...change } : each)) });
        };
        const which = index === 0 ? "First note" : "Second note";
        return (
          <fieldset key={index} className="mf-swap-note-fields">
            <legend className="mf-field-label">{which}</legend>
            <Field label={`${which}'s heading`} hint={index === 0 ? "You can leave it out. Such as: What changes." : "Such as: What it's like."}>
              <Input
                value={note.heading}
                maxLength={MAX_HEADING}
                onChange={(event) => {
                  put({ heading: event.target.value });
                }}
              />
            </Field>
            <Field label={`${which}'s words`} hint="One line. Never how much of anything: this site keeps no amounts." error={index === 0 ? wrong?.notes : undefined}>
              <Input
                value={note.text}
                maxLength={MAX_NOTE}
                onChange={(event) => {
                  put({ text: event.target.value });
                }}
              />
            </Field>
          </fieldset>
        );
      })}
      <fieldset className="mf-swap-note-fields">
        <legend className="mf-field-label">Allergens</legend>
        <Field label="Heading" hint="You can leave it out.">
          <Input
            value={choice.allergens.heading}
            maxLength={MAX_HEADING}
            onChange={(event) => {
              set({ allergens: { ...choice.allergens, heading: event.target.value } });
            }}
          />
        </Field>
        <Field
          label="Allergen line"
          hint="Everything in what someone gets with this choice, not only the part that's swapped: the major nine, plus anything else you flag. People rely on this one."
          error={wrong?.allergens}
        >
          <TextArea
            value={choice.allergens.text}
            rows={3}
            maxLength={MAX_ALLERGENS}
            onChange={(event) => {
              set({ allergens: { ...choice.allergens, text: event.target.value } });
            }}
          />
        </Field>
        {about?.caution ? (
          <div className="mf-swap-beside">
            <p className="mf-swap-hint">{`${about.title ?? "Its dish"}'s own allergen line, to read beside yours. It isn't shown here on the site.`}</p>
            <blockquote className="mf-swap-quote">{about.caution}</blockquote>
          </div>
        ) : null}
      </fieldset>
      {about || types.length ? (
        <div className="mf-swap-about">
          <span className="mf-field-label">What it is on this site</span>
          <p className="mf-swap-hint">
            {about ? aboutWords(about) : "If this choice is something the site shows, such as a dish's version, say which: the page links to it, and you're told when it changes."}
          </p>
          <div className="mf-swap-actions">
            {types.length ? (
              <Button
                size="small"
                aria-label={about ? `Change what ${called} is` : `Say which one ${called} is`}
                onClick={() => {
                  setPicking(true);
                }}
              >
                {about ? "Change" : "Say which one"}
              </Button>
            ) : null}
            {about ? (
              <Button
                size="small"
                aria-label={`Unlink ${called} from ${about.title ?? "it"}`}
                onClick={() => {
                  set({ about: null });
                }}
              >
                Unlink
              </Button>
            ) : null}
          </div>
          {wrong?.about ? (
            <p className="mf-field-error" role="alert">
              {wrong.about}
            </p>
          ) : null}
        </div>
      ) : null}
      {picking ? (
        <ThingPicker
          of={called}
          types={types}
          onPick={(thing) => {
            set({ about: aboutOf(thing) });
            setPicking(false);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </div>
  );
}

/** What a choice is, and how that stands: "Tart, on the site." */
function aboutWords(about: NonNullable<ChoiceForm["about"]>): string {
  if (about.state === "gone") return "What it was has been deleted, so the page links to nothing. Your own words still show.";
  const name = [about.title ?? "Something from a feature that's off", about.line].filter(Boolean).join(", ");
  if (about.state === "hidden") return `${name}. It isn't on the site, so the page doesn't link to it.`;
  return about.changed_since ? `${name}. It has changed since this picker was last approved.` : `${name}.`;
}
