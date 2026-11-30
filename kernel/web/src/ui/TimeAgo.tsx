/**
 * `TimeAgo` (decision 0069): a time in words, as the Post board's comments draw
 * it, "2 days ago", in a `<time>` whose `dateTime` is the moment and whose
 * `title` is the full date and time. Past four weeks it's the date itself,
 * "March 3, 2026": US order, there and in the title (the owner, 2026-11-29).
 * `timeAgo(at, now)` gives the words alone, for a test or a label.
 */
const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const WEEK = 7 * DAY;

function plural(n: number, unit: string): string {
  return `${String(n)} ${unit}${n === 1 ? "" : "s"} ago`;
}

/** "just now", "5 minutes ago", "3 hours ago", "2 days ago", "3 weeks ago", or the date. */
export function timeAgo(at: Date, now: Date = new Date()): string {
  const gone = Math.max(0, now.getTime() - at.getTime());
  if (gone < MINUTE) return "just now";
  if (gone < HOUR) return plural(Math.floor(gone / MINUTE), "minute");
  if (gone < DAY) return plural(Math.floor(gone / HOUR), "hour");
  if (gone < WEEK) return plural(Math.floor(gone / DAY), "day");
  if (gone < 4 * WEEK) return plural(Math.floor(gone / WEEK), "week");
  return at.toLocaleDateString("en-US", { day: "numeric", month: "long", year: "numeric" });
}

export type TimeAgoProps = {
  /** The moment, as the API gives it (ISO 8601). */
  at: string;
  className?: string;
};

export function TimeAgo({ at, className }: TimeAgoProps) {
  const when = new Date(at);
  const full = when.toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" });
  return (
    <time dateTime={at} title={full} className={className}>
      {timeAgo(when)}
    </time>
  );
}
