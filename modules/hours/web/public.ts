// What a site's own pages, and a module that lists hours in requires.modules, may use as
// `@/modules/hours/public` (SPEC 7, decision 0057): the line that says if it's open now, the
// week, and all of it to draw another way.
export { OpenNow } from "./components/OpenNow";
export type { OpenNowProps } from "./components/OpenNow";
export { OpeningHours } from "./components/OpeningHours";
export { useHours, zoneWords } from "./reads";
export { PATH as HOURS } from "./api";
export type { HoursView } from "./api";
