// site-watch's typed client (decision 0042): its paths from modules/site-watch/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And the page's words
// for how things stand: what's wrong and what puts it right come from the server, which
// says the same in its emails.
import { createApiClient, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();

export type WatchedSite = components["schemas"]["WatchedSite"];
export type WatchedSites = components["schemas"]["WatchedSites"];
export type SiteOpened = components["schemas"]["WatchedSiteOpened"];
export type Thing = components["schemas"]["WatchedThing"];
export type Trouble = components["schemas"]["WatchedTrouble"];

export const MANAGE = "site-watch.site.manage";
export const PAGE = "/admin/watch";
export const SITES = "/api/site-watch/admin/sites";
export const SITE = "/api/site-watch/admin/sites/{site_id}";
export const LOOK = "/api/site-watch/admin/sites/{site_id}/look";

/** How often an open page asks again: while a look is going on, and otherwise. */
const LOOKING_MS = 2_000;
const OPEN_MS = 60_000;
export const askAgain = (looking: boolean | undefined): number => (looking ? LOOKING_MS : OPEN_MS);

const STANDS = {
  new: { tone: "neutral", label: "Not looked at yet" },
  good: { tone: "success", label: "Works" },
  unsure: { tone: "warning", label: "Couldn't tell" },
  soon: { tone: "warning", label: "Runs out soon" },
  broken: { tone: "danger", label: "Broken" },
  nothing: { tone: "neutral", label: "Nothing to try" },
  off: { tone: "neutral", label: "Switched off" },
} as const satisfies Record<WatchedSite["state"] | Thing["state"], { tone: Tone; label: string }>;

/** How a site, or a thing on one, stands, as its pill says it. */
export const standing = (state: keyof typeof STANDS): { tone: Tone; label: string } => STANDS[state];

/** An address as a person reads it: "example.com". */
export function plainAddress(address: string): string {
  try {
    return new URL(address).host;
  } catch {
    return address;
  }
}

/** A page's path as a person writes it: "/über-uns", and as it's kept where that would say something else. */
export function plainPath(path: string): string {
  try {
    const plain = decodeURI(path);
    // A space at its end would be lost, and a line's end would make two of it.
    return /[%\s\p{C}]/u.test(plain) ? path : plain;
  } catch {
    return path;
  }
}

/** "0.4 seconds". */
export function took(ms: number): string {
  if (ms < 100) return "under 0.1 seconds";
  const seconds = (ms / 1000).toFixed(1);
  return `${seconds} ${seconds === "1.0" ? "second" : "seconds"}`;
}

/** "March 4, 2027". */
export const day = (iso: string, timeZone?: string): string => new Date(iso).toLocaleDateString("en-US", { day: "numeric", month: "long", year: "numeric", timeZone });

const DID: Record<Thing["kind"], string> = { page: "Opened in", files: "Loaded in", form: "Worked in", certificate: "", domain: "" };

/** What's known of a thing beside how it stands: "Opened in 0.4 seconds", "Good until March 4, 2027". */
export function knownWords(thing: Pick<Thing, "kind" | "state" | "took_ms" | "until">): string {
  if (thing.state === "nothing") return "There's nothing to try just now: it's closed, or sold out.";
  if (thing.until !== null) return thing.state === "good" ? `Good until ${day(thing.until, "UTC")}` : "";
  return thing.took_ms !== null && DID[thing.kind] ? `${DID[thing.kind]} ${took(thing.took_ms)}` : "";
}

/** What a thing is called in the list: a page's files follow the page they're of. */
export function thingName(thing: Pick<Thing, "kind" | "name">): string {
  return thing.kind === "files" ? `${thing.name}: its scripts and styles` : thing.name;
}

const MONTH_MS = 30 * 24 * 60 * 60 * 1000;

/** "Its home page opened 99.86% of the last 30 days." */
export function upWords({ up, up_since: since }: Pick<SiteOpened, "up" | "up_since">, now: Date = new Date()): string {
  if (up === null) return "";
  const over = now.getTime() - new Date(since).getTime() >= MONTH_MS - 60_000 ? "in the last 30 days" : `since ${day(since)}`;
  return up === 100 ? `Its home page hasn't been down ${over}.` : `Its home page was up ${String(up)}% of the time ${over}.`;
}
