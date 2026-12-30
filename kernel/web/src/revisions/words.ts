/** What the trash and an editor's versions say (decision 0134), the same on every screen. */
import type { components } from "../api/schema";
import { and, quoted } from "../ui/words";

export type TrashBack = components["schemas"]["TrashBack"];

/** " It came back without the cover picture and the topic News.": what couldn't, or nothing. */
export function without(leftOut: readonly string[]): string {
  return leftOut.length === 0 ? "" : ` It came back without ${and(leftOut)}.`;
}

/**
 * The note for something out of the trash: a draft, never live by surprise. What
 * has no draft of its own (a song, back on an album that's on the site) says so.
 */
export function backWords(back: TrashBack): string {
  return `${quoted(back.title)} is back, ${back.live ? "and on the site" : "as a draft"}.${without(back.left_out)}`;
}

/** Refusals of the trash's own, in the words of whoever pressed. */
export const TRASH_REFUSED: Readonly<Record<string, string>> = {
  "kernel.trash_not_found": "It isn't in the trash any more: someone put it back, or its 30 days are over.",
};
