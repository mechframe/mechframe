// hours' typed client (decision 0042): its paths from modules/hours/openapi.json, made into
// schema.ts by `npm run api:types`. No fetch() in components. And a week as the admin writes
// it. What's said of the hours is the server's (`say.py`), so no two places differ.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type HoursView = components["schemas"]["HoursView"];
export type HoursAdmin = components["schemas"]["HoursAdmin"];
export type DayView = components["schemas"]["DayView"];
export type DaySave = components["schemas"]["DaySave"];
export type Place = components["schemas"]["PlaceFields"];
export type Stretch = components["schemas"]["StretchView"];
export type Kind = DayView["kind"];

export const MANAGE = "hours.hours.manage";
export const PATH = "/hours";
export const PAGE = "/admin/hours";
export const HOURS = "/api/hours";
export const ADMIN = "/api/hours/admin/hours";
export const TODAY = "/api/hours/admin/today";
export const DAYS = "/api/hours/admin/days";
export const DAY = "/api/hours/admin/days/{day_id}";

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] as const;
/** What a day starts with when it's opened: something to change, and saved only once it is. */
export const USUAL: Stretch = { opens: "09:00", closes: "17:00" };
export const ALL_DAY: Stretch = { opens: "00:00", closes: "00:00" };
export const MOST = 5;

/** How a day is written: shut, open from one time to another, or open all of it. */
export type Way = "closed" | "hours" | "all";
export const wayOf = (day: readonly Stretch[]): Way => {
  const [first] = day;
  if (first === undefined) return "closed";
  return day.length === 1 && first.opens === ALL_DAY.opens && first.closes === ALL_DAY.closes ? "all" : "hours";
};
export const same = (one: unknown, other: unknown): boolean => JSON.stringify(one) === JSON.stringify(other);

/** What's wrong before it's sent: a time left out. The rest is the server's to say. */
export const missing = (day: readonly Stretch[]): string => (day.some(({ opens, closes }) => !opens || !closes) ? "Fill in both times." : "");

/** The US time zones by the names people give them, then every other the browser knows. */
export const US_ZONES = [
  ["America/New_York", "Eastern"],
  ["America/Chicago", "Central"],
  ["America/Denver", "Mountain"],
  ["America/Phoenix", "Arizona"],
  ["America/Los_Angeles", "Pacific"],
  ["America/Anchorage", "Alaska"],
  ["Pacific/Honolulu", "Hawaii"],
] as const;
export const here = (): string => Intl.DateTimeFormat().resolvedOptions().timeZone;
export const otherZones = (held: string): string[] => {
  const us = new Set<string>(US_ZONES.map(([zone]) => zone));
  return [...new Set([...Intl.supportedValuesOf("timeZone"), here(), held])].filter((zone) => zone !== "" && !us.has(zone)).sort();
};

/** What each kind of place is called, by what search engines call it. */
export const KINDS: Record<Place["kind"], string> = {
  LocalBusiness: "A local business",
  ArtGallery: "An art gallery",
  AutoRepair: "An auto repair shop",
  Bakery: "A bakery",
  BarOrPub: "A bar or pub",
  BeautySalon: "A beauty salon",
  BookStore: "A bookstore",
  CafeOrCoffeeShop: "A cafe or coffee shop",
  ClothingStore: "A clothing store",
  DaySpa: "A day spa",
  Florist: "A florist",
  FoodEstablishment: "Somewhere to eat",
  HairSalon: "A hair salon or barber",
  HealthClub: "A gym",
  MusicStore: "A music store",
  NightClub: "A night club",
  Restaurant: "A restaurant",
  Store: "A store",
  TattooParlor: "A tattoo studio",
};
