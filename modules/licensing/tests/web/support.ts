/** What licensing's web tests share: a fetch that answers by method and path, and a beat, a store and the people. */
import { vi } from "vitest";

import { testUser } from "@/kernel/testing";

import type { Agreement, Beat, License, LicenseRequest, Store, Tier } from "../../web/admin";

export type Answer = { status: number; body?: unknown };
export type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

export const B = "11111111-1111-4111-8111-111111111111";
export const L = "21111111-1111-4111-8111-111111111111";
export const R = "31111111-1111-4111-8111-111111111111";
export const U = "41111111-1111-4111-8111-111111111111";

const terms = (key: string, items: { slug: string; label: string }[]) => ({
  vocabulary: { key, label: key, hierarchical: false },
  items: items.map((each, position) => ({ id: each.slug, vocabulary: key, parent_id: null, position, ...each })),
  next_cursor: null,
});

export function store(overrides: Partial<Store> = {}): Store {
  return {
    path: "/beats",
    connected: true,
    open: true,
    currency: "usd",
    seller: "Vibrant Mindz",
    unprintable: "",
    unfinished: [],
    tiers: [
      { key: "basic", name: "Basic", price: 4999, per_work: false, exclusive: false, files: ["wav"] },
      { key: "exclusive", name: "Exclusive", price: 49900, per_work: true, exclusive: true, files: ["wav", "stems", "mp3"] },
    ],
    ...overrides,
  };
}

/** Answers `fetch` by "METHOD /path"; anything else fails as a dead network. What was sent comes back as it grows. */
export function routed(answers: Answers): Request[] {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const url = new URL(request.url);
      const all: Answers = {
        "GET /api/licensing/admin/store": { status: 200, body: store() },
        "GET /api/kernel/terms": {
          status: 200,
          body: url.searchParams.get("vocabulary") === "licensing_mood" ? terms("licensing_mood", [{ slug: "dark", label: "Dark" }]) : terms("licensing_genre", [{ slug: "trap", label: "Trap" }]),
        },
        ...answers,
      };
      const found = all[`${request.method} ${url.pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

/** An answer that waits until it's let go, for what happens while a request is on its way. */
export function held(answer: Answer): { when: () => Promise<Answer>; go: () => void } {
  let open: () => void = () => undefined;
  const answered = new Promise<Answer>((resolve) => {
    open = () => {
      resolve(answer);
    };
  });
  return {
    when: () => answered,
    go: () => {
      open();
    },
  };
}

export function problem(status: number, code: string, detail: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...extra } };
}

export async function json(request: Request | undefined): Promise<Record<string, unknown>> {
  if (!request) throw new Error("Nothing was sent.");
  return (await request.json()) as Record<string, unknown>;
}

/** What was sent as "METHOD /path", in order. */
export function calls(sent: readonly Request[], method: string, path: string): Request[] {
  return sent.filter((each) => each.method === method && new URL(each.url).pathname === path);
}

export const owner = testUser({
  roles: ["member", "owner"],
  second_factor: true,
  permissions: [
    "licensing.work.add",
    "licensing.work.manage",
    "licensing.tier.manage",
    "licensing.license.read",
    "licensing.license.manage",
    "licensing.request.manage",
    "payments.settings.manage",
    "kernel.taxonomy.manage",
    "media.image.upload",
  ],
});
export const artist = testUser({ roles: ["member", "artist"], second_factor: true, permissions: ["licensing.work.add"] });

export function beat(overrides: Partial<Beat> = {}): Beat {
  return {
    id: B,
    version: 3,
    slug: "night-drive",
    title: "Night Drive",
    bpm: 92,
    key: "A minor",
    genre: { slug: "trap", label: "Trap" },
    moods: [{ slug: "dark", label: "Dark" }],
    cover_id: null,
    cover: null,
    preview: null,
    splits: [{ name: "Ada Keys", share: 100 }],
    prices: {},
    files: [{ format: "wav", filename: "night drive.wav", bytes: 48 * 1024 ** 2, added_at: "2026-12-28T12:00:00+00:00" }],
    tiers: [
      { key: "basic", name: "Basic", price: 4999, files: ["wav"], exclusive: false, available: true, testable: false },
      { key: "exclusive", name: "Exclusive", price: null, files: ["wav", "stems", "mp3"], exclusive: true, available: false, testable: false },
    ],
    currency: "usd",
    state: "draft",
    publish_at: null,
    held_until: null,
    missing: ["preview"],
    sold: 0,
    updated_at: "2026-12-28T12:00:00+00:00",
    ...overrides,
  };
}

export function tier(overrides: Partial<Tier> = {}): Tier {
  return { key: "basic", version: 2, name: "Basic", price: 4999, per_work: false, files: ["wav"], exclusive: false, buyer_share: 50, template: "lease", position: 0, active: true, ...overrides };
}

export function agreement(overrides: Partial<Agreement> = {}): Agreement {
  return { key: "lease", version: 1, body: "A license for {{ licensee_name }}.", active: true, unfinished: false, created_at: "2026-12-28T12:00:00+00:00", ...overrides };
}

export function license(overrides: Partial<License> = {}): License {
  return {
    id: L,
    license_id: "LIC-ABCD-EFGH-JKLM-NPQR",
    work_id: B,
    beat: "Night Drive",
    tier: "Basic",
    exclusive: false,
    price: 4999,
    currency: "usd",
    legal_name: "Ada Lovelace",
    artist_name: "Ada L",
    email: "ada@example.test",
    status: "active",
    files: ["wav", "agreement"],
    test: false,
    hash: "ab".repeat(32),
    issued_at: "2026-12-28T12:00:00+00:00",
    revoked_at: null,
    held_at: null,
    lost: false,
    ...overrides,
  };
}

export function request(overrides: Partial<LicenseRequest> = {}): LicenseRequest {
  return {
    id: R,
    work_id: B,
    beat: "Night Drive",
    name: "Grace Film",
    email: "grace@example.test",
    company: "Harbour Pictures",
    use: "film",
    project: "Low Tide",
    budget: "$2,000",
    message: "We'd like it for the end titles.",
    status: "new",
    held: null,
    created_at: "2026-12-28T12:00:00+00:00",
    ...overrides,
  };
}
