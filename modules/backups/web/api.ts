// backups' typed client (decision 0042): its paths from modules/backups/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And how the
// page says a copy's size, how it went and what it's kept as.
import { and, createApiClient, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type Status = components["schemas"]["Status"];
export type Copy = components["schemas"]["CopyView"];

export const READ = "backups.backup.read";
export const MANAGE = "backups.backup.manage";
export const STATUS = "/api/backups/admin/status";
export const COPIES = "/api/backups/admin/copies";

/** A size as people read it: "2.1 GB", "48 MB", "900 KB". */
export function size(bytes: number): string {
  const units = [
    ["TB", 1024 ** 4],
    ["GB", 1024 ** 3],
    ["MB", 1024 ** 2],
    ["KB", 1024],
  ] as const;
  for (const [unit, scale] of units) {
    const shown = bytes / scale;
    if (shown >= 1) return `${shown >= 10 ? Math.round(shown).toLocaleString("en-US") : shown.toFixed(1)} ${unit}`;
  }
  return bytes === 1 ? "1 byte" : `${String(bytes)} bytes`;
}

/** "1 file, 5 bytes", "302 files, 2.0 GB". */
export function filesWords(files: number, bytes: number): string {
  if (files === 0) return "None yet";
  return `${files === 1 ? "1 file" : `${files.toLocaleString("en-US")} files`}, ${size(bytes)}`;
}

/** How a copy went, as a pill, and why where it didn't go well. */
export function went(copy: Copy): { tone: Tone; label: string; why: string | null } {
  if (copy.state === "running") return { tone: "info", label: "Being made", why: null };
  if (copy.state === "failed") return { tone: "danger", label: "Not made", why: copy.reason };
  switch (copy.test_state) {
    case "passed":
      return { tone: "success", label: "Tested", why: null };
    case "failed":
      return { tone: "danger", label: "Failed its test", why: copy.test_reason };
    case "unable":
      return { tone: "warning", label: "Couldn't test", why: copy.test_reason };
    case "running":
      return { tone: "info", label: "Being tested", why: null };
    case null:
      return { tone: "neutral", label: "Not tested", why: null };
  }
}

/** What a copy is kept as: "Daily, weekly and monthly", or nothing for one that isn't a copy. */
export function keptWords(copy: Copy): string {
  if (copy.state !== "done") return "";
  if (copy.kept.length === 0) return "Until the next copy";
  if (copy.kept.includes("recent")) return "Two days";
  const words = and(copy.kept);
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Whether the files a copy goes with are in the second store too. */
export function copyFiles(copy: Copy): string {
  if (copy.state !== "done") return "";
  if (copy.files_reason !== null) return copy.files_reason;
  return copy.files_at === null ? "Still being copied" : "All copied";
}
