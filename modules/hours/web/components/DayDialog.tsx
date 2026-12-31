// A day, or a run of days, that isn't like the week: added, from nothing or from a holiday
// nobody has answered, changed, or taken away.
import { useId, useState, type RefObject, type SubmitEvent } from "react";

import { ApiProblem, Button, DatePicker, Dialog, Field, Input, Select, failureWords } from "@/kernel";

import { DAY, DAYS, USUAL, api, missing, type DaySave, type DayView, type HoursAdmin, type Kind, type Stretch } from "../api";
import { Stretches } from "./Stretches";

/** Someone else got there first: what this was opened from is out of date. */
const STALE = ["hours.changed", "hours.day_not_found"];

export function DayDialog({
  day,
  start,
  returnTo,
  onDone,
  onStale,
  onClose,
}: {
  /** The one to change; none, and it's a new one. */
  day?: DayView | undefined;
  /** For a new one, the holiday it answers. */
  start?: { on: string; name: string } | undefined;
  /** Where the focus goes when what this was opened from has gone. */
  returnTo: RefObject<HTMLElement | null>;
  /** It's done: the page as it now stands, and words for a note. */
  onDone: (page: HoursAdmin | undefined, said: string) => void;
  /** The list is to be read again. What's written here stays. */
  onStale: () => void;
  onClose: () => void;
}) {
  const id = useId();
  const [kind, setKind] = useState<Kind>(day?.kind ?? (start ? "hours" : "closed"));
  const [first, setFirst] = useState(day?.first ?? start?.on ?? "");
  const [last, setLast] = useState(day && day.last !== day.first ? day.last : "");
  const [hours, setHours] = useState<Stretch[]>(day?.hours.length ? day.hours : [USUAL]);
  const [name, setName] = useState(day?.name ?? start?.name ?? "");
  const [note, setNote] = useState(day?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<string, readonly string[]>>>({});
  const [whole, setWhole] = useState("");

  const run = async (ask: () => Promise<{ data?: HoursAdmin }>, said: string) => {
    setBusy(true);
    setErrors({});
    setWhole("");
    try {
      onDone((await ask()).data, said);
    } catch (error) {
      if (error instanceof ApiProblem && STALE.includes(error.code)) onStale();
      const fields = error instanceof ApiProblem ? error.errors : {};
      setErrors(fields);
      setWhole(["first", "last", "hours"].some((field) => fields[field]) ? "" : failureWords(error));
      setBusy(false);
    }
  };
  const save = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const gap = kind === "hours" ? missing(hours) : "";
    if (!first || gap) {
      setErrors({ ...(first ? {} : { first: ["Pick a day."] }), ...(gap ? { hours: [gap] } : {}) });
      return;
    }
    const body: DaySave = { first, last: last || first, kind, hours: kind === "hours" ? hours : [], name, note };
    if (day === undefined) void run(() => api.POST(DAYS, { body }), "It's on the Hours page.");
    else void run(() => api.PUT(DAY, { params: { path: { day_id: day.id } }, body: { ...body, version: day.version } }), "It's changed.");
  };
  const hoursError = errors.hours?.join(" ");
  return (
    <Dialog title={day ? "Change this day" : "Add a day"} returnTo={returnTo} onClose={onClose}>
      <form className="mf-hours-form" noValidate onSubmit={save}>
        <Field label="That day it's">
          <Select
            value={kind}
            onChange={(event) => {
              setKind(event.target.value as Kind);
            }}
          >
            <option value="closed">Closed</option>
            <option value="hours">Open at other times</option>
            <option value="usual">Open as usual</option>
          </Select>
        </Field>
        {kind === "hours" ? (
          <div role="group" aria-labelledby={`${id}-hours`} className="mf-hours-group">
            <span id={`${id}-hours`} className="mf-field-label">
              From and to
            </span>
            <Stretches of="That day" day={hours} invalid={Boolean(hoursError)} describedBy={hoursError ? `${id}-wrong` : undefined} onChange={setHours} />
            {hoursError ? (
              <p id={`${id}-wrong`} role="alert" className="mf-field-error">
                {hoursError}
              </p>
            ) : null}
          </div>
        ) : null}
        <DatePicker label="Day" plain required value={first} onChange={setFirst} error={errors.first} />
        <DatePicker label="Last day" plain hint="For more than one day in a row." value={last} onChange={setLast} error={errors.last} />
        <Field label="What it is" hint="Such as Thanksgiving, or Summer hours.">
          <Input
            value={name}
            maxLength={80}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </Field>
        <Field label="Anything to add" hint="A line beside it on the site.">
          <Input
            value={note}
            maxLength={200}
            onChange={(event) => {
              setNote(event.target.value);
            }}
          />
        </Field>
        {whole ? (
          <p className="mf-dialog-error" role="alert">
            {whole}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          {day === undefined ? null : (
            <Button disabled={busy} onClick={() => void run(() => api.DELETE(DAY, { params: { path: { day_id: day.id } } }), "It's off the list. That day is like the week again.")}>
              Take it away
            </Button>
          )}
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {day === undefined ? "Add it" : "Save"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
