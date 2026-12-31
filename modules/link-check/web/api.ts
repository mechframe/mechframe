// link-check's typed client (decision 0042): its paths from modules/link-check/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And the page's words:
// what each kind of trouble means to whoever clicks, and what puts it right.
import { createApiClient, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type LinkView = components["schemas"]["LinkView"];
export type LinkOpened = components["schemas"]["LinkOpened"];
export type LinkUse = components["schemas"]["LinkUse"];
export type Summary = components["schemas"]["Summary"];
export type Why = NonNullable<LinkView["why"]>;

export const READ = "link-check.link.read";
export const WRITE = "link-check.link.write";
export const LIST = "/api/link-check/admin/links";
export const ONE = "/api/link-check/admin/links/{link_id}";
export const SUMMARY = "/api/link-check/admin/summary";

type Told = {
  /** Its pill. */
  label: string;
  /** What someone who clicks, or looks, finds there. */
  why: (link: LinkView) => string;
  /** What puts it right. */
  fix: string;
};

const picture = (link: LinkView): boolean => link.kind !== "link";
/** Who plays it: "YouTube", from the address. */
function player(address: string): string {
  if (/youtu/.test(address)) return "YouTube";
  if (/vimeo/.test(address)) return "Vimeo";
  if (/soundcloud/.test(address)) return "SoundCloud";
  return "Spotify";
}

const POINT = "Point it at the right address where the page is written, or take it out.";
const LATER = "It may work for a person. Open it yourself, and if it does, say it's fine.";

export const WHY: Readonly<Record<Why, Told>> = {
  no_page: {
    label: "Nothing there",
    why: (link) =>
      picture(link)
        ? "This site has no picture at that address, so the page has an empty space there."
        : "This site has no page at that address, so whoever clicks is told there's no such page.",
    fix: POINT,
  },
  breaks: {
    label: "The page breaks",
    why: () => "The page it goes to fails on this site, so whoever clicks gets an error.",
    fix: "The link may be right and the page wrong: whoever looks after the site's code can say why it fails.",
  },
  loops: {
    label: "Goes in circles",
    why: () => "Each address it goes to sends you on to another, and they never end. A browser gives up.",
    fix: POINT,
  },
  not_picture: {
    label: "Not a picture",
    why: () => "What's at that address is a page, not a picture, so there's an empty space where it should be.",
    fix: "Choose the picture again where the page is written.",
  },
  gone: {
    label: "Gone",
    why: (link) =>
      picture(link)
        ? "The site it's on says it has no such picture any more, so there's an empty space where it should be."
        : "The other site says it has no such page any more.",
    fix: "Look for where it went, and point the link there. If it's nowhere, take the link out.",
  },
  no_site: {
    label: "No such site",
    why: () => "Nobody has that site's name now. It may be misspelled, or its owner let it go.",
    fix: "Check the spelling. If the site is gone, take the link out: names that are let go are often bought to show something else.",
  },
  certificate: {
    label: "Browsers stop here",
    why: () => "The other site's certificate has run out or isn't its own, so a browser shows a warning in place of the page.",
    fix: "Only the other site can put it right. Tell them, or take the link out until they have.",
  },
  private: {
    label: "Not on the internet",
    why: () => "That address only works inside somebody's own network, so nobody else can open it.",
    fix: POINT,
  },
  unplayable: {
    label: "Can't be played",
    why: (link) => `${player(link.address)} says there's nothing there to play. It was taken down, or the address is wrong.`,
    fix: "Put another in its place where the page is written, or take it out.",
  },
  kept: {
    label: "Kept back",
    why: (link) =>
      `${player(link.address)} won't let it be played on other sites: it's private, or its owner turned that off. A player on this site stays empty. A plain link to it may still open.`,
    fix: "If it's yours, change that where you uploaded it. If a plain link to it opens for you, say it's fine.",
  },
  down: {
    label: "Not answering",
    why: (link) =>
      link.state === "broken" ? "Nothing has answered at that site for two days or more." : "Nothing answered at that site. It has two days before it's called broken.",
    fix: "Open it yourself. If nothing answers you either, take the link out.",
  },
  turned_away: {
    label: "Turned the check away",
    why: () => "The other site doesn't answer checks like this one. Many don't, and their pages are fine.",
    fix: LATER,
  },
  their_trouble: {
    label: "Has trouble now",
    why: () => "The other site says something broke on its side. That's often over in a day.",
    fix: "It's asked again each day. If it goes on, open it yourself.",
  },
  unclear: {
    label: "No clear answer",
    why: () => "It was too slow, or answered in a way this can't read.",
    fix: LATER,
  },
};

type Standing = { tone: Tone; label: string };

/** How a link stands, as its pill says it. */
export function standing(link: LinkView): Standing {
  if (link.fine) return { tone: "neutral", label: "Fine as it is" };
  if (link.why !== null) return { tone: link.state === "broken" ? "danger" : "warning", label: WHY[link.why].label };
  return link.state === "good" ? { tone: "success", label: "Works" } : { tone: "neutral", label: "Not checked yet" };
}

export type Show = "broken" | "unsure" | "fine";
export const isShow = (value: string | null): value is Show => value === "broken" || value === "unsure" || value === "fine";

export const count = (n: number): string => n.toLocaleString("en-US");
export const plural = (n: number, one: string, many = `${one}s`): string => `${count(n)} ${n === 1 ? one : many}`;

/** "3 links go nowhere." */
export function standsWords({ looked, links, broken, waiting }: Summary): string {
  if (looked.at === null) return "Nobody has checked the links yet.";
  if (links === 0) return "No page has a link or a picture to check.";
  if (broken > 0) return broken === 1 ? "1 link goes nowhere." : `${count(broken)} links go nowhere.`;
  return waiting > 0 ? "Nothing broken so far." : "Nothing's broken.";
}

/** Where it is: "On Home", "On Home and 2 more pages". */
export function onWords({ on, pages }: LinkView): string {
  return pages > 1 ? `On ${on} and ${plural(pages - 1, "more page")}` : `On ${on}`;
}

/** What it is on a page: 'The words “Our hours”'. */
export function saysWords({ kind, says }: Pick<LinkUse, "kind" | "says">): string {
  if (kind === "share") return "The picture the page is shared with";
  const what = kind === "picture" ? "A picture" : "A link";
  return says ? `${what}: “${says}”` : `${what} with no words`;
}

/**
 * Where the address opens: a path on this site is kept decoded, and a link needs it spelled,
 * and this site named: a browser reads `//` at the start of a path as another site.
 */
export const opens = ({ address, inside }: LinkView): string =>
  inside ? window.location.origin + address.split("/").map(encodeURIComponent).join("/") : address;
