// community's typed clients (decision 0042): its paths from modules/community/openapi.json,
// made into schema.ts by `npm run api:types`, and the kernel's for a report and the
// roles. No fetch() in components.
import type { QueryClient } from "@tanstack/react-query";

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
export type Online = Schemas["Online"];
export type AdminChannel = Schemas["AdminChannel"];
export type AdminChannels = Schemas["AdminChannels"];
export type ChannelIn = Schemas["ChannelIn"];

export const OVERVIEW = "/api/community";
export const PAGE = "/api/community/channels/{slug}/messages";
export const THREAD = "/api/community/messages/{id}/thread";
export const ONE = "/api/community/messages/{id}";
export const PEOPLE = "/api/community/channels/{slug}/people";
export const TICKET = "/api/community/live/ticket";
export const LIVE = "/api/community/live";
export const CHANNELS = "/api/community/admin/channels";
export const CHANNEL = "/api/community/admin/channels/{id}";
export const ORDER = "/api/community/admin/channels/order";
export const ARCHIVE = "/api/community/admin/channels/{id}/archive";
export const RESTORE = "/api/community/admin/channels/{id}/restore";
export const REPORT = "/api/kernel/moderation/reports";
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
  gone: (slug: string) => ["community", "gone", slug] as const,
  /** When slow mode lets the reader post again in the channel, shared by its composers. */
  wait: (slug: string) => ["community", "wait", slug] as const,
  thread: (id: string) => ["community", "thread", id] as const,
};

/** The earlier pages loaded: their messages, oldest first, and where the next one starts. */
export type Earlier = { items: MessageView[]; before: string | null };
/** A message the socket said went, and when it heard so. */
export type Gone = { id: string; at: number };
/**
 * How long a delete the socket heard is kept, for a read on its way when it went: kept by age, not
 * by count, so a burst of deletes can't push one out (CodeRabbit on #214). A read slower than this
 * is read again.
 */
export const GONE_FOR = 10 * 60_000;

/** The messages the socket said went in the channel `slug` since `since`. */
export function goneSince(client: QueryClient, slug: string, since: number): Set<string> {
  return new Set((client.getQueryData<Gone[]>(keys.gone(slug)) ?? []).filter((each) => each.at >= since).map((each) => each.id));
}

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

/** Whether `message` may still be edited by its author now. */
export function editable(message: MessageView, now: number = Date.now()): boolean {
  return message.mine && message.html !== null && message.card === null && now - Date.parse(message.at) < EDIT_WINDOW;
}
