// The editor's two ordered lists (`dev plans/contracts/dishes.md` §2): what's in
// the dish, each part with the job it does and its own picture, and the versions
// that exist, each with what it changes. Each row is added, moved and removed
// from the keyboard and by touch.
import { useRef, type ReactNode } from "react";

import { Button, Field, Input } from "@/kernel";

import type { RenderChoice } from "../api";
import { MAX_CHANGE, MAX_JOB, MAX_NAME, MAX_PARTS, MAX_VERSIONS, moved, newKey, type PartForm, type VersionForm } from "../editing";
import { PictureField } from "./PictureField";

type RowsProps<T extends { key: string; name: string }> = {
  title: string;
  hint: string;
  /** One of them, in a button's words: "part". */
  noun: string;
  items: readonly T[];
  most: number;
  error?: string | undefined;
  onChange: (items: T[]) => void;
  add: () => T;
  children: (item: T, set: (change: Partial<T>) => void) => ReactNode;
};

function Rows<T extends { key: string; name: string }>({ title, hint, noun, items, most, error, onChange, add, children }: RowsProps<T>) {
  const adder = useRef<HTMLButtonElement>(null);
  return (
    <fieldset className="mf-dishes-rows">
      <legend>{title}</legend>
      <p className="mf-dishes-hint">{hint}</p>
      {items.length ? (
        <ol aria-label={title}>
          {items.map((item, index) => {
            const called = item.name.trim() || `${noun} ${String(index + 1)}`;
            return (
              <li key={item.key} className="mf-dishes-item">
                {children(item, (change) => {
                  onChange(items.map((each) => (each.key === item.key ? { ...each, ...change } : each)));
                })}
                <div className="mf-dishes-actions">
                  <Button
                    size="small"
                    icon="chevron-down"
                    className="mf-dishes-up"
                    aria-label={`Move ${called} up`}
                    disabled={index === 0}
                    onClick={() => {
                      onChange(moved(items, index, index - 1));
                    }}
                  />
                  <Button
                    size="small"
                    icon="chevron-down"
                    aria-label={`Move ${called} down`}
                    disabled={index === items.length - 1}
                    onClick={() => {
                      onChange(moved(items, index, index + 1));
                    }}
                  />
                  <Button
                    size="small"
                    icon="close"
                    aria-label={`Remove ${called}`}
                    onClick={() => {
                      onChange(items.filter((each) => each.key !== item.key));
                      // The row goes with its button: focus lands on Add, not on nothing.
                      adder.current?.focus();
                    }}
                  >
                    Remove
                  </Button>
                </div>
              </li>
            );
          })}
        </ol>
      ) : null}
      {error ? (
        <p className="mf-field-error" role="alert">
          {error}
        </p>
      ) : null}
      {/* Not `disabled` at the limit: focus may be on it. */}
      <Button
        ref={adder}
        icon="plus"
        aria-disabled={items.length >= most || undefined}
        onClick={() => {
          if (items.length < most) onChange([...items, add()]);
        }}
      >
        {`Add a ${noun}`}
      </Button>
      {items.length >= most ? <p className="mf-dishes-hint">{`A dish holds ${String(most)} at most.`}</p> : null}
    </fieldset>
  );
}

export function Parts({ parts, renders, error, onChange }: { parts: readonly PartForm[]; renders: readonly RenderChoice[]; error?: string | undefined; onChange: (parts: PartForm[]) => void }) {
  return (
    <Rows
      title="What's in it"
      hint="Each part and the job it does, in the order the page shows them. Never how much of it: this site keeps no amounts."
      noun="part"
      items={parts}
      most={MAX_PARTS}
      error={error}
      onChange={onChange}
      add={() => ({ key: newKey(), name: "", job: "", picture: null })}
    >
      {(part, set) => (
        <>
          <Field label="Part">
            <Input
              value={part.name}
              maxLength={MAX_NAME}
              onChange={(event) => {
                set({ name: event.target.value });
              }}
            />
          </Field>
          <Field label="Its job" hint="Such as: brings the crunch.">
            <Input
              value={part.job}
              maxLength={MAX_JOB}
              onChange={(event) => {
                set({ job: event.target.value });
              }}
            />
          </Field>
          <PictureField
            of={part.name.trim() || "this part"}
            picture={part.picture}
            renders={renders}
            onChange={(picture) => {
              set({ picture });
            }}
          />
        </>
      )}
    </Rows>
  );
}

export function Versions({ versions, error, onChange }: { versions: readonly VersionForm[]; error?: string | undefined; onChange: (versions: VersionForm[]) => void }) {
  return (
    <Rows
      title="Versions"
      hint="The versions that exist, and what each one changes. To call one something else, rename it here: what points at it keeps working."
      noun="version"
      items={versions}
      most={MAX_VERSIONS}
      error={error}
      onChange={onChange}
      add={() => ({ key: newKey(), id: null, name: "", change: "" })}
    >
      {(version, set) => (
        <>
          <Field label="Version" hint="Such as: Dairy-free.">
            <Input
              value={version.name}
              maxLength={MAX_NAME}
              onChange={(event) => {
                set({ name: event.target.value });
              }}
            />
          </Field>
          <Field label="What changes">
            <Input
              value={version.change}
              maxLength={MAX_CHANGE}
              onChange={(event) => {
                set({ change: event.target.value });
              }}
            />
          </Field>
        </>
      )}
    </Rows>
  );
}
