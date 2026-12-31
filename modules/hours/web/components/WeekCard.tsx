// The usual week and its time zone, saved together from one bar. A change keeps the version it
// was begun at, so what somebody else saved meanwhile is never written over.
import { useId, useState } from "react";

import { ApiProblem, Button, Card, Field, SaveBar, Select, UnsavedDialog, failureWords, useUnsavedGuard } from "@/kernel";

import { ADMIN, ALL_DAY, US_ZONES, USUAL, WEEKDAYS, api, here, missing, otherZones, same, wayOf, type HoursAdmin, type Stretch, type Way } from "../api";
import { Stretches } from "./Stretches";

type Written = { zone: string; week: Stretch[][] };
type Draft = Written & { from: Written; version: number };

const NOBODY: Stretch[][] = WEEKDAYS.map(() => []);
const DAYS_OF: Record<Way, () => Stretch[]> = { closed: () => [], hours: () => [USUAL], all: () => [ALL_DAY] };

/** The week as it's kept, or a closed one to begin from, in the reader's own time zone. */
const kept = ({ week, zone }: HoursAdmin): Written => ({ zone: zone || here(), week: week.length === 7 ? week : NOBODY });

function Day({ name, day, wrong, copy, onChange }: { name: string; day: Stretch[]; wrong: string | undefined; copy: (() => void) | undefined; onChange: (day: Stretch[]) => void }) {
  const id = useId();
  const way = wayOf(day);
  const everyDay = copy ? (
    <Button size="small" onClick={copy}>
      Same on every weekday
    </Button>
  ) : null;
  return (
    <li className="mf-hours-day">
      <label htmlFor={`${id}-way`} className="mf-hours-name">
        {name}
      </label>
      <div className="mf-hours-write">
        <Select
          id={`${id}-way`}
          value={way}
          onChange={(event) => {
            onChange(DAYS_OF[event.target.value as Way]());
          }}
        >
          <option value="closed">Closed</option>
          <option value="hours">Open</option>
          <option value="all">Open 24 hours</option>
        </Select>
        {way === "hours" ? (
          <Stretches of={name} day={day} invalid={wrong !== undefined} describedBy={wrong === undefined ? undefined : `${id}-wrong`} onChange={onChange}>
            {everyDay}
          </Stretches>
        ) : (
          everyDay
        )}
        {wrong === undefined ? null : (
          <p id={`${id}-wrong`} role="alert" className="mf-field-error">
            {wrong}
          </p>
        )}
      </div>
    </li>
  );
}

export function WeekCard({ page, onSaved, onStale }: { page: HoursAdmin; onSaved: (page: HoursAdmin | undefined, said: string) => void; onStale: () => void }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<string, readonly string[]>>>({});
  const [whole, setWhole] = useState("");
  const now = kept(page);
  const { zone, week } = draft ?? now;
  const changes = draft === null ? 0 : draft.week.filter((day, at) => !same(day, draft.from.week[at])).length + (draft.zone === draft.from.zone ? 0 : 1);
  const isNew = page.week.length === 0;

  const write = (change: Partial<Written>) => {
    setDraft((held) => ({ ...(held ?? { ...now, from: now, version: page.version }), ...change }));
  };
  const put = (at: number, day: Stretch[]) => {
    write({ week: week.map((each, number) => (number === at ? day : each)) });
    setErrors({});
  };
  const forget = () => {
    setDraft(null);
    setErrors({});
    setWhole("");
  };
  /** Saves it; why not, in words, or null once it is. */
  const save = async (): Promise<string | null> => {
    if (draft === null) return null;
    const gaps = Object.fromEntries(draft.week.flatMap((day, at) => (missing(day) ? [[`week.${String(at)}`, [missing(day)]]] : [])));
    if (Object.keys(gaps).length > 0) {
      setErrors(gaps);
      return "A time is missing.";
    }
    setSaving(true);
    setErrors({});
    setWhole("");
    try {
      const { from, version } = draft;
      const body = { version, ...(isNew || draft.zone !== from.zone ? { zone: draft.zone } : {}), ...(isNew || !same(draft.week, from.week) ? { week: draft.week } : {}) };
      const { data } = await api.PUT(ADMIN, { body });
      setDraft(null);
      onSaved(data, "Your hours are on the site.");
      return null;
    } catch (error) {
      const crossed = error instanceof ApiProblem && error.code === "kernel.settings_conflict";
      const said = crossed ? "Someone else changed these just now. Discard yours to see theirs, then change it again." : failureWords(error);
      if (crossed) onStale();
      const fields = error instanceof ApiProblem && !crossed ? error.errors : {};
      setErrors(fields);
      setWhole(Object.keys(fields).some((field) => /^(zone|week\.\d)$/.test(field)) ? "" : said);
      return said;
    } finally {
      setSaving(false);
    }
  };
  const guard = useUnsavedGuard(changes > 0, save);
  const [monday = []] = week;
  return (
    <Card title="The week" description="Your usual hours. Past midnight is fine: 6 PM to 2 AM belongs to the day it starts on.">
      <ul className="mf-hours-days">
        {WEEKDAYS.map((name, at) => (
          <Day
            key={name}
            name={name}
            day={week[at] ?? []}
            wrong={errors[`week.${String(at)}`]?.join(" ")}
            copy={
              at === 0 && monday.length > 0 && !missing(monday)
                ? () => {
                    write({ week: week.map((day, number) => (number < 5 ? monday : day)) });
                  }
                : undefined
            }
            onChange={(day) => {
              put(at, day);
            }}
          />
        ))}
      </ul>
      <Field label="Time zone" hint="Where the place is, not where you are." error={errors.zone}>
        <Select
          value={zone}
          onChange={(event) => {
            write({ zone: event.target.value });
          }}
        >
          <optgroup label="United States">
            {US_ZONES.map(([value, words]) => (
              <option key={value} value={value}>
                {words}
              </option>
            ))}
          </optgroup>
          <optgroup label="Everywhere">
            {otherZones(zone).map((value) => (
              <option key={value} value={value}>
                {value.replaceAll("_", " ")}
              </option>
            ))}
          </optgroup>
        </Select>
      </Field>
      {whole ? (
        <p role="alert" className="mf-field-error">
          {whole}
        </p>
      ) : null}
      <SaveBar changes={changes} saving={saving} onSave={() => void save()} onDiscard={forget} />
      <UnsavedDialog guard={guard} what="The week" />
    </Card>
  );
}
