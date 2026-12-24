/**
 * discography 0.1.6's "Upload a track" (the video contract's §2 F, the slot
 * `refs.upload` of decision 0081): the offer a picker draws, a file sent as a
 * single with its bytes told as they go, and how far that single is from the
 * site. The file goes to the bucket by XMLHttpRequest, so a fake one stands in
 * (`bucket.ts`); the ticket, the single and readiness go by a fake fetch.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, defineModule, type RefUploadEntry } from "@/kernel";

import type { FullTrack, TrackAudio } from "../../web/api";
import { ACCEPT, MANAGE, MAX_MASTER_BYTES, NOT_AUDIO, TOO_LARGE } from "../../web/api";
import discography from "../../web/module.web";
import uploader from "../../web/singles";
import { BUCKET, Bucket, TICKET, UPLOADS, fakeBucket, put, ticket, ticketInParts } from "./bucket";

const ID = "21111111-1111-4111-8111-111111111111";
const RELEASE = "11111111-1111-4111-8111-111111111111";

/** discography's one refs.upload offer, or the test fails here. */
function offer(): RefUploadEntry {
  const offers: RefUploadEntry[] = discography.slots?.["refs.upload"] ?? [];
  const [found] = offers;
  if (!found || offers.length !== 1) throw new Error(`Expected one offer, saw ${String(offers.length)}.`);
  return found;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function file(name = "Night Drive.wav", size = 3000): File {
  const made = new File([new Uint8Array(Math.min(size, 16))], name, { type: "audio/wav" });
  Object.defineProperty(made, "size", { value: size });
  return made;
}

function audio(overrides: Partial<TrackAudio> = {}): TrackAudio {
  return {
    state: "processing",
    plays_from: null,
    percent: 0,
    error: null,
    error_words: null,
    master_name: "Night Drive.wav",
    master_bytes: 3000,
    soundcloud_url: null,
    soundcloud_kind: null,
    bandcamp_url: null,
    duration_ms: null,
    stream_url: null,
    ...overrides,
  };
}

function fullTrack(overrides: Partial<TrackAudio> = {}, release: Pick<FullTrack, "release_status" | "publish_when_ready"> = { release_status: "draft", publish_when_ready: true }): FullTrack {
  return {
    ...release,
    id: ID,
    version: 1,
    release_id: RELEASE,
    release_title: "Night Drive",
    number: 1,
    title: "Night Drive",
    slug: "night-drive",
    explicit: false,
    audio: audio(overrides),
    has_lyrics: false,
    credit_count: 0,
    lyrics: "",
    credits: [],
    peaks: null,
    path: "/music/night-drive/night-drive",
  };
}

function problemBody(status: number, code: string, detail: string) {
  return { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code };
}

/** A fetch that answers GET /admin/tracks/{id} with `answer`, keeping what it was sent. */
function trackRead(answer: { status: number; body: unknown }) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      sent.push(request);
      if (request.method !== "GET" || new URL(request.url).pathname !== `/api/discography/admin/tracks/${ID}`) {
        return Promise.reject(new TypeError("Failed to fetch"));
      }
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } }));
    }),
  );
  return sent;
}

describe("Upload a track, the offer (refs.upload)", () => {
  it("offers to make a track from a file, several at once, to whoever manages the library", () => {
    expect(defineModule(discography)).toBe(discography);
    expect({ ...offer(), lazy: undefined }).toEqual({
      type: "discography.track",
      label: "Upload a track",
      hint: "WAV, AIFF, FLAC, Ogg or MP3, up to 500 MB each. Each one goes into Music as a single, named after its file.",
      into: "Music",
      accept: ACCEPT,
      multiple: true,
      permission: MANAGE,
      lazy: undefined,
    });
  });

  it("loads the uploader this file gives", async () => {
    expect((await offer().lazy()).default).toBe(uploader);
  });
});

const SINGLES = "/api/discography/admin/singles";

/** The site: a ticket for each file, once `ready`, a link for each part asked for, and `answer` for the single made with it. Keeps what it was sent. */
function site(answer: { status: number; body: unknown } = { status: 201, body: fullTrack() }, given = ticket(), ready: Promise<void> = Promise.resolve()) {
  const sent: { route: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const route = `${request.method} ${new URL(request.url).pathname}`;
      const text = await request.text();
      const body = text ? (JSON.parse(text) as unknown) : null;
      sent.push({ route, body });
      if (route === `POST ${UPLOADS}`) await ready;
      const numbers = (body as { numbers?: number[] } | null)?.numbers ?? [];
      const answers: Record<string, { status: number; body: unknown }> = {
        [`POST ${UPLOADS}`]: { status: 201, body: given },
        [`POST ${UPLOADS}/${TICKET}/parts`]: { status: 200, body: { links: numbers.map((number) => ({ number, url: `${BUCKET}?partNumber=${String(number)}` })) } },
        [`POST ${SINGLES}`]: answer,
        [`DELETE ${UPLOADS}/${TICKET}`]: { status: 204, body: null },
      };
      const found = answers[route];
      if (!found) throw new TypeError("Failed to fetch");
      const type = found.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(found.body === null ? null : JSON.stringify(found.body), { status: found.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

describe("Upload a track, the file sent (0.1.9, decision 0117)", () => {
  beforeEach(fakeBucket);

  it("sends the file to the bucket, tells its bytes as they go, and makes the single with its ticket", async () => {
    const sent = site();
    Bucket.held = true;
    const told: number[] = [];
    const sending = uploader.upload(file("Night Drive.wav", 3000), (bytes) => told.push(bytes), new AbortController().signal);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    expect(put().url).toBe(BUCKET);
    expect(put().headers).toEqual({ "content-type": "audio/wav" });
    expect(sent).toEqual([{ route: `POST ${UPLOADS}`, body: { filename: "Night Drive.wav", size: 3000 } }]);
    put().progress(1200);
    expect(told.at(-1)).toBe(1200);
    put().land();
    await expect(sending).resolves.toEqual({ id: ID, title: "Night Drive" });
    expect(sent.at(-1)).toEqual({ route: `POST ${SINGLES}`, body: { upload_id: TICKET } });
    expect(told.at(-1)).toBe(3000);
  });

  it("throws the site's refusal, its words for the file's row, and gives the ticket up", async () => {
    const words = "That isn't audio this site reads: upload WAV, AIFF, FLAC, Ogg or MP3.";
    const sent = site({ status: 415, body: problemBody(415, "discography.not_audio", words) });
    const refused = await uploader.upload(file("notes.wav"), () => undefined, new AbortController().signal).catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(ApiProblem);
    expect(refused).toMatchObject({ status: 415, code: "discography.not_audio", message: words });
    await vi.waitFor(() => {
      expect(sent.at(-1)?.route).toBe(`DELETE ${UPLOADS}/${TICKET}`);
    });
  });

  it.each([
    ["over 500 MB", MAX_MASTER_BYTES + 1, { status: 413, code: "discography.too_large", message: TOO_LARGE }],
    ["with nothing in it", 0, { status: 415, code: "discography.not_audio", message: NOT_AUDIO }],
  ])("refuses a file %s before anything is sent", async (_what, size, words) => {
    const sent = site();
    const refused = await uploader.upload(file("huge.wav", size), () => undefined, new AbortController().signal).catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(ApiProblem);
    expect(refused).toMatchObject(words);
    expect(sent).toEqual([]);
    expect(Bucket.puts).toEqual([]);
  });

  it("stops sending when the picker cancels, gives the ticket up, and sends nothing once it has", async () => {
    const sent = site();
    Bucket.held = true;
    const cancel = new AbortController();
    const sending = uploader.upload(file(), () => undefined, cancel.signal);
    const stopped = expect(sending).rejects.toMatchObject({ name: "AbortError" });
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    cancel.abort();
    await stopped;
    expect(put().aborted).toBe(true);
    await vi.waitFor(() => {
      expect(sent.at(-1)?.route).toBe(`DELETE ${UPLOADS}/${TICKET}`);
    });

    const before = sent.length;
    await expect(uploader.upload(file(), () => undefined, cancel.signal)).rejects.toMatchObject({ name: "AbortError" });
    expect(sent).toHaveLength(before);
  });

  it("asks a link for each part of a big file, sends each its own bytes, and makes the single once they're all up", async () => {
    const sent = site(undefined, ticketInParts(4, 3));
    const told: number[] = [];
    const big = new File([new Uint8Array(10)], "Night Drive.wav", { type: "audio/wav" });
    await expect(uploader.upload(big, (bytes) => told.push(bytes), new AbortController().signal)).resolves.toEqual({ id: ID, title: "Night Drive" });

    const asked = sent.filter((each) => each.route === `POST ${UPLOADS}/${TICKET}/parts`).flatMap((each) => (each.body as { numbers: number[] }).numbers);
    expect(asked.sort()).toEqual([1, 2, 3]);
    const parts = Bucket.puts.map((each) => ({ url: each.url, size: each.size, headers: each.headers })).sort((a, b) => a.url.localeCompare(b.url));
    expect(parts).toEqual([4, 4, 2].map((size, index) => ({ url: `${BUCKET}?partNumber=${String(index + 1)}`, size, headers: {} })));
    expect(sent.at(-1)).toEqual({ route: `POST ${SINGLES}`, body: { upload_id: TICKET } });
    expect(told.at(-1)).toBe(10);
  });

  it("stops at once when it's cancelled before its ticket has come, and gives up the one that comes late (CodeRabbit on #297)", async () => {
    let come: () => void = () => undefined;
    const sent = site(
      undefined,
      ticket(),
      new Promise((resolve) => {
        come = resolve;
      }),
    );
    const cancel = new AbortController();
    const sending = uploader.upload(file(), () => undefined, cancel.signal);
    const stopped = expect(sending).rejects.toMatchObject({ name: "AbortError" });
    await vi.waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    cancel.abort();
    await stopped;
    expect(sent).toHaveLength(1);

    come();
    await vi.waitFor(() => {
      expect(sent.at(-1)?.route).toBe(`DELETE ${UPLOADS}/${TICKET}`);
    });
    expect(Bucket.puts).toEqual([]);
  });

  it("tells the picker's row when the connection drops, sends the file again, and says when it goes on", async () => {
    site();
    Bucket.drops = 1;
    const waits: boolean[] = [];
    await expect(uploader.upload(file(), () => undefined, new AbortController().signal, (waiting) => waits.push(waiting))).resolves.toEqual({ id: ID, title: "Night Drive" });
    expect(waits[0]).toBe(true);
    expect(waits.at(-1)).toBe(false);
    expect(Bucket.puts).toHaveLength(2);
  });

  it("gives an upload that stopped for good its words, as a problem the row can say", async () => {
    vi.useFakeTimers();
    try {
      site();
      Bucket.drops = 99;
      const sending = uploader.upload(file(), () => undefined, new AbortController().signal).catch((error: unknown) => error);
      await vi.advanceTimersByTimeAsync(120_000);
      const refused = await sending;
      expect(refused).toBeInstanceOf(ApiProblem);
      expect(refused).toMatchObject({ status: 422, code: "discography.upload_stopped" });
      expect((refused as ApiProblem).detail).toMatch(/try again/i);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Upload a track, how far the single is from the site (0.1.6)", () => {
  it("says its stream file is being made, with its percent", async () => {
    const sent = trackRead({ status: 200, body: fullTrack({ percent: 64 }) });
    const cancel = new AbortController();
    await expect(uploader.readiness?.(ID, cancel.signal)).resolves.toEqual({
      percent: 64,
      words: "A new single in Music. Making the stream file 64%: it's on the site once that's done.",
      failed: false,
    });
    const [read] = sent;
    expect(read?.signal.aborted).toBe(false);
    cancel.abort();
    expect(read?.signal.aborted).toBe(true);
  });

  it("leaves the percent out until the job has one", async () => {
    trackRead({ status: 200, body: fullTrack({ percent: null }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toEqual({
      percent: null,
      words: "A new single in Music. Making the stream file: it's on the site once that's done.",
      failed: false,
    });
  });

  it("says a stream file that failed kept the single a draft, and why", async () => {
    const why = "The file couldn't be read as audio. Export it again as WAV or FLAC.";
    trackRead({ status: 200, body: fullTrack({ state: "failed", percent: null, error: "discography.not_audio", error_words: why }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toEqual({
      percent: null,
      words: `A new single in Music, kept as a draft. ${why}`,
      failed: true,
    });
  });

  it("promises nothing of the site once someone scheduled the single themselves (CodeRabbit on #187)", async () => {
    trackRead({ status: 200, body: fullTrack({ percent: 64 }, { release_status: "scheduled", publish_when_ready: false }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toEqual({
      percent: 64,
      words: "A new single in Music. Making the stream file 64%.",
      failed: false,
    });
  });

  it("says a single someone published is on the site once its stream file is made", async () => {
    trackRead({ status: 200, body: fullTrack({ percent: 64 }, { release_status: "published", publish_when_ready: false }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toMatchObject({
      words: "A new single in Music. Making the stream file 64%: it's on the site once that's done.",
    });
  });

  it("calls a failed single a draft only while it is one (CodeRabbit on #187)", async () => {
    const why = "The stream file couldn't be made this time. Try again.";
    const failed = { state: "failed" as const, percent: null, error: "discography.process_failed", error_words: why };
    trackRead({ status: 200, body: fullTrack(failed, { release_status: "scheduled", publish_when_ready: false }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toEqual({
      percent: null,
      words: `A new single in Music. ${why}`,
      failed: true,
    });
  });

  it("answers null once the single is on the site", async () => {
    trackRead({ status: 200, body: fullTrack({ state: "ready", percent: 100, plays_from: "upload" }) });
    await expect(uploader.readiness?.(ID, new AbortController().signal)).resolves.toBeNull();
  });
});
