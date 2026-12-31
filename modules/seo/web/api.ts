// seo's typed client (decision 0042): its paths from modules/seo/openapi.json, made into
// schema.ts by `npm run api:types`. No fetch() in components. And the page's words: what
// each thing that's missing means, why it matters and what puts it right.
import { and, createApiClient, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type PageView = components["schemas"]["SeoPageView"];
export type Site = components["schemas"]["SeoSite"];
export type Fault = PageView["faults"][number];
export type Colours = components["schemas"]["Colours"];

export const READ = "seo.page.read";
export const WRITE = "seo.picture.write";
export const LIST = "/api/seo/admin/pages";
export const SITE = "/api/seo/admin/site";

/** What a page shows on Google and shared, past which the end may be cut (the kit's `SearchFields`). */
const TITLE_MAX = 70;
const DESCRIPTION_MAX = 160;

type Told = {
  tone: Tone;
  /** Its pill, and the filter's words. */
  label: string;
  /** Why it matters, of this page. */
  why: (page: PageView) => string;
  /** What puts it right, for a page with an editor. */
  fix: string;
};

const others = (paths: readonly string[]): string => and(paths);

/** Each thing a page may lack, the worst first, as the API orders them. */
export const FAULTS: Readonly<Record<Fault, Told>> = {
  closed: {
    tone: "danger",
    label: "Doesn't open",
    why: (page) => {
      const told = "The sitemap sends Google here, and";
      if (page.kind === "moved") return `${told} the site answers that it's moved to ${page.moved_to ?? "another address"}.`;
      if (page.kind === "failed") return `${told} the page breaks (${String(page.status)}).`;
      if (page.kind === "none") return `${told} the site answers that there's no such page (${String(page.status)}).`;
      return `${told} what's there isn't a public page.`;
    },
    fix: "Look again first, since it may have been busy. If it still doesn't open, whoever looks after the site's code can say why it's listed.",
  },
  title: {
    tone: "warning",
    label: "No title",
    why: () => "The title is the line people click on Google, and the name on the browser's tab.",
    fix: "Give it one that says what the page is.",
  },
  description: {
    tone: "warning",
    label: "No description",
    why: () => "Google writes a line of its own, from whatever it finds on the page. So does every app the link is shared in.",
    fix: "Write a sentence or two on what's here, and why someone would open it.",
  },
  same_title: {
    tone: "warning",
    label: "Same title",
    why: (page) => `Nobody can tell it from ${others(page.same_title_as)} in a list of results.`,
    fix: "Give each its own title.",
  },
  hidden: {
    tone: "warning",
    label: "Hidden",
    why: () => "It asks search engines to leave it out, yet the sitemap lists it.",
    fix: "One of the two is a mistake: whoever looks after the site's code can say which.",
  },
  heading: {
    tone: "warning",
    label: "No heading",
    why: () => "The heading at its top is what a crawler, and a screen reader, takes as the page's name.",
    fix: "Put one at the top.",
  },
  words: {
    tone: "warning",
    label: "No words",
    why: () => "Google gets a heading and nothing under it. Most AI crawlers run no scripts, so they see the same.",
    fix: "Write something on it, even two sentences.",
  },
  same_description: {
    tone: "warning",
    label: "Same description",
    why: (page) => `${others(page.same_description_as)} say${page.same_description_as.length === 1 ? "s" : ""} the same thing, so it tells nobody what's here.`,
    fix: "Give each its own description.",
  },
  picture: {
    tone: "warning",
    label: "No picture",
    why: () => "A link to it is shared as bare words, with an empty box beside them in most apps.",
    fix: "Give it a picture in its editor, or make one here.",
  },
  alt: {
    tone: "info",
    label: "Pictures with no words",
    why: (page) =>
      `${page.unsaid === 1 ? "A picture on it says" : `${String(page.unsaid)} pictures on it say`} nothing to someone who can't see ${page.unsaid === 1 ? "it" : "them"}, or to Google.`,
    fix: "Describe each one where the page is written.",
  },
  long_title: {
    tone: "info",
    label: "Long title",
    why: (page) => `It's ${String(page.title?.length ?? 0)} characters, and past ${String(TITLE_MAX)} or so the end is often cut. Google goes by width, so there's no exact number.`,
    fix: "Put what matters first, or shorten it.",
  },
  long_description: {
    tone: "info",
    label: "Long description",
    why: (page) =>
      `It's ${String(page.description?.length ?? 0)} characters, and past ${String(DESCRIPTION_MAX)} or so the end is often cut. Google goes by width, so there's no exact number.`,
    fix: "Put what matters first, or shorten it.",
  },
};
export const FAULT_KEYS = Object.keys(FAULTS) as Fault[];

export type Show = Fault | "to_fix" | "ready";
export const isShow = (value: string | null): value is Show =>
  value !== null && (value === "to_fix" || value === "ready" || Object.hasOwn(FAULTS, value));

/** Who fixes it: the page's editor, or the code it's written in. */
export function fixWords(page: PageView, fault: Fault): string {
  if (page.editor !== null || fault === "closed" || fault === "hidden") return FAULTS[fault].fix;
  if (fault === "picture") return "Make one here, or give the whole site one in Settings.";
  return `${FAULTS[fault].fix} This page is written in the site's own code, so that's where it changes.`;
}

export const count = (n: number): string => n.toLocaleString("en-US");
const pages = (n: number): string => (n === 1 ? "1 page" : `${count(n)} pages`);

/** "36 of 42 pages are ready. 6 need a look." */
export function readyWords({ pages: all, ready }: Site): string {
  if (all === 0) return "The site lists no pages yet.";
  if (ready === all) return all === 1 ? "The site's one page is ready." : `All ${count(all)} pages are ready.`;
  const left = all - ready;
  return `${count(ready)} of ${pages(all)} ${ready === 1 ? "is" : "are"} ready. ${count(left)} need${left === 1 ? "s" : ""} a look.`;
}

/** The address as Google shows it: "example.com › blog › a-post". */
export function crumbs(url: string): string {
  const at = new URL(url);
  let path = at.pathname;
  try {
    path = decodeURIComponent(path);
  } catch {
    // An address that isn't UTF-8 is shown as it is.
  }
  return [at.host, ...path.split("/").filter(Boolean)].join(" › ");
}

const HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;

function hex(value: string): string | null {
  const found = value.trim().toLowerCase();
  if (!HEX.test(found)) return null;
  return found.length === 7 ? found : `#${found.slice(1).replace(/./g, "$&$&")}`;
}

/** The theme's surface, text and accent where `from` is drawn, as the pictures take them,
 *  or null when one can't be read as `#rrggbb`: the API then draws in its own. */
export function themeColours(from: Element): Colours | null {
  const style = getComputedStyle(from);
  const ground = hex(style.getPropertyValue("--mf-color-surface"));
  const ink = hex(style.getPropertyValue("--mf-color-text-strong"));
  const accent = hex(style.getPropertyValue("--mf-color-accent"));
  return ground && ink && accent ? { ground, ink, accent } : null;
}

export const sameColours = (one: Colours, other: Colours): boolean =>
  one.ground === other.ground && one.ink === other.ink && one.accent === other.accent;
