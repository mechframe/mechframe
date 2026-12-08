// A message's mentions between what the person types and what's stored (`dev plans/
// contracts/community.md` §2, The words): the composer shows "@Name" and sends
// `<@account id>`; an edit starts from the stored words with each mention named as the
// message's HTML draws it now.

export type Mention = { id: string; name: string };

const STORED = /<@([0-9a-f-]{36})>/g;
// A drawn mention, marked with its account while it's there (DM2, 0.2.1).
const DRAWN = /<span class="mention"(?: data-account="[^"]*")?>@([^<]*)<\/span>/g;

function unescape(text: string): string {
  return text
    .replaceAll("&lt;", "<")
    .replaceAll("&gt;", ">")
    .replaceAll("&quot;", '"')
    .replaceAll("&#x27;", "'")
    .replaceAll("&#39;", "'")
    .replaceAll("&amp;", "&");
}

function escaped(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * The words to send: each picked "@Name" as `<@id>`, longer names first so none eats another,
 * and only as a whole name: picking Ana leaves a typed "@Anabel" as it is (CodeRabbit on #214).
 */
export function toMentions(text: string, mentions: Mention[]): string {
  let out = text;
  for (const { id, name } of [...mentions].sort((a, b) => b.name.length - a.name.length)) {
    out = out.replace(new RegExp(`(?<![\\p{L}\\p{N}_])@${escaped(name)}(?![\\p{L}\\p{N}_])`, "gu"), `<@${id}>`);
  }
  return out;
}

/** The stored words `source` to edit: each `<@id>` as "@Name", named in order from `html`. */
export function fromMentions(source: string, html: string): { text: string; mentions: Mention[] } {
  const names = [...html.matchAll(DRAWN)].map((found) => unescape(found[1] ?? ""));
  const mentions: Mention[] = [];
  let at = 0;
  const text = source.replace(STORED, (_whole, id: string) => {
    const name = names[at] ?? "someone";
    at += 1;
    if (!mentions.some((each) => each.id === id)) mentions.push({ id, name });
    return `@${name}`;
  });
  return { text, mentions };
}

/** The "@word" the caret is at the end of, if any: what the picker looks up. */
export function mentionAt(text: string, caret: number): { start: number; query: string } | null {
  // In front of a word ("@an|abel"), it isn't a name being typed (CodeRabbit on #214).
  if (/^[^\s]/.test(text.slice(caret))) return null;
  const before = text.slice(0, caret);
  const found = /(^|\s)@([^\s@<>]{0,30})$/.exec(before);
  if (!found) return null;
  const query = found[2] ?? "";
  return { start: caret - query.length - 1, query };
}

/** How many characters the words take once sent, mentions as stored. */
export function sentLength(text: string, mentions: Mention[]): number {
  // Code points, as the server's Python counts them.
  return Array.from(toMentions(text, mentions)).length;
}

/** A person's initials, as the board's marks draw them: "J Tone" JT, "N33kNow" N3. */
export function initials(name: string): string {
  // By code point, so a character outside the basic plane isn't cut in half (CodeRabbit on #218).
  const words = name.trim().split(/\s+/).filter(Boolean);
  const first = (word: string | undefined) => (word === undefined ? "" : (Array.from(word)[0] ?? ""));
  const letters = words.length > 1 ? `${first(words[0])}${first(words[1])}` : Array.from(words[0] ?? "").slice(0, 2).join("");
  return letters.toUpperCase();
}

/** A moment as the reader's own locale writes it, as the kit's `when` does: "4 Dec 2026, 3:15 PM". */
export function whenWords(iso: string): string {
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : at.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** CW3 (VM Website's Community board): while a time-out runs, the line in the composer's place. */
export function timedOutWords(until: string): string {
  return `You can't post until your time-out ends: ${whenWords(until)}.`;
}
