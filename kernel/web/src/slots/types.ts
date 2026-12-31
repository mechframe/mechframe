/**
 * The kernel's slots, typed (K4 contract §2): what a module's binding may put
 * in each, by name. `defineModule` takes them; `useSlot` and `SlotOutlet`
 * read them. A link slot's entries may also be loaded from the module's own
 * API (`LinkLoaders`, decision 0056). The text slots' parts are given props,
 * and the kit draws them in every editor and every Prose (decision 0060).
 */
import type { ComponentType } from "react";

import { safeNext as onThisSite } from "../guards/next";
import type { Permission } from "../session/permission";
import type { IconName } from "../ui/icons";
import type { MarkdownTools } from "../ui/MarkdownEditor";

/** An icon's name: one of the UI kit's set (`ICON_NAMES`; contract change 10). */
export type { IconName };

/** Loads a part, so each module's parts are their own chunk. */
export type Lazy = () => Promise<{ default: ComponentType }>;

/** Loads a part that's given `Props`. */
export type LazyOf<Props> = () => Promise<{ default: ComponentType<Props> }>;

/** A button after the editor's own, given its ways in (`editor.tools`). `id` names it within its module. */
export type EditorToolEntry = { id: string; lazy: LazyOf<{ editor: MarkdownTools }>; permission?: string };

/** A player for the links it `claims`, alone in their paragraph (`prose.embed`), given the link and its words. */
export type ProseEmbedEntry = { claims: (href: string) => boolean; lazy: LazyOf<{ href: string; words: string }> };

/**
 * What a `content.share` part is given (decision 0067): the thing an admin page
 * is about, by its content type (`blog.post`) and id, whether it's public now,
 * and the admin page it's drawn on, where the part's own notices can send people.
 */
export type SharePartProps = { type: string; id: string; live: boolean; adminPath: string };

/** A card on an admin page for sharing what it's about (`content.share`). `id` names it within its module. */
export type ContentShareEntry = { id: string; lazy: LazyOf<SharePartProps>; permission?: string };

/**
 * What a `content.reactions` part is given (decision 0068): the thing a public
 * page draws, by its content type (`blog.post`) and id, as item references name it.
 * `keys` draws only those reactions of the palette, in its order, and `small` the
 * smaller pill a comment's heart is (decision 0069).
 */
export type ReactionPartProps = { type: string; id: string; keys?: string[]; small?: boolean };

/** A row of reactions under a thing on a public page (`content.reactions`). `id` names it within its module. */
export type ContentReactionsEntry = { id: string; lazy: LazyOf<ReactionPartProps> };

/**
 * What a `content.comments` part is given (decision 0069): the thing a public page
 * draws, by its content type and id, as item references name it.
 */
export type CommentPartProps = { type: string; id: string };

/** The comments under a thing on a public page (`content.comments`). `id` names it within its module. */
export type ContentCommentsEntry = { id: string; lazy: LazyOf<CommentPartProps> };

/**
 * What a `shop.order.actions` part is given (decision 0089): an order on shop's
 * Orders page, by its id and number, how it stands, and every thing its lines
 * deliver once paid (hook 11's `{type, id}`), so a part offers its action only
 * for an order holding its own things: downloads' "Resend download links".
 */
export type OrderActionPartProps = {
  orderId: string;
  number: number;
  status: "pending" | "paid" | "expired" | "refunded";
  delivers: readonly { type: string; id: string }[];
};

/** An action on a paid order's panel, beside Refund (`shop.order.actions`). `id` names it within its module. */
export type OrderActionsEntry = { id: string; lazy: LazyOf<OrderActionPartProps>; permission?: string };

/**
 * What an `auth.sign_up` part is given (decision 0104): whether the person
 * making an account asked for the site's news, and how the part changes it.
 * The kernel sends the answer with the form; nothing happens to it until they
 * press the link in an email that says it signs them up too, when the kernel
 * emits `auth.news.requested`.
 */
export type SignUpPartProps = { news: boolean; onNews: (next: boolean) => void };

/** A part under the password on Create an account (`auth.sign_up`). `id` names it within its module. */
export type SignUpEntry = { id: string; lazy: LazyOf<SignUpPartProps> };

/**
 * A tool staff use on the site's own pages (`site.tools`, decision 0160), which the
 * site frame draws over every public and member page, whatever header and footer the
 * site gives, for those who hold its `permission` and nobody else. Its part places
 * itself, and leaves the page as it was: a visitor's page never has it. `id` names it
 * within its module.
 */
export type SiteToolEntry = { id: string; lazy: Lazy; permission: Permission };

/** How far a thing made from a file is from ready (`RefUploader.readiness`): its percent, if known, and its row's words. */
export type RefReadiness = { percent: number | null; words: string; failed: boolean };

/**
 * What a `refs.upload` entry loads (decision 0081): `upload` sends one file through
 * its module's own routes, telling `sent` its bytes as they go, and answers the thing
 * made; it throws an `ApiProblem` whose words go on the file's row. An uploader that
 * tries again calls `waiting`, if given, with true while something waits to be sent again
 * and false once it moves (decision 0115). `sendFile` tries again when the connection
 * drops or goes quiet, on a 408, a 429 or a 5xx, and on a part's 403, whose link may have
 * run out; until its tries do, none of those is a refusal. `readiness`, if given, answers
 * how far that thing is from ready, null once it is.
 */
export type RefUploader = {
  upload: (
    file: File,
    sent: (bytes: number) => void,
    signal: AbortSignal,
    waiting?: (waiting: boolean) => void,
  ) => Promise<{ id: string; title: string }>;
  readiness?: (id: string, signal: AbortSignal) => Promise<RefReadiness | null>;
};

/**
 * An offer to make a thing of the module's own `type` from a file (`refs.upload`,
 * decision 0081), which a module that points draws where it adds that type: featured's
 * picker. `label` is its button ("Upload a track"), `hint` the words beside it, `into`
 * where the thing goes ("Music"), `accept` and `multiple` the file input's.
 */
export type RefUploadEntry = {
  type: string;
  label: string;
  hint: string;
  into: string;
  accept: string;
  multiple: boolean;
  permission: string;
  lazy: () => Promise<{ default: RefUploader }>;
};

/** A link in a menu. `to` is a path on this site. */
export type LinkEntry = {
  label: string;
  to: string;
  /** Hidden unless the person holds this permission, or any one of an `anyOf`'s (decision 0097). */
  permission?: Permission;
};

export type AdminLinkEntry = LinkEntry & {
  /** The sidebar group it sits in; `adminSections` orders the groups. */
  section?: string;
  icon?: IconName;
};

export type Slots = {
  "nav.public"?: LinkEntry[];
  "nav.member"?: LinkEntry[];
  "nav.admin"?: AdminLinkEntry[];
  /** The footer's menu (decision 0056): the frame's footer draws it; a site's own places it with `SlotOutlet`. */
  "nav.footer"?: LinkEntry[];
  "admin.dashboard.widget"?: { lazy: Lazy; permission?: string }[];
  "admin.settings.section"?: { id: string; title: string; lazy: Lazy; permission?: string }[];
  "account.section"?: { id: string; title: string; lazy: Lazy }[];
  "site.footer"?: { lazy: Lazy }[];
  /** Every MarkdownEditor's added buttons, after the kernel's own (decision 0060). */
  "editor.tools"?: EditorToolEntry[];
  /** Every Prose's players (decision 0060). */
  "prose.embed"?: ProseEmbedEntry[];
  /** The share cards a module's admin page draws for its content with `ShareParts` (decision 0067). */
  "content.share"?: ContentShareEntry[];
  /** The reactions a module's public page draws under its things with `ReactionParts` (decision 0068). */
  "content.reactions"?: ContentReactionsEntry[];
  /** The comments a module's public page draws under its things with `CommentParts` (decision 0069). */
  "content.comments"?: ContentCommentsEntry[];
  /** Offers to make a thing from a file, which a module that points draws where it adds that type (decision 0081). */
  "refs.upload"?: RefUploadEntry[];
  /** Actions on a paid order, which shop's Orders page draws with `OrderActionParts` (decision 0089). */
  "shop.order.actions"?: OrderActionsEntry[];
  /** Create an account's news box, which the kernel's form draws with `SignUpParts` (decision 0104). */
  "auth.sign_up"?: SignUpEntry[];
  /** Staff's tools over the site's own pages, which the site frame draws with `SiteTools` (decision 0160). */
  "site.tools"?: SiteToolEntry[];
};

export type SlotName = keyof Slots;

/** One entry of a slot, as the slot holds it. */
export type SlotEntryOf<Name extends SlotName> = NonNullable<Slots[Name]>[number];

/** The slots that hold links; the rest hold parts that load. */
export const LINK_SLOTS = ["nav.public", "nav.member", "nav.admin", "nav.footer"] as const satisfies readonly SlotName[];

export const SLOT_NAMES = [
  ...LINK_SLOTS,
  "admin.dashboard.widget",
  "admin.settings.section",
  "account.section",
  "site.footer",
  "editor.tools",
  "prose.embed",
  "content.share",
  "content.reactions",
  "content.comments",
  "refs.upload",
  "shop.order.actions",
  "auth.sign_up",
  "site.tools",
] as const satisfies readonly SlotName[];

/** The slots the kit draws in its text, their parts given props: never a `SlotOutlet`. */
export const TEXT_SLOTS = ["editor.tools", "prose.embed"] as const satisfies readonly SlotName[];

/**
 * The slots whose parts are given props, each drawn by its own outlet: the text
 * slots, `content.share` (`ShareParts`), `content.reactions` (`ReactionParts`),
 * `content.comments` (`CommentParts`), `shop.order.actions` (`OrderActionParts`)
 * and `auth.sign_up` (`SignUpParts`).
 */
export const GIVEN_SLOTS = [...TEXT_SLOTS, "content.share", "content.reactions", "content.comments", "shop.order.actions", "auth.sign_up"] as const satisfies readonly SlotName[];

/** The slots a frame draws by itself, over its pages: never a `SlotOutlet` of a page's (decision 0160). */
export const FRAME_SLOTS = ["site.tools"] as const satisfies readonly SlotName[];

/** The slots that hold offers a module reads with `useSlot` and draws itself: never a part or a `SlotOutlet` (decision 0081). */
export const DATA_SLOTS = ["refs.upload"] as const satisfies readonly SlotName[];

export type LinkSlotName = (typeof LINK_SLOTS)[number];
export type DataSlotName = (typeof DATA_SLOTS)[number];
export type TextSlotName = (typeof TEXT_SLOTS)[number];
export type GivenSlotName = (typeof GIVEN_SLOTS)[number];
export type FrameSlotName = (typeof FRAME_SLOTS)[number];
export type PartSlotName = Exclude<SlotName, LinkSlotName | GivenSlotName | DataSlotName | FrameSlotName>;
/** The slots a `SlotOutlet` can show. */
export type OutletSlotName = Exclude<SlotName, GivenSlotName | DataSlotName | FrameSlotName>;

/**
 * A link slot's entries loaded from the module's own API (decision 0056): each
 * loader answers what the slot holds, and `useSlot` puts them after the
 * module's fixed entries while it's on.
 */
export type LinkLoaders = { [Name in LinkSlotName]?: () => Promise<SlotEntryOf<Name>[]> };

/** Whether `to` may be a link in the slot `name`: a path on this site, under /admin for `nav.admin`. */
export function linkFits(name: LinkSlotName, to: unknown): boolean {
  if (typeof to !== "string" || onThisSite(to) === null) return false;
  if (name !== "nav.admin") return true;
  const path = new URL(to, "https://site.invalid").pathname;
  return path === "/admin" || path.startsWith("/admin/");
}
