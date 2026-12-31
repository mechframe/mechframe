// A day's hours, written: from one time to another, as many times over as it takes. Used for
// each day of the week and for a day that isn't like it.
import { useEffect, useRef, type ReactNode } from "react";

import { Button, Input } from "@/kernel";

import { MOST, type Stretch } from "../api";

export function Stretches({
  of,
  day,
  invalid,
  describedBy,
  onChange,
  children,
}: {
  /** Whose hours, for a screen reader: "Monday". */
  of: string;
  day: readonly Stretch[];
  invalid: boolean;
  describedBy?: string | undefined;
  onChange: (day: Stretch[]) => void;
  /** Another thing to press, after the last line's own. */
  children?: ReactNode;
}) {
  const put = (at: number, change: Partial<Stretch>) => {
    onChange(day.map((each, number) => (number === at ? { ...each, ...change } : each)));
  };
  const which = (at: number) => (day.length > 1 ? `, ${String(at + 1)} of ${String(day.length)}` : "");
  // A line added or taken away takes the button that was pressed with it: the focus goes to the
  // line that's new, or to the one before.
  const lines = useRef<HTMLDivElement>(null);
  const next = useRef<number | null>(null);
  useEffect(() => {
    if (next.current !== null) lines.current?.querySelectorAll("input")[next.current * 2]?.focus();
    next.current = null;
  }, [day.length]);
  return (
    <div ref={lines} className="mf-hours-stretches">
      {day.map((each, at) => (
        <span key={at} className="mf-hours-stretch">
          <Input
            type="time"
            aria-label={`${of} opens at${which(at)}`}
            aria-invalid={invalid || undefined}
            aria-describedby={describedBy}
            value={each.opens}
            onChange={(event) => {
              put(at, { opens: event.target.value });
            }}
          />
          <span aria-hidden="true">to</span>
          <Input
            type="time"
            aria-label={`${of} closes at${which(at)}`}
            aria-invalid={invalid || undefined}
            aria-describedby={describedBy}
            value={each.closes}
            onChange={(event) => {
              put(at, { closes: event.target.value });
            }}
          />
          {day.length > 1 ? (
            <Button
              size="small"
              aria-label={`Take away: ${of}${which(at)}`}
              onClick={() => {
                next.current = Math.max(0, at - 1);
                onChange(day.filter((_, number) => number !== at));
              }}
            >
              Take away
            </Button>
          ) : null}
          {at === day.length - 1 && day.length < MOST ? (
            <Button
              size="small"
              aria-label={`Add more hours: ${of}`}
              onClick={() => {
                next.current = day.length;
                onChange([...day, { opens: "", closes: "" }]);
              }}
            >
              Add more hours
            </Button>
          ) : null}
          {at === day.length - 1 ? children : null}
        </span>
      ))}
    </div>
  );
}
