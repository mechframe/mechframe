/**
 * A day, or a day and a time, picked from a few plain choices or typed
 * (decision 0158; `dev plans/contracts/date-picker.md`).
 *
 *     <DatePicker time ahead label="Goes live at" value={at} onChange={setAt} />
 *
 * - **Plain choices** first: "Tomorrow at 9 AM", "Friday at 9 AM", "Monday at
 *   9 AM"; "Today" and "Yesterday" for a day something happened.
 * - The browser's own field under them, for any other.
 * - Then **the whole of it in words**, the weekday with it, and for a time
 *   **whose it is**: "Friday, January 1, 2027 at 9:00 AM, in your own time,
 *   Eastern Standard Time." A time zone is said even before one is picked.
 *
 * `value` is what the browser's field holds, in the reader's own time:
 * "2027-01-02T09:00", or "2027-01-02" for a day, "" for none. `isoOf` and
 * `localOf` take it to a moment and back.
 *
 * `onChange` is given only what can be used. What can't be, a time gone by where
 * only one ahead will do (`ahead`), or one the clocks skip in the spring, stays
 * in the field with the reason under it, and the page is given "" and that
 * reason: its button waits, as it does for a field left empty. A page that may
 * be left without a time asks for the reason too, so as not to take one it
 * can't use for none.
 */
import { useEffect, useState, type ReactNode } from "react";

import { Chip } from "./Pill";
import { Field, Input, type FieldProps } from "./Field";

export type DatePickerProps = {
  label: ReactNode;
  /** "2027-01-02T09:00" with `time`, "2027-01-02" without; "" for none. */
  value: string;
  /** What's picked, or "" with why it can't be used. */
  onChange: (value: string, problem: string) => void;
  /** With a time of day, in the reader's own time zone. */
  time?: boolean;
  /** Only a time still to come will do: something is to go out then. */
  ahead?: boolean;
  /** The plain choices are left out: a field a page has many of. */
  plain?: boolean;
  hint?: ReactNode;
  error?: FieldProps["error"];
  id?: string;
  /** The form wants one: a screen reader says so. */
  required?: boolean;
  disabled?: boolean;
};

const pad = (n: number) => String(n).padStart(2, "0");
const dayOf = (at: Date) => `${String(at.getFullYear()).padStart(4, "0")}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`;

/** A moment as the field holds it, in the reader's own time: "2027-01-02T09:00"; "" for none. */
export function localOf(iso: string | null | undefined): string {
  if (!iso) return "";
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : `${dayOf(at)}T${pad(at.getHours())}:${pad(at.getMinutes())}`;
}

/** What the field holds as a moment, for the server; null for none. */
export function isoOf(local: string): string | null {
  if (!local) return null;
  const at = new Date(local);
  return Number.isNaN(at.getTime()) ? null : at.toISOString();
}

/** Why a time can't be used, or "". Exported for the page that asks for two and checks them together. */
export function timeProblem(local: string, ahead = false, now: Date = new Date()): string {
  const iso = isoOf(local);
  if (!local || iso === null) return "";
  // A time the clocks skip is read an hour on, so it doesn't come back as it was typed.
  if (localOf(iso) !== local.slice(0, 16)) return "That time doesn't exist on that day: the clocks change then.";
  return ahead && Date.parse(iso) <= now.getTime() ? "That's already gone by. Pick a time still to come." : "";
}

type Choice = { words: string; value: string };

/** The choices as it is `now`: three or four, the nearest first. */
export function choicesAt(now: Date, time: boolean): Choice[] {
  const day = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
  if (!time) {
    return [
      { words: "Today", value: dayOf(day(0)) },
      { words: "Yesterday", value: dayOf(day(-1)) },
    ];
  }
  const found: Choice[] = [];
  // Half an hour is the least that's any use.
  if (now.getHours() * 60 + now.getMinutes() < 16.5 * 60) found.push({ words: "Today at 5 PM", value: `${dayOf(day(0))}T17:00` });
  found.push({ words: "Tomorrow at 9 AM", value: `${dayOf(day(1))}T09:00` });
  const named = [
    { weekday: 5, words: "Friday at 9 AM" },
    { weekday: 1, words: "Monday at 9 AM" },
  ]
    .map(({ weekday, words }) => ({ words, days: (weekday - now.getDay() + 7) % 7 || 7 }))
    // Tomorrow is said once. A week from today would be taken for today.
    .filter(({ days }) => days > 1 && days < 7)
    .sort((one, other) => one.days - other.days);
  for (const { words, days } of named) found.push({ words, value: `${dayOf(day(days))}T09:00` });
  return found;
}

/** The time zone's name on that day: "Eastern Standard Time". */
function zoneAt(at: Date): string {
  return new Intl.DateTimeFormat("en-US", { timeZoneName: "long" }).formatToParts(at).find((part) => part.type === "timeZoneName")?.value ?? "";
}

/** What's picked, in full. */
function said(value: string, time: boolean): string {
  // A day alone is noon's, so no time zone moves it to the one before.
  const at = new Date(time ? value : `${value}T12:00`);
  if (!value || Number.isNaN(at.getTime())) return time ? `In your own time, ${zoneAt(new Date())}.` : "";
  const day = at.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  if (!time) return `${day}.`;
  return `${day} at ${at.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}, in your own time, ${zoneAt(at)}.`;
}

export function DatePicker({ label, value, onChange, time = false, ahead = false, plain = false, hint, error, id, required, disabled }: DatePickerProps) {
  const [typed, setTyped] = useState(value);
  const [now, setNow] = useState(() => new Date());
  // A page left open overnight has another tomorrow, and a time picked may go by.
  useEffect(() => {
    const clock = setInterval(() => {
      setNow(new Date());
    }, 30_000);
    return () => {
      clearInterval(clock);
    };
  }, []);

  // What can't be used is only here: the page was given "".
  const unusable = time && timeProblem(typed, ahead, now) !== "";
  const shown = value || (unusable ? typed : "");
  const problem = time ? timeProblem(shown, ahead, now) : "";

  function take(next: string) {
    const at = new Date();
    setNow(at);
    setTyped(next);
    const wrong = time ? timeProblem(next, ahead, at) : "";
    onChange(wrong ? "" : next, wrong);
  }

  return (
    <Field label={label} hint={hint} error={problem || error} {...(id === undefined ? {} : { id })} className="mf-date">
      {plain ? null : (
        <span role="group" aria-label="Quick choices" className="mf-date-choices">
          {choicesAt(now, time).map((choice) => (
            <Chip
              key={choice.words}
              disabled={disabled}
              pressed={shown === choice.value}
              onPressedChange={() => {
                take(choice.value);
              }}
            >
              {choice.words}
            </Chip>
          ))}
        </span>
      )}
      <Input
        type={time ? "datetime-local" : "date"}
        value={shown}
        required={required}
        disabled={disabled}
        onChange={(event) => {
          take(event.target.value);
        }}
      />
      {/* Here from the start, so a choice pressed is said in full. */}
      <span role="status" className="mf-date-said">
        {problem ? "" : said(shown, time)}
      </span>
    </Field>
  );
}
