// What the public's pages share (`dev plans/contracts/licensing.md` §2): their
// addresses and types, and how a beat, its tempo and its licenses read. A price is
// in cents here, as the server keeps it.
import { and } from "@/kernel";
import type { PlayerItem } from "@/modules/audio-player/public";

import { filesOf } from "./admin";
import type { components } from "./schema";

type Schemas = components["schemas"];
export type LiveBeat = Schemas["Beat"];
export type BeatOffer = Schemas["BeatOffer"];
export type BeatTerm = Schemas["BeatTerm"];
export type BeatFilters = Schemas["BeatFilters"];
export type BeatCheckoutIn = Schemas["BeatCheckoutIn"];
export type RequestIn = Schemas["RequestIn"];
export type RequestUse = RequestIn["use"];
export type LicenseCheck = Schemas["LicenseCheck"];
export type MyLicense = Schemas["MyLicense"];
export type LicenseFile = MyLicense["files"][number];

export const PUBLIC_WORKS = "/api/licensing/works";
export const PUBLIC_WORK = "/api/licensing/works/{slug}";
export const PUBLIC_FILTERS = "/api/licensing/filters";
export const AGREEMENT = "/api/licensing/works/{slug}/agreement";
export const CHECKOUT = "/api/licensing/works/{slug}/checkout";
export const CHECKOUT_END = "/api/licensing/checkout/end";
export const ASK = "/api/licensing/requests";
export const CHECK = "/api/licensing/licenses/{number}";
export const MINE = "/api/licensing/mine";
export const FILE_LINK = "/api/licensing/licenses/{license_id}/files/{format}/link";
export const KEY = "/api/licensing/keys/{key}";
export const KEY_LINK = "/api/licensing/keys/{key}/files/{format}/link";

/** Where the store is, unless the site's code gives it another place (`Options(path=…)`). */
export const STORE_PAGE = "/beats";
/** Where anyone checks a license: printed on agreements, so it never moves. */
export const CHECK_PAGE = "/license";

export function beatPath(slug: string, base: string = STORE_PAGE): string {
  return `${base}/${slug}`;
}

export function checkPath(number: string): string {
  return `${CHECK_PAGE}/${number}`;
}

/** What a beat can be found by, as the store's address keeps it. */
export type Finding = { genre: string; mood: string; key: string; tempo: string };

/** What a license says to its buyer while their bank looks into the payment (decision 0153). */
export const ON_HOLD = "Your bank is looking into this payment, so this is on hold. If that's a mistake, tell your bank or write to us.";
/** The same once the bank has decided, and the money is theirs again (`lost`, decision 0164). */
export const LOST = "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us.";

export const NOTHING: Finding = { genre: "", mood: "", key: "", tempo: "" };

/** The tempos to choose from: the address's word for each, its own words, and its ends. */
export const TEMPOS: readonly { value: string; words: string; min: number | null; max: number | null }[] = [
  { value: "-79", words: "Under 80 BPM", min: null, max: 79 },
  { value: "80-99", words: "80 to 99 BPM", min: 80, max: 99 },
  { value: "100-119", words: "100 to 119 BPM", min: 100, max: 119 },
  { value: "120-139", words: "120 to 139 BPM", min: 120, max: 139 },
  { value: "140-", words: "140 BPM and up", min: 140, max: null },
];

/** The tempos some beat for sale could have: the store's slowest and fastest say which. */
export function temposOf(filters: Pick<BeatFilters, "bpm_min" | "bpm_max">): typeof TEMPOS {
  const { bpm_min: slowest, bpm_max: fastest } = filters;
  if (slowest === null || fastest === null) return [];
  return TEMPOS.filter((each) => (each.max === null || each.max >= slowest) && (each.min === null || each.min <= fastest));
}

/** What the store's address asks for; a tempo nobody offers is left out. */
export function findingFrom(params: URLSearchParams): Finding {
  const tempo = params.get("tempo") ?? "";
  return {
    genre: params.get("genre") ?? "",
    mood: params.get("mood") ?? "",
    key: params.get("key") ?? "",
    tempo: TEMPOS.some((each) => each.value === tempo) ? tempo : "",
  };
}

/** "?genre=trap&key=A+minor", or "" for every beat. */
export function searchOf(finding: Finding): string {
  const params = new URLSearchParams();
  for (const name of ["genre", "mood", "key", "tempo"] as const) if (finding[name]) params.set(name, finding[name]);
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** "92 BPM, A minor", leaving out what it hasn't got. */
export function tempoOf(beat: Pick<LiveBeat, "bpm" | "key">): string {
  return [beat.bpm ? `${String(beat.bpm)} BPM` : "", beat.key ?? ""].filter(Boolean).join(", ");
}

/** "Trap, 92 BPM, A minor". */
export function lineOf(beat: Pick<LiveBeat, "bpm" | "key" | "genre">): string {
  return [beat.genre?.label ?? "", tempoOf(beat)].filter(Boolean).join(", ");
}

/** The same line as a page draws it, the tempo and the key each kept whole where it wraps. */
export function drawnLineOf(beat: Pick<LiveBeat, "bpm" | "key" | "genre">): string {
  const whole = (words: string) => words.replaceAll(" ", "\u00A0");
  return [beat.genre?.label ?? "", beat.bpm ? whole(`${String(beat.bpm)} BPM`) : "", whole(beat.key ?? "")].filter(Boolean).join(", ");
}

/** "Produced by Ada Keys and Bo Drums", or "" with no maker named. */
export function makersOf(beat: Pick<LiveBeat, "producers">): string {
  return beat.producers.length ? `Produced by ${and(beat.producers)}` : "";
}

/** "WAV, stems and MP3", its first letter a capital: a license's line. */
export function filesLine(offer: Pick<BeatOffer, "files">): string {
  const words = filesOf(offer.files);
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The beats with a preview, as the player takes them. */
export function queueOf(beats: readonly LiveBeat[], base: string = STORE_PAGE): PlayerItem[] {
  return beats.flatMap((beat) =>
    beat.preview
      ? [
          {
            key: `licensing:${beat.slug}`,
            title: beat.title,
            line: beat.producers.length ? and(beat.producers) : lineOf(beat),
            stream_url: beat.preview,
            path: beatPath(beat.slug, base),
            ...(beat.cover ? { cover: { src: beat.cover.url, alt: beat.cover.alt ?? "" } } : {}),
          },
        ]
      : [],
  );
}

/** Whether this person may buy it now: it's on sale, or they may place the store's own test order. */
export function sells(offer: BeatOffer, tests: boolean): boolean {
  return offer.price !== null && (offer.available || (tests && offer.testable));
}

/** What a license asked for is for, as the form lists it. */
export const USES: readonly { value: RequestUse; words: string }[] = [
  { value: "film", words: "A film" },
  { value: "tv", words: "A TV show" },
  { value: "ad", words: "An ad" },
  { value: "game", words: "A game" },
  { value: "other", words: "Something else" },
];

/** An agreement as its PDF draws it (`terms.pdf`): a line that starts with "## " is a heading, and a paragraph runs until an empty line or the next heading. */
export function blocksOf(text: string): { heading: boolean; words: string }[] {
  const found: { heading: boolean; words: string }[] = [];
  let lines: string[] = [];
  for (const line of [...text.trim().split("\n"), ""]) {
    const heading = line.trimStart().startsWith("## ");
    if (lines.length && (heading || !line.trim())) {
      found.push({ heading: false, words: lines.join("\n") });
      lines = [];
    }
    if (heading) found.push({ heading: true, words: line.trimStart().slice(3).trim() });
    else if (line.trim()) lines.push(line);
  }
  return found;
}

/** "December 28, 2026", in US order whatever the reader's browser does, and UTC's day, as the agreement's PDF has it. */
export function dayOf(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}
