// What the staff pages share (`dev plans/contracts/licensing.md` §2): their paths,
// their types, and how a beat's state, its files, a price and an agreement's name
// read. A price is in cents here, as the server keeps it.
import { and, type Tone } from "@/kernel";

import type { components } from "./schema";

type Schemas = components["schemas"];
export type Beat = Schemas["AdminBeat"];
export type BeatFile = Schemas["FileShown"];
export type BeatFormat = BeatFile["format"];
export type LicenseFormat = Schemas["StoreTier"]["files"][number];
export type Store = Schemas["Store"];
export type StoreTier = Schemas["StoreTier"];
export type NewBeat = Schemas["NewWork"];
export type BeatChange = Omit<Schemas["WorkChange"], "version">;
export type Tier = Schemas["AdminTier"];
export type TierIn = Schemas["TierIn"];
export type Agreement = Schemas["AdminTemplate"];
export type AgreementField = Schemas["TemplateField"];
export type License = Schemas["AdminLicense"];
export type HeldFile = License["files"][number];
export type LicenseRequest = Schemas["AdminRequest"];
export type RequestStatus = LicenseRequest["status"];
export type Picture = Schemas["Picture"];

export const STORE = "/api/licensing/admin/store";
export const WORKS = "/api/licensing/admin/works";
export const WORK = "/api/licensing/admin/works/{work_id}";
export const TIERS = "/api/licensing/admin/tiers";
export const TIER = "/api/licensing/admin/tiers/{key}";
export const TEMPLATES = "/api/licensing/admin/templates";
export const TEMPLATE = "/api/licensing/admin/templates/{key}";
export const LICENSES = "/api/licensing/admin/licenses";
export const LICENSE = "/api/licensing/admin/licenses/{license_id}";
export const REQUESTS = "/api/licensing/admin/requests";
export const REQUEST = "/api/licensing/admin/requests/{request_id}";
export const TERMS = "/api/kernel/terms";
export const GENRE = "licensing_genre";
export const MOOD = "licensing_mood";

/** The admin's own pages. */
export const BEATS_PAGE = "/admin/licensing/beats";
export const TIERS_PAGE = "/admin/licensing/tiers";
export const AGREEMENTS_PAGE = "/admin/licensing/agreements";
export const LICENSES_PAGE = "/admin/licensing/licenses";
export const REQUESTS_PAGE = "/admin/licensing/requests";
export const NEW = "new";

/** Payments' page: Stripe, the seller's name and whether the shop is open. */
export const PAYMENTS_PAGE = "/admin/payments";
export const PAYMENTS_MANAGE = "payments.settings.manage";

export const ADD_BEATS = "licensing.work.add";
export const MANAGE_BEATS = "licensing.work.manage";
export const MANAGE_TIERS = "licensing.tier.manage";
export const READ_LICENSES = "licensing.license.read";
export const MANAGE_LICENSES = "licensing.license.manage";
export const MANAGE_REQUESTS = "licensing.request.manage";
/** An artist opens their own beats, an editor everyone's. */
export const EITHER_BEATS = { anyOf: [ADD_BEATS, MANAGE_BEATS] };

export type Said = { tone: Tone; words: string };

export const STATE_WORDS: Record<Beat["state"], Said> = {
  draft: { tone: "neutral", words: "Draft" },
  scheduled: { tone: "info", words: "Scheduled" },
  for_sale: { tone: "success", words: "On sale" },
  sold_exclusive: { tone: "info", words: "Sold exclusively" },
  withdrawn: { tone: "neutral", words: "Off sale" },
};

export const REQUEST_WORDS: Record<RequestStatus, Said> = {
  new: { tone: "warning", words: "New" },
  answered: { tone: "success", words: "Answered" },
  closed: { tone: "neutral", words: "Closed" },
};

export const USE_WORDS: Record<LicenseRequest["use"], string> = {
  film: "Film",
  tv: "TV",
  ad: "Advertising",
  game: "Game",
  other: "Something else",
};

const MB = 1024 ** 2;
const GB = 1024 ** 3;

/** A beat's files, in the order its editor lists them. `accept` is what the file picker offers; the server reads the file itself. */
export const FILES: readonly { format: BeatFormat; name: string; hint: string; accept: string; most: number }[] = [
  { format: "preview", name: "Tagged preview", hint: "An MP3 with your tag on it, up to 50 MB. It's public: anyone can play it.", accept: ".mp3,audio/mpeg", most: 50 * MB },
  { format: "wav", name: "WAV", hint: "Private, up to 2 GB.", accept: ".wav,audio/wav,audio/x-wav", most: 2 * GB },
  { format: "stems", name: "Stems", hint: "One ZIP. Private, up to 2 GB.", accept: ".zip,application/zip", most: 2 * GB },
  { format: "mp3", name: "MP3", hint: "Untagged. Private, up to 2 GB.", accept: ".mp3,audio/mpeg", most: 2 * GB },
];

const FILE_WORDS: Record<HeldFile, string> = { wav: "WAV", stems: "stems", mp3: "MP3", agreement: "agreement" };

export function fileWord(format: HeldFile): string {
  return FILE_WORDS[format];
}

/** "WAV, stems and MP3". */
export function filesOf(files: readonly LicenseFormat[]): string {
  return and(files.map((each) => FILE_WORDS[each]));
}

/** "48 MB", "1.2 GB". */
export function sizeOf(bytes: number): string {
  if (bytes >= GB) return `${(bytes / GB).toFixed(1)} GB`;
  if (bytes >= MB) return `${String(Math.round(bytes / MB))} MB`;
  return `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
}

/** What Stripe takes whole, with no hundredths: the server's own list (`service.WHOLE_CURRENCIES`; a test holds them the same). */
const WHOLE_CURRENCIES: ReadonlySet<string> = new Set(["bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg", "rwf", "vnd", "vuv", "xaf", "xof", "xpf"]);

/** How many decimals a price has in `currency`: 2, or none. */
function decimals(currency: string): 0 | 2 {
  return WHOLE_CURRENCIES.has(currency.toLowerCase()) ? 0 : 2;
}

/** Minor units as money, in US format whatever the reader's browser says: "$49.99", "¥4,999". */
export function money(amount: number, currency: string): string {
  const digits = decimals(currency);
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: currency.toUpperCase(),
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount / 10 ** digits);
}

/** Minor units as a price field shows them: 4999 is "49.99", and "4999" in yen. */
export function amountText(amount: number, currency: string): string {
  const digits = decimals(currency);
  return (amount / 10 ** digits).toFixed(digits);
}

/** A price field's words as minor units: "50", "49.99" and "$1,200" are read; anything else is null, "49,99" with it, and "49.99" in yen. */
export function amountFrom(text: string, currency: string): number | null {
  const found = /^\$?(\d{1,8}|[1-9]\d{0,2}(?:,\d{3}){1,2})(?:\.(\d{1,2}))?$/.exec(text.trim());
  if (!found) return null;
  const [, whole = "0", cents] = found;
  const units = Number(whole.replace(/,/g, ""));
  if (decimals(currency) === 0) return cents === undefined ? units : null;
  return units * 100 + Number((cents ?? "").padEnd(2, "0"));
}

/** A price as `currency` writes one, for a field's hint. */
export function priceLike(currency: string): string {
  return decimals(currency) === 0 ? "5000" : "49.99";
}

/** What a price field says to words it can't read. */
export function badPrice(currency: string): string {
  return decimals(currency) === 0 ? "A whole number, such as 5000." : "A price such as 50 or 49.99.";
}

/** A license's price where no beat is named: one each beat sets says where it starts. */
export function priceOf(tier: Pick<Tier, "price" | "per_work">, currency: string): string {
  return tier.per_work ? `Set per beat, from ${money(tier.price, currency)}` : money(tier.price, currency);
}

/** An agreement's key as its name: "lease" is "Lease". */
export function agreementName(key: string): string {
  const words = key.replace(/[-_]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** A key from a name, as the server takes one: a letter first, 40 at most. "" when nothing in it can be one. */
export function keyFrom(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/\p{M}/gu, "") // every combining mark, as the server drops them
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^[^a-z]+/, "")
    .slice(0, 40)
    .replace(/-+$/, "");
}

/** What's left in an agreement for a lawyer to write: each `[LAWYER: …]` mark's words. */
export function lawyerMarks(body: string): string[] {
  return [...body.matchAll(/\[\s*LAWYER\s*:([^\]]*)\]?/gi)].map((found) => (found[1] ?? "").trim() || "Words to write");
}
