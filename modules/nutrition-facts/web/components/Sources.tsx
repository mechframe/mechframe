// Where the numbers came from, one source or two: its kind, its name, and its
// link and day if it has them. A new one's kind is for the person to pick: one
// picked for them could go on the site as "A lab's analysis" for numbers no lab saw.
import { Button, DatePicker, Field, Input, Select } from "@/kernel";

import type { SourceKind } from "../api";
import { KINDS, MAX_SOURCES, MAX_SOURCE_NAME, type SourceForm } from "../editing";

export type SourcesProps = {
  sources: readonly SourceForm[];
  error: string | undefined;
  /** Someone may change them: Add and Remove show. */
  edits: boolean;
  onChange: (sources: SourceForm[]) => void;
};

const NEW: SourceForm = { kind: "", name: "", url: "", date: "" };

export function Sources({ sources, error, edits, onChange }: SourcesProps) {
  function set(index: number, change: Partial<SourceForm>) {
    onChange(sources.map((each, at) => (at === index ? { ...each, ...change } : each)));
  }
  return (
    <div className="mf-nutrition-part">
      <h2 className="mf-nutrition-part-title">Where the numbers came from</h2>
      <p className="mf-nutrition-hint">Visitors see each source&rsquo;s name under the panel. With a food database, every number is marked as an estimate.</p>
      {sources.map((source, index) => {
        const place = sources.length > 1 ? ` ${String(index + 1)}` : "";
        return (
          <div key={index} className="mf-nutrition-source" role="group" aria-label={`Source${place}`}>
            <Field label="Kind">
              <Select
                value={source.kind}
                onChange={(event) => {
                  set(index, { kind: event.target.value as SourceKind | "" });
                }}
              >
                <option value="">Choose one</option>
                {Object.entries(KINDS).map(([kind, words]) => (
                  <option key={kind} value={kind}>
                    {words}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Name" hint="Such as the lab and its report, or the product.">
              <Input
                value={source.name}
                maxLength={MAX_SOURCE_NAME}
                onChange={(event) => {
                  set(index, { name: event.target.value });
                }}
              />
            </Field>
            <Field label="Link (optional)" hint="Starts with https://">
              <Input
                type="url"
                inputMode="url"
                value={source.url}
                maxLength={500}
                onChange={(event) => {
                  set(index, { url: event.target.value });
                }}
              />
            </Field>
            <DatePicker
              plain
              label="Date (optional)"
              hint="The day the numbers were taken."
              value={source.date}
              onChange={(value) => {
                set(index, { date: value });
              }}
            />
            {edits ? (
              <Button
                size="small"
                aria-label={`Remove source${place}`}
                onClick={() => {
                  onChange(sources.filter((_each, at) => at !== index));
                }}
              >
                Remove
              </Button>
            ) : null}
          </div>
        );
      })}
      {error ? <p className="mf-field-error">{error}</p> : null}
      {edits && sources.length < MAX_SOURCES ? (
        <Button
          size="small"
          icon="plus"
          onClick={() => {
            onChange([...sources, NEW]);
          }}
        >
          {sources.length === 0 ? "Add a source" : "Add a second source"}
        </Button>
      ) : null}
    </div>
  );
}
