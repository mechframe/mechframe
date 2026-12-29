// Who made a beat, and each one's share of the writing (`dev plans/contracts/licensing.md`
// §3): the agreement prints them, and they have to make 100. Printed, never paid.
import { Button, Field, Input } from "@/kernel";

import { MAX_MAKERS, MAX_NAME, TOO_MANY_MAKERS, newMaker, total, type Maker, type Problems } from "../editing";

export function MakersField({ makers, onChange, checked, error }: { makers: readonly Maker[]; onChange: (makers: Maker[]) => void; checked: Problems; error?: string | undefined }) {
  function set(key: string, now: Partial<Maker>) {
    onChange(makers.map((each) => (each.key === key ? { ...each, ...now } : each)));
  }
  return (
    <fieldset className="mf-licensing-set">
      <legend className="mf-licensing-legend">Who made it</legend>
      <p className="mf-licensing-hint">Each one&rsquo;s share of the writing. The agreement prints them; nobody is paid from here.</p>
      {error ? <p className="mf-field-error">{error}</p> : null}
      {makers.map((each, at) => (
        <div key={each.key} className="mf-licensing-maker" role="group" aria-label={`Maker ${String(at + 1)}`}>
          <Field label="Name" error={checked.maker?.[each.key]?.name}>
            <Input
              value={each.name}
              maxLength={MAX_NAME}
              onChange={(event) => {
                set(each.key, { name: event.target.value });
              }}
            />
          </Field>
          <Field label="Share, %" error={checked.maker?.[each.key]?.share}>
            <Input
              value={each.share}
              inputMode="numeric"
              maxLength={3}
              onChange={(event) => {
                set(each.key, { share: event.target.value });
              }}
            />
          </Field>
          <Button
            size="small"
            aria-label={`Remove ${each.name.trim() || `maker ${String(at + 1)}`}`}
            onClick={() => {
              onChange(makers.filter((one) => one.key !== each.key));
            }}
          >
            Remove
          </Button>
        </div>
      ))}
      <div className="mf-licensing-row">
        <Button
          size="small"
          icon="plus"
          disabled={makers.length >= MAX_MAKERS}
          onClick={() => {
            const left = 100 - total(makers);
            onChange([...makers, newMaker(left > 0 ? String(left) : "")]);
          }}
        >
          Add a maker
        </Button>
        {makers.length > 0 ? <span className="mf-licensing-hint">{total(makers)}% of 100%</span> : null}
        {makers.length >= MAX_MAKERS ? <span className="mf-licensing-hint">{TOO_MANY_MAKERS}</span> : null}
      </div>
    </fieldset>
  );
}
