// Where the place is and what kind it is, for the Hours page and for search engines.
import { useState, type SubmitEvent } from "react";

import { ApiProblem, Button, Dialog, Field, Input, Select, failureWords } from "@/kernel";

import { ADMIN, KINDS, api, type HoursAdmin, type Place } from "../api";

const LINES = [
  { field: "name", label: "Its name", hint: "Leave it empty for the site's own name.", most: 120, complete: "organization" },
  { field: "street", label: "Street address", hint: "It's shown on the site, so leave it empty if it's your home.", most: 200, complete: "street-address" },
  { field: "city", label: "City", most: 100, complete: "address-level2" },
  { field: "region", label: "State", most: 100, complete: "address-level1" },
  { field: "postal_code", label: "ZIP code", most: 20, complete: "postal-code" },
  { field: "country", label: "Country", hint: "Two letters: US, CA, GB.", most: 2, complete: "country" },
  { field: "phone", label: "Phone number", most: 40, complete: "tel" },
] as const;

export function PlaceDialog({ page, onDone, onClose }: { page: HoursAdmin; onDone: (page: HoursAdmin | undefined, said: string) => void; onClose: () => void }) {
  // As it stood when this opened: the server keeps what somebody else changed since.
  const [version] = useState(page.version);
  const [place, setPlace] = useState(page.place);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const said = (field: keyof Place): readonly string[] | undefined => (error instanceof ApiProblem ? error.errors[`place.${field}`] : undefined);
  const save = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.PUT(ADMIN, { body: { version, place } });
      onDone(data, "It's on the Hours page, and search engines get it the next time they look.");
    } catch (caught) {
      setError(caught);
      setBusy(false);
    }
  };
  const named = said("country") ?? LINES.map(({ field }) => said(field)).find(Boolean);
  return (
    <Dialog title="The place" onClose={onClose}>
      <form className="mf-hours-form" noValidate onSubmit={(event) => void save(event)}>
        <Field label="What it is" hint="Search engines show it in the right searches.">
          <Select
            value={place.kind}
            onChange={(event) => {
              setPlace({ ...place, kind: event.target.value as Place["kind"] });
            }}
          >
            {Object.entries(KINDS).map(([kind, words]) => (
              <option key={kind} value={kind}>
                {words}
              </option>
            ))}
          </Select>
        </Field>
        {LINES.map(({ field, label, most, complete, ...more }) => (
          <Field key={field} label={label} hint={"hint" in more ? more.hint : undefined} error={field === "country" && said(field) ? "Two letters, such as US." : said(field)}>
            <Input
              value={place[field]}
              maxLength={most}
              autoComplete={complete}
              inputMode={field === "phone" ? "tel" : undefined}
              onChange={(event) => {
                const typed = event.target.value;
                setPlace({ ...place, [field]: field === "country" ? typed.toUpperCase() : typed });
              }}
            />
          </Field>
        ))}
        {error && !named ? (
          <p className="mf-dialog-error" role="alert">
            {failureWords(error)}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
