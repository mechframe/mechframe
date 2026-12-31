// download-codes' typed client (decision 0042): its paths from modules/download-codes/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

type Schemas = components["schemas"];
export type Opened = Schemas["Opened"];
export type OpenedFile = Schemas["OpenedFile"];
export type BatchView = Schemas["BatchView"];
export type BatchNew = Schemas["BatchNew"];
export type FoundCode = Schemas["FoundCode"];
export type MadeFile = Schemas["MadeFile"];
export type State = BatchView["state"];

export const MANAGE = "download-codes.batch.manage";
export const PATH = "/code";
export const PAGE = "/admin/download-codes";
export const OPEN = "/api/download-codes/open";
export const LINK = "/api/download-codes/link";
export const BATCHES = "/api/download-codes/admin/batches";
export const BATCH = "/api/download-codes/admin/batches/{batch_id}";
export const STOP = "/api/download-codes/admin/batches/{batch_id}/stop";
export const START = "/api/download-codes/admin/batches/{batch_id}/start";
export const FIND = "/api/download-codes/admin/find";
export const MORE = "/api/download-codes/admin/more";
export const FILES = "/api/download-codes/admin/files";
export const CARDS = "/api/download-codes/admin/batches/{batch_id}/cards";
export const LIST = "/api/download-codes/admin/batches/{batch_id}/list";

/** The type a file is, as downloads names it (hook 11). */
export const FILE = "downloads.file";
export const MOST_CODES = 5000;
export const MOST_PEOPLE = 100_000;
export const MOST_USES = 50;
export const MOST_FILES = 20;

/** "1,000 codes", "1 file". */
export const many = (count: number, one: string, more = `${one}s`): string => `${count.toLocaleString("en-US")} ${count === 1 ? one : more}`;

/** "January 5, 2031": a day in the reader's own time. */
export const day = (at: string): string => new Date(at).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });

/** Saves a file made here or by the site, as a download would. */
export function save(content: Blob, filename: string): void {
  const url = URL.createObjectURL(content);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  // The browser has it by then.
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 10_000);
}

/** What the site made, as its bytes. */
export const contentOf = ({ base64, content_type }: MadeFile): Blob => new Blob([Uint8Array.from(atob(base64), (each) => each.charCodeAt(0))], { type: content_type });
