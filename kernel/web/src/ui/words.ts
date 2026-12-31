/** How the kit says lists, names and times in a sentence (from VybeSite's `lib/settingsSave.ts`). */
import type { ReactNode } from "react";

/** Whether a part holds anything to draw: `0` does; nothing, `false` and `""` don't (cubic on #82). */
export function shows(node: ReactNode): boolean {
  return node !== undefined && node !== null && typeof node !== "boolean" && node !== "";
}

/** “Port”, “Host” and “Name”. */
export function and(words: readonly string[]): string {
  if (words.length <= 1) return words[0] ?? "";
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1] ?? ""}`;
}

/** A field's label inside a sentence, quoted as the server's sentences quote it. */
export function quoted(label: string): string {
  return `“${label}”`;
}

/** A file's size as people read it: "1.2 GB", "48 MB", "900 KB"; the least it says is 1 KB. */
export function fileSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${String(Number((bytes / 1024 ** 3).toFixed(1)))} GB`;
  if (bytes >= 1024 ** 2) return `${String(Math.round(bytes / 1024 ** 2))} MB`;
  return `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
}

/** A moment, in US order like every date a person reads (decision 0107): "Nov 18, 2026, 9:40 PM"; blank for no moment. */
export function when(iso: string | null | undefined): string {
  if (!iso) return "";
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : at.toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
}
