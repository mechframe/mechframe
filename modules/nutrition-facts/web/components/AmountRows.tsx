// The nutrients as the editor lists them: each one's amount as typed, in its
// own unit, and, once there's one, whether it's an estimate, which it is until
// someone says it isn't. Set in under what it's a part of, as the label sets it.
import { useId } from "react";

import { Input } from "@/kernel";

import type { Nutrient } from "../api";
import { valueOf, type Form, type FormField, type ValueForm } from "../editing";

export type AmountRowsProps = {
  nutrients: readonly Nutrient[];
  form: Form;
  /** A food database is a source, so each is an estimate whatever its box says. */
  allEstimated: boolean;
  errorOf: (field: FormField) => string | undefined;
  onChange: (key: string, value: ValueForm) => void;
};

export function AmountRows({ nutrients, form, allEstimated, errorOf, onChange }: AmountRowsProps) {
  const id = useId();
  return (
    <ul className="mf-nutrition-amounts">
      {nutrients.map((each) => {
        const held = valueOf(form, each.key);
        const error = errorOf(`value.${each.key}`);
        const control = `${id}-${each.key}`;
        return (
          <li key={each.key} className="mf-nutrition-entry" data-level={each.level}>
            <label htmlFor={control} className="mf-nutrition-entry-name">
              {each.name} {each.unit ? <span className="mf-nutrition-hint">({each.unit})</span> : null}
            </label>
            <Input
              id={control}
              className="mf-nutrition-entry-input"
              inputMode="decimal"
              autoComplete="off"
              value={held.text}
              maxLength={12}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${control}-error` : undefined}
              onChange={(event) => {
                onChange(each.key, { ...held, text: event.target.value });
              }}
            />
            {held.text.trim() ? (
              <label className="mf-nutrition-check">
                <input
                  type="checkbox"
                  checked={allEstimated || held.estimated}
                  disabled={allEstimated}
                  aria-label={`${each.name} is an estimate`}
                  onChange={(event) => {
                    onChange(each.key, { ...held, estimated: event.target.checked });
                  }}
                />
                Estimate
              </label>
            ) : null}
            {error ? (
              <p id={`${control}-error`} className="mf-field-error mf-nutrition-entry-error">
                {error}
              </p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
