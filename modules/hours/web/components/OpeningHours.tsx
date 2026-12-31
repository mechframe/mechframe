// The week, a day a line, today marked. Nothing while nobody has said when the place is open.
import { useHours } from "../reads";
import "../hours.css";

export function OpeningHours() {
  const week = useHours().data?.week ?? [];
  if (week.length === 0) return null;
  return (
    <dl className="mf-hours-lines">
      {week.map(({ day, words, today }) => (
        <div key={day} className={today ? "mf-hours-line mf-hours-line--today" : "mf-hours-line"}>
          <dt>
            {day}
            {today ? <span className="mf-hours-today"> Today</span> : null}
          </dt>
          <dd>{words}</dd>
        </div>
      ))}
    </dl>
  );
}
