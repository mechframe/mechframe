// A spot on a page (`dev plans/contracts/snag-list.md` §3): which thing was pressed, what it is
// and says, a CSS selector that finds it again, and what's around it. It only reads the page.
import type { Thing } from "./api";

/** On everything the tool draws, so it never picks itself. */
export const OURS = "data-snag-list";

const HEADING = "h1, h2, h3, h4, h5, h6, [role='heading']";
const CONTROL = "a[href], button, summary, [role='button'], [role='link'], [role='tab'], [role='menuitem']";
const FIELD = "input, select, textarea, [role='textbox'], [role='combobox'], [role='checkbox'], [role='switch'], [role='slider'], [contenteditable]:not([contenteditable='false'])";
/** Words in a row: a press on one of these inside a link or a heading is a press on the whole of it. */
const INLINE = "a:not([href]), abbr, b, br, cite, code, em, i, kbd, mark, q, s, small, span, strong, sub, sup, time, u, wbr";

/** The most of a thing's words that's sent: the server cuts it to what's kept. */
const MAX_SAID = 300;

const isBody = (element: Element): boolean => element === document.body || element === document.documentElement;

export const isOurs = (element: Element): boolean => element.closest(`[${OURS}]`) !== null;

/** The thing a press on `element` means: what's written in a field is the field, a drawing's shapes
    are the drawing, and the words or the icon in a link are the link. */
export function wholeThing(element: Element): Element {
  const field = element.closest(FIELD);
  if (field) return field;
  let thing = element;
  for (let drawing = thing.closest("svg"); drawing; drawing = drawing.parentElement?.closest("svg") ?? null) thing = drawing;
  const control = thing.closest(CONTROL);
  if (control && (thing.matches("svg") || thing.matches(INLINE))) return control;
  if (thing.matches(INLINE)) return thing.closest(`${HEADING}, p, li, dt, dd, figcaption, label`) ?? thing;
  return thing;
}

/** What's at this point of the window, under the tool; none where there's only the bare page. */
export function thingAt(x: number, y: number): Element | null {
  const found = document.elementsFromPoint(x, y).find((each) => !isOurs(each));
  return !found || isBody(found) ? null : wholeThing(found);
}

export function thingOf(element: Element): Exclude<Thing, "page"> {
  const is = (selector: string) => element.matches(selector);
  if (is(HEADING)) return "heading";
  if (is("a[href], [role='link']")) return "link";
  if (is("button, summary, input[type='button'], input[type='submit'], input[type='reset'], [role='button'], [role='tab'], [role='menuitem']")) return "button";
  if (is("img, picture, svg, canvas, [role='img']")) return "picture";
  if (is("video")) return "video";
  if (is("iframe, audio, embed, object")) return "player";
  if (is(FIELD)) return "field";
  if (is("ul, ol, dl, [role='list']")) return "list";
  if (is("table")) return "table";
  if (is("nav, menu, [role='navigation'], [role='menu']")) return "menu";
  if (is("header, [role='banner']")) return "header";
  if (is("footer, [role='contentinfo']")) return "footer";
  const says = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.nodeValue?.trim());
  return says ? "text" : "part";
}

const oneLine = (words: string | null | undefined): string => (words ?? "").replace(/\s+/g, " ").trim().slice(0, MAX_SAID);

/** The words inside, without what's typed in a field: that's somebody's, and never sent. */
function wordsIn(element: Element): string {
  const walk = document.createTreeWalker(element, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, (node) =>
    node instanceof Element && node.matches(`${FIELD}, script, style, noscript, template`) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  );
  let words = "";
  while (words.length < MAX_SAID * 2 && walk.nextNode()) {
    const node = walk.currentNode;
    if (node.nodeType === Node.TEXT_NODE) words += ` ${node.nodeValue ?? ""}`;
    else if (node instanceof HTMLImageElement) words += ` ${node.alt}`;
  }
  return oneLine(words);
}

/** A thing's own words, to know it by: what a picture shows, a field's label, else what's written
    in it; none for a part of what's in a field. */
export function wordsOf(element: Element): string {
  if (element.parentElement?.closest(FIELD)) return "";
  const said = oneLine(element.getAttribute("aria-label"));
  if (said) return said;
  if (element instanceof HTMLImageElement) return oneLine(element.alt);
  if (element.matches(FIELD)) {
    const button = element instanceof HTMLInputElement && ["button", "submit", "reset"].includes(element.type);
    if (button) return oneLine(element.value);
    const labels = "labels" in element ? (element as HTMLInputElement).labels : null;
    return (labels?.[0] ? wordsIn(labels[0]) : "") || oneLine(element.getAttribute("placeholder"));
  }
  return wordsIn(element) || oneLine(element.getAttribute("title"));
}

/** An id a person or the code gave, not one React counts out as it draws (`:r1:`, `_r_1_`). */
const LASTING = /^(?!_r_|radix-)[A-Za-z][\w-]{0,60}$/;

const alone = (selector: string, element: Element): boolean => {
  const found = document.querySelectorAll(selector);
  return found.length === 1 && found[0] === element;
};

/** Which of its kind it is among its parent's: "section:nth-of-type(2)". */
function step(element: Element): string {
  let place = 1;
  for (let before = element.previousElementSibling; before; before = before.previousElementSibling) if (before.localName === element.localName) place += 1;
  return `${CSS_NAME.test(element.localName) ? element.localName : "*"}:nth-of-type(${String(place)})`;
}
const CSS_NAME = /^[a-z][a-z0-9-]*$/;

/** A selector that finds this one thing again, from the nearest id that lasts, or from the body;
    null for the page itself, or a thing no selector reaches. */
export function selectorOf(element: Element): string | null {
  if (!element.isConnected || isBody(element)) return null;
  const steps: string[] = [];
  let at: Element = element;
  while (!isBody(at)) {
    if (LASTING.test(at.id) && alone(`#${at.id}`, at)) {
      steps.unshift(`#${at.id}`);
      break;
    }
    steps.unshift(step(at));
    if (!at.parentElement) return null;
    at = at.parentElement;
  }
  if (isBody(at)) steps.unshift("body");
  const selector = steps.join(" > ");
  return selector.length <= 1000 && alone(selector, element) ? selector : null;
}

/** The thing a snag points at, if the page still has one of its kind there. */
export function find({ selector, thing }: { selector: string | null; thing: Thing }): Element | null {
  if (selector === null) return null;
  try {
    const found = document.querySelector(selector);
    return found && !isOurs(found) && thingOf(found) === thing ? found : null;
  } catch {
    return null; // kept by something else, and no selector
  }
}

/** Whether it's drawn at all: an element can be there and shut away. */
export function isDrawn(element: Element): boolean {
  const box = element.getBoundingClientRect();
  return box.width > 0 && box.height > 0 && getComputedStyle(element).visibility !== "hidden";
}

/** What it sits in that looks like more than it, for a press that landed on too little; none past the page's main part. */
export function around(element: Element): Element | null {
  const box = element.getBoundingClientRect();
  const past = (at: Element) => isBody(at) || at.localName === "main" || at.parentElement === document.body;
  for (let at = element.parentElement; at !== null && !past(at); at = at.parentElement) {
    const next = at.getBoundingClientRect();
    if (next.width - box.width > 2 || next.height - box.height > 2) return at;
  }
  return null;
}

/** Everything on the page a key can stop at, in the order it's read. */
export function thingsHere(): Element[] {
  return [...document.body.querySelectorAll("*")].filter((each) => !isOurs(each) && thingOf(each) !== "part" && wholeThing(each) === each && isDrawn(each));
}

/** Where in it a press landed, across and down, from 0 to 1. */
export function within(element: Element, x: number, y: number): { at_x: number; at_y: number } {
  const box = element.getBoundingClientRect();
  const share = (from: number, size: number) => (size > 0 ? Math.min(1, Math.max(0, Number((from / size).toFixed(4)))) : 0.5);
  return { at_x: share(x - box.left, box.width), at_y: share(y - box.top, box.height) };
}

/** That spot as the page stands now. A link over two lines at this width has gaps in its box: a spot in one is brought onto the nearest line. */
export function spotIn(element: Element, at_x: number, at_y: number): [x: number, y: number] {
  const box = element.getBoundingClientRect();
  const [x, y] = [box.left + at_x * box.width, box.top + at_y * box.height];
  let nearest: DOMRect | null = null;
  let least = Infinity;
  for (const line of element.getClientRects()) {
    const away = Math.hypot(Math.max(line.left - x, 0, x - line.right), Math.max(line.top - y, 0, y - line.bottom));
    if (away === 0) return [x, y];
    if (line.width > 0 && away < least) [nearest, least] = [line, away];
  }
  return nearest ? [nearest.left + nearest.width / 2, nearest.top + nearest.height / 2] : [x, y];
}
