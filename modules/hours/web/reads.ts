// When the place is open, read and kept up to date: asked again just after what it says
// changes, and every five minutes, so a page left open says "Closed" when it is.
import { HOURS, useApiQuery, type HoursView } from "./api";

const OFTEN = 5 * 60_000;
/** The soonest, for a device whose clock is ahead of the site's. */
const SOONEST = 15_000;

/** How long until it's worth asking again. */
export function nextLook(hours: HoursView | undefined, now: number = Date.now()): number {
  const changes = hours?.now?.changes_at;
  if (!changes) return OFTEN;
  return Math.min(OFTEN, Math.max(SOONEST, Date.parse(changes) - now + 1000));
}

/** All of it, for a site that draws its own: `data.set` is false until anybody has said. */
export function useHours() {
  return useApiQuery("get", HOURS, {}, { refetchInterval: (query) => nextLook(query.state.data) });
}

/** "Times are Eastern Time.", for someone whose own clock says another time; blank for the rest. */
export function zoneWords(zone: string, now: Date = new Date()): string {
  const clock = (timeZone?: string) => new Intl.DateTimeFormat("en-US", { dateStyle: "short", timeStyle: "short", ...(timeZone ? { timeZone } : {}) }).format(now);
  if (!zone || clock(zone) === clock()) return "";
  const named = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "longGeneric" }).formatToParts(now).find((part) => part.type === "timeZoneName")?.value;
  return `Times are ${named ?? zone}.`;
}
