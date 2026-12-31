/**
 * How a module's web binding registers itself (SPEC.md section 8).
 *
 * A binding calls `defineModule` once, in `module.web.ts`, with its routes by
 * access level and the kernel slots it fills. `mountApp` reads these to build
 * the router and the slots. A binding holds no business logic: anything a
 * desktop or mobile app would also need lives in the backend.
 */
import type { ComponentType } from "react";

import { kernelPageTaken } from "./app/pages";
import { PERMISSION_SHAPE, isPermission, type Permission } from "./session/permission";
import { LINK_SLOTS, SLOT_NAMES, linkFits, type LinkLoaders, type LinkSlotName, type Slots } from "./slots/types";

export type ModuleRoute = {
  /** The path, in React Router's syntax, such as "/blog/:slug". */
  path: string;
  /** Loads the page, so each module's pages are their own chunk. */
  lazy: () => Promise<{ default: ComponentType }>;
  /**
   * For admin routes: the permission a user needs, such as "blog.post.write",
   * or any one of several, `{ anyOf: [...] }`, for a page whose sections each
   * need their own (decision 0097).
   */
  permission?: Permission;
  /**
   * A public or member page drawn edge to edge: the site frame's `<main>`
   * drops its padding while it's open. Not for an admin route.
   */
  bleed?: boolean;
  /**
   * A public page that opens while its module is off: a person's way out of the
   * site's emails, and nothing else (decision 0159). A fixed path, with no
   * `:name`, which module.json's `routes.while_off` lists too.
   */
  whileOff?: boolean;
};

export type ModuleDefinition = {
  /** The module's id, as in its module.json. */
  id: string;
  routes: {
    public: ModuleRoute[];
    member: ModuleRoute[];
    admin: ModuleRoute[];
  };
  /** The kernel slots this module fills (`Slots` says what each takes). */
  slots?: Slots;
  /**
   * Link slots whose entries come from the module's own API, such as a
   * menu its people choose (decision 0056): each loader's links follow the
   * module's fixed ones in `useSlot`, while the module is on.
   */
  links?: LinkLoaders;
};

const MODULE_ID = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;

/** The id the site's own pages and slots go by (`defineSite`, decision 0048): always on. */
export const SITE = "site";

/** The ids the kernel keeps: its own API (`/api/auth`, `/api/kernel`) and the site's, as the backend does. */
const RESERVED = new Set(["auth", "kernel", SITE]);

function checkRoutes(definition: ModuleDefinition): void {
  const seen = new Set<string>();
  for (const [level, routes] of Object.entries(definition.routes)) {
    for (const route of routes) {
      if (seen.has(route.path)) {
        throw new Error(`${definition.id} gives the path ${route.path} twice.`);
      }
      seen.add(route.path);
      if (level === "admin" && !route.path.startsWith("/admin/")) {
        throw new Error(`${definition.id}'s admin route ${route.path} must start with /admin/.`);
      }
      if (level === "admin" && !route.permission) {
        throw new Error(`${definition.id}'s admin route ${route.path} must name a permission.`);
      }
      if (route.whileOff && (level !== "public" || /[:*?]/.test(route.path))) {
        throw new Error(`${definition.id}'s ${route.path} can't open while the module is off: whileOff is for a public page at a fixed address.`);
      }
      if (route.permission !== undefined && !isPermission(route.permission)) {
        throw new Error(`${definition.id}'s ${level} route ${route.path} names a permission that isn't one: ${PERMISSION_SHAPE}.`);
      }
      if (level === "admin" && route.bleed) {
        throw new Error(`${definition.id}'s admin route ${route.path} can't be bleed: the admin frame has its own layout.`);
      }
      if (level !== "admin" && (route.path === "/admin" || route.path.startsWith("/admin/"))) {
        throw new Error(`${definition.id}'s ${level} route ${route.path} is under /admin: list it as an admin route.`);
      }
      const taken = kernelPageTaken(route.path);
      if (taken) {
        throw new Error(
          `${definition.id}'s route ${route.path} takes the kernel's page ${taken.path}: fill the kernel's slots instead.`,
        );
      }
    }
  }
}

/** A refs type of the module's own: `<id>.<name>`, as `kernel.refs` takes it (decision 0072). */
const OWN_TYPE = /^[a-z][a-z0-9-]*\.[a-z][a-z0-9_]*$/;

/** A `refs.upload` offer (decision 0081): its module's own type, a permission, its words and the file input's. */
function checkUpload(id: string, entry: Record<string, unknown>): void {
  const type = entry.type;
  if (typeof type !== "string" || type.length > 80 || !OWN_TYPE.test(type) || !type.startsWith(`${id}.`)) {
    throw new Error(`${id}'s refs.upload entry makes a thing of its own type, ${id}.<name>, not ${JSON.stringify(type)}.`);
  }
  if (typeof entry.permission !== "string" || entry.permission === "") {
    throw new Error(`${id}'s refs.upload entry for ${type} must name the permission it needs.`);
  }
  for (const words of ["label", "hint", "into", "accept"] as const) {
    if (typeof entry[words] !== "string" || entry[words] === "") {
      throw new Error(`${id}'s refs.upload entry for ${type} must say its ${words}.`);
    }
  }
  if (typeof entry.multiple !== "boolean") {
    throw new Error(`${id}'s refs.upload entry for ${type} must say whether it takes several files (multiple).`);
  }
}

function checkSlots(definition: ModuleDefinition): void {
  for (const [name, entries] of Object.entries(definition.slots ?? {})) {
    if (!(SLOT_NAMES as readonly string[]).includes(name)) {
      throw new Error(`${definition.id} fills the slot "${name}", which the kernel doesn't have.`);
    }
    for (const entry of entries as Record<string, unknown>[]) {
      if ((LINK_SLOTS as readonly string[]).includes(name)) {
        if (!linkFits("nav.public", entry.to)) {
          throw new Error(`${definition.id}'s ${name} link must go to a path on this site.`);
        }
        if (!linkFits(name as LinkSlotName, entry.to)) {
          throw new Error(`${definition.id}'s nav.admin link ${String(entry.to)} must go under /admin/.`);
        }
        if (entry.permission !== undefined && !isPermission(entry.permission)) {
          throw new Error(`${definition.id}'s ${name} link ${String(entry.to)} names a permission that isn't one: ${PERMISSION_SHAPE}.`);
        }
      } else if (typeof entry.lazy !== "function") {
        throw new Error(`${definition.id}'s ${name} entry must load its part (lazy).`);
      } else if (name === "refs.upload") {
        checkUpload(definition.id, entry);
      } else if ((name === "editor.tools" || name === "content.share" || name === "content.reactions" || name === "content.comments" || name === "shop.order.actions" || name === "auth.sign_up") && (typeof entry.id !== "string" || entry.id === "")) {
        throw new Error(`${definition.id}'s ${name} entry must have an id.`);
      } else if (name === "site.tools") {
        // Drawn over a visitor's own page: it says who sees it, or it isn't drawn (decision 0160).
        if (typeof entry.id !== "string" || entry.id === "") throw new Error(`${definition.id}'s site.tools entry must have an id.`);
        if (!isPermission(entry.permission)) throw new Error(`${definition.id}'s site.tools entry ${entry.id} must name the permission it takes: ${PERMISSION_SHAPE}.`);
      } else if (name === "prose.embed" && typeof entry.claims !== "function") {
        throw new Error(`${definition.id}'s prose.embed entry must say which links it claims (claims).`);
      }
    }
  }
  for (const [name, load] of Object.entries(definition.links ?? {})) {
    if (!(LINK_SLOTS as readonly string[]).includes(name)) {
      throw new Error(`${definition.id} loads links for "${name}", which isn't one of the kernel's link slots.`);
    }
    if (typeof load !== "function") {
      throw new Error(`${definition.id}'s links for ${name} must be a function that loads them.`);
    }
  }
}

/**
 * Registers a module's web binding. Checks what the types can't: the id's
 * shape, admin routes under /admin and each with a permission, no path given
 * twice, no route that takes one of the kernel's pages, and slot entries the
 * kernel can show.
 */
export function defineModule(definition: ModuleDefinition): ModuleDefinition {
  if (!MODULE_ID.test(definition.id)) {
    throw new Error(`"${definition.id}" isn't a module id: lowercase letters, digits and hyphens.`);
  }
  if (RESERVED.has(definition.id)) {
    throw new Error(`"${definition.id}" is the kernel's own id: give the module another (cubic on #79).`);
  }
  checkRoutes(definition);
  checkSlots(definition);
  return definition;
}

/**
 * The site's own pages and the slots it fills (`mountApp({ site })`, decision
 * 0048): its `src/site/site.ts`. They're always on, with no switch on Features,
 * and win a tie with a module's route; a more fixed module route still wins.
 * No admin pages: those are a module's.
 */
export type SiteDefinition = {
  routes: {
    public: ModuleRoute[];
    member: ModuleRoute[];
  };
  /** The kernel slots the site fills, as a module's binding does. */
  slots?: Slots;
  /**
   * The site's header, drawn in place of the frame's on every page in the site
   * frame (not the sign-in or admin frames), after the frame's skip link. Its
   * root is a `<header>`. Build it from `SiteAccountLinks`, `SlotOutlet` and
   * `useSite`, so the modules' links and signing in still show. If it fails to
   * draw, the frame's own is drawn instead.
   */
  header?: ComponentType;
  /** The site's footer, in place of the frame's: its root is a `<footer>`, with `site.footer`'s entries where it puts them. */
  footer?: ComponentType;
  /**
   * The modules whose account card the site leaves off the Account page, by id
   * (decision 0093): it draws that module's account page itself, from the
   * module's `public.ts`, as Vibrant Mindz draws Downloads. The module's other
   * slots stay.
   */
  leaveOff?: { "account.section"?: string[] };
  /**
   * The site's own account pages, linked in the account's pills after the
   * kernel's four, in this order (decision 0098): each one of the site's
   * member routes under /account/, such as the Downloads page it draws from
   * downloads' `useMyDownloads`.
   */
  accountPages?: AccountPageLink[];
  /**
   * The site's own parts of the sign-in pages: its mark, its art and the line
   * under it, Create an account's words and the footer's (decision 0103).
   * Each is the kernel's own where it isn't given. The pages' sizes, their
   * phone layout and their forms stay the kernel's.
   */
  signIn?: SiteAuthParts;
};

/** What a site gives for the sign-in pages (`defineSite`'s `signIn`, decision 0103). */
export type SiteAuthParts = {
  /** Beside the site's name, in a 36px box: a drawing or a picture. Settings' logo where none. Hidden from a screen reader, which hears the name. */
  mark?: ComponentType;
  /**
   * Beside the form on a wide window: a picture, drawn round at up to 520px,
   * and a line under it. `src` is an imported picture's, a path on this site
   * or an https address. Settings' logo where none.
   */
  art?: { src: string; words?: string };
  /** Create an account's heading and the words under it. */
  signUp?: { title: string; lead: string };
  /** The footer's words, after the "©" and the year the page writes. The site's name where none. */
  copyright?: string;
};

/** A page of the site's own in the account's pills: its address and the pill's words. */
export type AccountPageLink = { to: string; label: string };

/** The slots a site may leave a module's entries out of (decision 0093). */
const LEAVE_OFF = ["account.section"] as const;

/** The parts of the site frame a site gives: its header and footer. */
export type SiteFrameParts = Pick<SiteDefinition, "header" | "footer">;

/** A function component, or one React wraps (memo, forwardRef, lazy), all objects with `$$typeof`. */
function isComponent(value: unknown): boolean {
  return typeof value === "function" || (typeof value === "object" && value !== null && "$$typeof" in value);
}

function checkLeaveOff(site: SiteDefinition): void {
  const given: unknown = site.leaveOff;
  if (given === undefined) return;
  if (typeof given !== "object" || given === null || Array.isArray(given)) {
    throw new Error(`The site's leaveOff is an object of slots, such as \`leaveOff: { "account.section": ["downloads"] }\`.`);
  }
  for (const [slot, ids] of Object.entries(given)) {
    if (!(LEAVE_OFF as readonly string[]).includes(slot)) {
      throw new Error(`The site can leave modules off ${LEAVE_OFF.join(", ")}, not "${slot}".`);
    }
    if (!Array.isArray(ids)) throw new Error(`The site's leaveOff "${slot}" is a list of module ids, such as ["downloads"].`);
    for (const id of ids as unknown[]) {
      if (typeof id !== "string" || !MODULE_ID.test(id)) throw new Error(`The site's leaveOff "${slot}" names ${JSON.stringify(id)}, which isn't a module id.`);
    }
  }
}

const ACCOUNT_PAGES_SHAPE = '`accountPages: [{ to: "/account/downloads", label: "Downloads" }]`';

/** A path as the router matches it: its segments, so a trailing slash counts for nothing. */
function pathKey(path: string): string {
  return path.split("/").filter(Boolean).join("/");
}

function checkAccountPages(site: SiteDefinition): void {
  const given: unknown = site.accountPages;
  if (given === undefined) return;
  if (!Array.isArray(given)) throw new Error(`The site's accountPages is a list of pages, such as ${ACCOUNT_PAGES_SHAPE}.`);
  const own = new Set(site.routes.member.map((route) => pathKey(route.path)));
  const seen = new Set<string>();
  for (const entry of given as unknown[]) {
    const { to, label } = (typeof entry === "object" && entry !== null ? entry : {}) as Record<string, unknown>;
    if (typeof to !== "string" || typeof label !== "string") {
      throw new Error(`Each of the site's accountPages has its address and words, { to, label }, such as ${ACCOUNT_PAGES_SHAPE}.`);
    }
    if (label.trim() === "") throw new Error(`The site's account page ${to} needs its pill's words (label).`);
    const parts = to.split("/").filter(Boolean);
    // The pill links `to` as given: the router reads "//host/path" as another site, and resolves
    // "." and ".." to another page (CodeRabbit on #246).
    const plain = `/${parts.join("/")}`;
    if ((to !== plain && to !== `${plain}/`) || /[\\?#]/.test(to) || parts.some((part) => part === "." || part === "..")) {
      throw new Error(`The site's account page ${to} must be a plain path on this site, such as /account/downloads.`);
    }
    if (!to.startsWith("/") || parts[0] !== "account" || parts.length < 2) {
      throw new Error(`The site's account page ${to} must be under /account/, beside the kernel's.`);
    }
    if (parts.some((part) => part.startsWith(":") || part.includes("*") || part.endsWith("?"))) {
      throw new Error(`The site's account page ${to} must be a fixed address, with no :name or *, for its pill to link.`);
    }
    if (kernelPageTaken(to)) throw new Error(`The site's account page ${to} is the kernel's own: its pill is drawn already.`);
    if (!own.has(pathKey(to))) {
      throw new Error(`The site's account page ${to} is none of its own pages: give it in routes.member.`);
    }
    if (seen.has(pathKey(to))) throw new Error(`The site gives the account page ${to} twice.`);
    seen.add(pathKey(to));
  }
}

/** The site's own account pages for the pills, in its order (decision 0098); none for a site that gives none. */
export function siteAccountPages(site?: SiteDefinition): readonly AccountPageLink[] {
  return (site?.accountPages ?? []).map(({ to, label }) => ({ to, label }));
}

/**
 * Whether a picture's address is a path on this site (the browser reads
 * "//host" and "/\\host" as another), an https one, or a picture Vite wrote
 * into the code, as it does an imported one under 4 KB in a build but not in
 * dev. In an `<img>` none of them can run a script.
 */
function isPicture(src: unknown): src is string {
  if (typeof src !== "string" || src.includes("\\")) return false;
  return (src.startsWith("/") && !src.startsWith("//")) || (src.startsWith("https://") && URL.canParse(src)) || src.startsWith("data:image/");
}

function checkSignIn(site: SiteDefinition): void {
  const given: unknown = site.signIn;
  if (given === undefined) return;
  if (typeof given !== "object" || given === null || Array.isArray(given)) {
    throw new Error("The site's signIn is an object of parts: mark, art, signUp and copyright.");
  }
  const { mark, art, signUp, copyright } = given as Record<string, unknown>;
  const words = (name: string, value: unknown) => {
    if (typeof value !== "string" || value.trim() === "") throw new Error(`The site's signIn needs words for ${name}: leave the part out to keep the kernel's.`);
  };
  if (mark !== undefined && !isComponent(mark)) throw new Error("The site's signIn mark must be a component, such as `mark: Mark`.");
  if (art !== undefined) {
    const { src, words: line } = (typeof art === "object" && art !== null ? art : {}) as Record<string, unknown>;
    if (!isPicture(src)) throw new Error(`The site's signIn art.src must be an imported picture, a path on this site or an https address, not ${JSON.stringify(src)}.`);
    if (line !== undefined) words("art.words", line);
  }
  if (signUp !== undefined) {
    const { title, lead } = (typeof signUp === "object" && signUp !== null ? signUp : {}) as Record<string, unknown>;
    words("signUp.title", title);
    words("signUp.lead", lead);
  }
  if (copyright !== undefined) {
    words("copyright", copyright);
    if ((copyright as string).includes("\u00a9")) throw new Error("The site's signIn copyright is the words after the year: the page writes the \u00a9 and the year.");
  }
}

/** The site's own parts for the sign-in pages (decision 0103); none for a site that gives none. */
export function siteSignIn(site?: SiteDefinition): SiteAuthParts {
  return { ...site?.signIn };
}

function checkFrame(site: SiteDefinition): void {
  for (const part of ["header", "footer"] as const) {
    const given: unknown = site[part];
    if (given !== undefined && !isComponent(given)) {
      const name = part === "header" ? "Header" : "Footer";
      throw new Error(`The site's ${part} must be a component, such as \`${part}: ${name}\`.`);
    }
  }
}

/** The site's header and footer, as the frame reads them; none for a site that gives neither. */
export function siteFrame(site?: SiteDefinition): SiteFrameParts {
  return {
    ...(site?.header ? { header: site.header } : {}),
    ...(site?.footer ? { footer: site.footer } : {}),
  };
}

/** The site as the router and the slots read it: a module that's always on, under the id `SITE`. */
export function siteModule(site: SiteDefinition): ModuleDefinition {
  checkFrame(site);
  checkLeaveOff(site);
  checkAccountPages(site);
  checkSignIn(site);
  const definition: ModuleDefinition = {
    id: SITE,
    routes: { public: site.routes.public, member: site.routes.member, admin: [] },
    ...(site.slots ? { slots: site.slots } : {}),
  };
  checkRoutes(definition);
  checkSlots(definition);
  return definition;
}

/**
 * Registers the site's own pages, in `src/site/site.ts`. Checks them as
 * `defineModule` checks a module's: nothing under /admin, no path given twice,
 * no route that takes one of the kernel's pages, and slot entries the kernel
 * can show. A header, footer or sign-in mark it gives must be a component.
 */
export function defineSite(site: SiteDefinition): SiteDefinition {
  siteModule(site);
  return site;
}

/**
 * The modules as the app reads them (`mountApp`, and the tests' `renderApp`):
 * the site's own first, then each module, less the account sections of those
 * the site leaves off (decision 0093). A module named that draws no account
 * card here is warned of, not refused: it may have been removed since.
 */
export function withSite(modules: readonly ModuleDefinition[], site?: SiteDefinition): ModuleDefinition[] {
  if (!site) return [...modules];
  const own = siteModule(site);
  const left = new Set(site.leaveOff?.["account.section"] ?? []);
  for (const id of left) {
    if (!modules.some((module) => module.id === id && module.slots?.["account.section"]?.length)) {
      console.warn(`The site leaves off ${id}'s account card, but ${id} draws none here: check leaveOff in site.ts.`);
    }
  }
  return [
    own,
    ...modules.map((module) => {
      if (!left.has(module.id) || !module.slots?.["account.section"]) return module;
      const slots: Slots = { ...module.slots };
      delete slots["account.section"];
      return { ...module, slots };
    }),
  ];
}
