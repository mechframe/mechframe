// downloads' typed client (decision 0042): its paths from modules/downloads/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

type Schemas = components["schemas"];
export type MyDownload = Schemas["MyDownload"];
export type MyDownloads = Schemas["MyDownloads"];
export type KeyView = Schemas["KeyView"];
export type DownloadLink = Schemas["DownloadLink"];
export type AdminFile = Schemas["AdminFile"];
export type AdminGrant = Schemas["AdminGrant"];
export type AdminGrants = Schemas["AdminGrants"];
export type Rules = Schemas["Rules"];
export type UploadTicket = Schemas["UploadTicket"];

export const MINE = "/api/downloads/mine";
export const FILE_LINK = "/api/downloads/files/{file_id}/link";
export const KEY = "/api/downloads/keys/{key}";
export const KEY_LINK = "/api/downloads/keys/{key}/link";
export const UPLOADS = "/api/downloads/admin/files/uploads";
export const UPLOAD = "/api/downloads/admin/files/uploads/{upload_id}";
/** Links for a big file's parts (decision 0115). */
export const PARTS = "/api/downloads/admin/files/uploads/{upload_id}/parts";
export const FILES = "/api/downloads/admin/files";
export const FILE = "/api/downloads/admin/files/{file_id}";
export const GRANTS = "/api/downloads/admin/grants";
export const MORE = "/api/downloads/admin/grants/{grant_id}/more";
export const REVOKE = "/api/downloads/admin/grants/{grant_id}/revoke";
export const RESEND = "/api/downloads/admin/grants/{grant_id}/resend";
export const RESEND_ORDER = "/api/downloads/admin/orders/{order_id}/resend";
export const RULES = "/api/downloads/admin/rules";

export const MANAGE_FILES = "downloads.file.manage";
export const MANAGE_ACCESS = "downloads.access.manage";
/** The type of thing a file is, as other modules point at it (hook 11). */
export const TYPE = "downloads.file";
/** The most one file may be: 2 GiB, as the server takes. */
export const MAX_BYTES = 2 * 1024 ** 3;

/** A file's size as people read it: "1.2 GB", "48 MB", "900 KB". */
export function size(bytes: number): string {
  const units: [string, number][] = [
    ["GB", 1024 ** 3],
    ["MB", 1024 ** 2],
    ["KB", 1024],
  ];
  for (const [unit, scale] of units) {
    if (bytes >= scale) {
      const shown = bytes / scale;
      return `${shown >= 10 ? Math.round(shown).toString() : shown.toFixed(1)} ${unit}`;
    }
  }
  return `${String(bytes)} bytes`;
}

const KINDS: Record<MyDownload["kind"], string> = {
  video: "Video",
  audio: "Audio",
  image: "Image",
  document: "Document",
  archive: "Archive",
  file: "File",
};

/** "Video, 1.2 GB": what a file is and how big. */
export function kindAndSize(item: Pick<MyDownload, "kind" | "bytes">): string {
  return `${KINDS[item.kind]}, ${size(item.bytes)}`;
}

/** "Video, 1.2 GB. Bought March 3, 2026, order 1001.", as the Downloads board writes it. One given
 *  by another module, such as a printed code's, has no order: "Yours since March 3, 2026." */
export function described(item: Pick<MyDownload, "kind" | "bytes" | "bought_at" | "order_number">, locale?: string): string {
  const day = new Date(item.bought_at).toLocaleDateString(locale ?? "en-US", { month: "long", day: "numeric", year: "numeric" });
  const got = item.order_number === null ? `Yours since ${day}` : `Bought ${day}, order ${String(item.order_number)}`;
  return `${kindAndSize(item)}. ${got}.`;
}

/** What a purchase says to its buyer while their bank looks into the payment (decision 0153). */
export const ON_HOLD = "Your bank is looking into this payment, so this is on hold. If that's a mistake, tell your bank or write to us.";
/** The same once the bank has decided, and the money is theirs again (`lost`, decision 0164). */
export const LOST = "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us.";

/** What a closed purchase (`held`) says to its buyer: a word for it, and the whole of it. */
export function closedWords(item: Pick<MyDownload, "lost">): { word: string; why: string } {
  return item.lost ? { word: "Closed", why: LOST } : { word: "On hold", why: ON_HOLD };
}

/** "3 of 5 downloads left", or "No downloads left". */
export function usesLeft(item: Pick<MyDownload, "uses" | "uses_left">): string {
  if (item.uses_left <= 0) return "No downloads left";
  return `${String(item.uses_left)} of ${String(item.uses + item.uses_left)} download${item.uses + item.uses_left === 1 ? "" : "s"} left`;
}

/** How the browser leaves for a link: a test replaces `go`, as jsdom navigates nowhere. */
export const browser = {
  go: (url: string): void => {
    window.location.assign(url);
  },
};

/** The browser goes to the signed link, which downloads the file (it's always `attachment`). */
export function follow(url: string): void {
  browser.go(url);
}
