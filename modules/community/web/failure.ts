// What a form or a note says when something didn't go through.
import { ApiProblem } from "@/kernel";

/** The kernel client's own two problems: the site didn't answer, or something else answered for it. */
const NOT_THE_SITE = new Set(["kernel.unreachable", "kernel.unexpected_answer"]);

/**
 * The site's own words for a refusal, or "" when it gave none. The kernel's client words the
 * two above itself, but not what didn't happen: a box that keeps what was typed says that in
 * its own line (VM Website's KS17, the owner, 2026-12-25).
 */
export function siteWords(error: unknown): string {
  return error instanceof ApiProblem && !NOT_THE_SITE.has(error.code) ? error.detail : "";
}
