// community's typed clients (decision 0042): its paths from modules/community/openapi.json,
// made into schema.ts by `npm run api:types`, and the kernel's for a report and the
// roles. No fetch() in components.
import { createApiClient, type KernelPaths } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();
export const { api: kernelApi, useApiQuery: useKernelQuery } = createApiClient<KernelPaths>();

type Schemas = components["schemas"];
export type Community = Schemas["Community"];
export type ChannelCard = Schemas["ChannelCard"];
export type MessageView = Schemas["MessageView"];
export type Messages = Schemas["Messages"];
export type ThreadView = Schemas["ThreadView"];
export type Author = Schemas["Author"];
export type Card = Schemas["Card"];
export type Online = Schemas["Online"];
export type AdminChannel = Schemas["AdminChannel"];
export type AdminChannels = Schemas["AdminChannels"];
export type ChannelIn = Schemas["ChannelIn"];
export type ConversationCard = Schemas["ConversationCard"];
export type Inbox = Schemas["Inbox"];
export type Blocked = Schemas["Blocked"];
export type PinView = Schemas["PinView"];
export type Pins = Schemas["Pins"];

export const OVERVIEW = "/api/community";
export const PAGE = "/api/community/channels/{slug}/messages";
export const THREAD = "/api/community/messages/{id}/thread";
export const ONE = "/api/community/messages/{id}";
export const PEOPLE = "/api/community/channels/{slug}/people";
export const READ = "/api/community/channels/{slug}/read";
// Pinned messages (0.4.0, `dev plans/contracts/community-pins.md`).
export const PINS = "/api/community/channels/{slug}/pins";
export const PIN = "/api/community/messages/{id}/pin";
export const TICKET = "/api/community/live/ticket";
export const LIVE = "/api/community/live";
export const CHANNELS = "/api/community/admin/channels";
export const CHANNEL = "/api/community/admin/channels/{id}";
export const ORDER = "/api/community/admin/channels/order";
export const ARCHIVE = "/api/community/admin/channels/{id}/archive";
export const RESTORE = "/api/community/admin/channels/{id}/restore";
export const REPORT = "/api/kernel/moderation/reports";
// Direct messages (0.2.0, `dev plans/contracts/community-dms.md`).
export const DMS = "/api/community/dms";
export const DMS_UNREAD = "/api/community/dms/unread";
export const DM = "/api/community/dms/{id}";
export const DM_MESSAGES = "/api/community/dms/{id}/messages";
export const DM_MESSAGE = "/api/community/dms/{id}/messages/{message}";
export const DM_READ = "/api/community/dms/{id}/read";
export const BLOCKS = "/api/community/blocks";
export const BLOCK = "/api/community/blocks/{account}";
/** The content type a direct message is reported as. */
export const DIRECT = "community.dm";
/** The inbox's page, and a conversation's, on the site. */
export const MESSAGES_PATH = "/community/messages";
export const ROLES = "/api/auth/admin/roles";

/** Who reads the roles (the kernel's), and who saves community's settings (the kernel's settings route). */
export const ROLES_READ = "auth.user.manage";
export const SETTINGS = "kernel.settings.manage";
export type Announceable = Schemas["Announceable"];

/** The content type a message is, as item references, reactions and reports name it. */
export const MESSAGE = "community.message";
export const MANAGE = "community.channel.manage";
/** The longest message, in characters. */
export const MOST = 2000;
/** How long an author may edit a message, in milliseconds. */
export const EDIT_WINDOW = 15 * 60 * 1000;

/** The query keys the page and the live socket share. */
export const keys = {
  overview: ["community", "overview"] as const,
  page: (slug: string) => ["community", "page", slug] as const,
  /** The earlier pages the reader loaded, kept apart from the newest so reading it again keeps them. */
  earlier: (slug: string) => ["community", "earlier", slug] as const,
  /** The messages the socket said went, and when: a page on its way leaves them out. */
  said: (slug: string) => ["community", "said", slug] as const,
  /** When slow mode lets the reader post again in the channel, shared by its composers. */
  wait: (slug: string) => ["community", "wait", slug] as const,
  thread: (id: string) => ["community", "thread", id] as const,
  /** A channel's pinned messages. */
  pins: (slug: string) => ["community", "pins", slug] as const,
  /** Direct messages: the inbox, its mark, one conversation's card and messages, the blocked. */
  inbox: ["community", "dms", "inbox"] as const,
  unread: ["community", "dms", "unread"] as const,
  conversation: (id: string) => ["community", "dms", "card", id] as const,
  dm: (id: string) => ["community", "dms", "messages", id] as const,
  /** A conversation's earlier pages loaded, apart from its newest: live updates and reads again reach them. */
  dmEarlier: (id: string) => ["community", "dms", "earlier", id] as const,
  blocks: ["community", "dms", "blocks"] as const,
};

/** The earlier pages loaded: their messages, oldest first, and where the next one starts. */
export type Earlier = { items: MessageView[]; before: string | null };

/**
 * Whether the place `one` comes after (is newer than) the place `other`: each a page's `before`,
 * "microseconds since 1970.message id in hex", as the server writes it and orders by.
 */
export function newerPlace(one: string, other: string): boolean {
  const [oneWhen = "", oneWhich = ""] = one.split(".");
  const [otherWhen = "", otherWhich = ""] = other.split(".");
  const when = Number(oneWhen) - Number(otherWhen);
  return when !== 0 ? when > 0 : oneWhich > otherWhich;
}
/** The microseconds of a time the server wrote that `Date`, which keeps milliseconds, leaves out. */
function micros(at: string): number {
  return Number((/\.(\d+)/.exec(at)?.[1] ?? "").padEnd(6, "0").slice(3, 6));
}

/** Whether `a` comes before `b` as the server orders them: by when, to the microsecond, then by id. */
export function sooner(a: Pick<MessageView, "at" | "id">, b: Pick<MessageView, "at" | "id">): boolean {
  const at = Date.parse(a.at) - Date.parse(b.at) || micros(a.at) - micros(b.at);
  return at < 0 || (at === 0 && a.id < b.id);
}

/**
 * What the socket said of a channel message, and when it heard so: that it went, the message as
 * it is now (new when `fresh`), or its thread's count now. And `unpinned`, which this page did
 * itself: the pin alone.
 */
export type Said = { at: number; id: string } & (
  | { kind: "gone" }
  | { kind: "message"; message: MessageView; fresh: boolean }
  | { kind: "thread"; thread: MessageView["thread"] }
  | { kind: "unpinned" }
);
/**
 * How long what the socket said is kept, for a read on its way meanwhile: kept by age, not by
 * count, so a burst can't push one out (CodeRabbit on #214). A read slower than this is read again.
 */
export const SAID_FOR = 10 * 60_000;

export async function readOverview(): Promise<Community> {
  const { data } = await api.GET(OVERVIEW);
  if (!data) throw new Error("No answer");
  return data;
}

export async function readPage(slug: string, before?: string | null): Promise<Messages> {
  const { data } = await api.GET(PAGE, { params: { path: { slug }, query: before ? { before } : {} } });
  if (!data) throw new Error("No answer");
  return data;
}

export async function readThread(id: string): Promise<ThreadView> {
  const { data } = await api.GET(THREAD, { params: { path: { id } } });
  if (!data) throw new Error("No answer");
  return data;
}

export async function readPins(slug: string): Promise<Pins> {
  const { data } = await api.GET(PINS, { params: { path: { slug } } });
  if (!data) throw new Error("No answer");
  return data;
}

/** Whether `message` may still be edited by its author now. */
export function editable(message: MessageView, now: number = Date.now()): boolean {
  return message.mine && message.html !== null && message.card === null && now - Date.parse(message.at) < EDIT_WINDOW;
}

export async function readInbox(cursor?: string | null): Promise<Inbox> {
  const { data } = await api.GET(DMS, { params: { query: cursor ? { cursor } : {} } });
  if (!data) throw new Error("No answer");
  return data;
}

export async function readConversation(id: string): Promise<ConversationCard> {
  const { data } = await api.GET(DM, { params: { path: { id } } });
  if (!data) throw new Error("No answer");
  return data;
}

export async function readDms(id: string, before?: string | null): Promise<Messages> {
  const { data } = await api.GET(DM_MESSAGES, { params: { path: { id }, query: before ? { before } : {} } });
  if (!data) throw new Error("No answer");
  return data;
}

export async function readUnread(): Promise<boolean> {
  const { data } = await api.GET(DMS_UNREAD);
  return Boolean(data?.unread);
}

/** The conversation with `to`, made the first time: its card. */
export async function startDm(to: string): Promise<ConversationCard> {
  const { data } = await api.POST(DMS, { body: { to } });
  if (!data) throw new Error("No answer");
  return data;
}
