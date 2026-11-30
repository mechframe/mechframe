/**
 * discography 0.1.6's "Upload a track" (the video contract's §2 F, the slot
 * `refs.upload` of decision 0081): the offer a picker draws, a file sent as a
 * single with its bytes told as they go, and how far that single is from the
 * site. The upload goes by XMLHttpRequest, the one way a browser tells a body's
 * progress, so a fake one stands in; readiness reads through a fake fetch.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, defineModule, type RefUploadEntry } from "@/kernel";

import type { FullTrack, TrackAudio } from "../../web/api";
import { ACCEPT, MANAGE, MAX_MASTER_BYTES, TOO_LARGE } from "../../web/api";
import discography from "../../web/module.web";
import uploader, { SINGLES } from "../../web/singles";

const ID = "21111111-1111-4111-8111-111111111111";
const RELEASE = "11111111-1111-4111-8111-111111111111";

/** One request as the fake XMLHttpRequest saw it, answered by the test. */
class FakeXhr {
  static made: FakeXhr[] = [];
  method = "";
  url = "";
  body: unknown = null;
  status = 0;
  responseText = "";
  aborted = false;
  sent = false;
  type = "application/json";
  upload: { onprogress: ((event: { loaded: number; total: number }) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;

  constructor() {
    FakeXhr.made.push(this);
  }

  open(method: string, url: string): void {
    this.method = method;
    this.url = url;
  }

  send(body: unknown): void {
    this.sent = true;
    this.body = body;
  }

  abort(): void {
    this.aborted = true;
    this.onabort?.();
  }

  getResponseHeader(name: string): string | null {
    return name.toLowerCase() === "content-type" ? this.type : null;
  }

  progress(loaded: number, total: number): void {
    this.upload.onprogress?.({ loaded, total });
  }

  answer(status: number, body: unknown, type = status >= 400 ? "application/problem+json" : "application/json"): void {
    this.status = status;
    this.type = type;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }

  fail(): void {
    this.onerror?.();
  }
}

/** The one request the fake saw, or the test fails here. */
function only(): FakeXhr {
  const [xhr] = FakeXhr.made;
  if (!xhr || FakeXhr.made.length !== 1) throw new Error(`Expected one request, saw ${String(FakeXhr.made.length)}.`);
  return xhr;
}

/** discography's one refs.upload offer, or the test fails here. */
function offer(): RefUploadEntry {
  const offers: RefUploadEntry[] = discography.slots?.["refs.upload"] ?? [];
  const [found] = offers;
  if (!found || offers.length !== 1) throw new Error(`Expected one offer, saw ${String(offers.length)}.`);
  return found;
}

function fakeXhr(): void {
  FakeXhr.made = [];
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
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
      hint: "WAV, AIFF, FLAC, Ogg or MP3, up to 60 MB each. Each one goes into Music as a single, named after its file.",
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

describe("Upload a track, the file sent (0.1.6)", () => {
  it("sends the file as a single, tells its bytes as they go, and answers the track made", async () => {
    fakeXhr();
    const told: number[] = [];
    const sending = uploader.upload(file("Night Drive.wav", 3000), (bytes) => told.push(bytes), new AbortController().signal);
    const xhr = only();
    expect([xhr.method, xhr.url]).toEqual(["POST", SINGLES]);
    expect(xhr.body).toBeInstanceOf(FormData);
    expect(((xhr.body as FormData).get("file") as File).name).toBe("Night Drive.wav");

    xhr.progress(1200, 3300);
    xhr.progress(3300, 3300); // the form's own bytes too: never more than the file's
    xhr.answer(201, fullTrack());
    await expect(sending).resolves.toEqual({ id: ID, title: "Night Drive" });
    expect(told).toEqual([1200, 3000]);
  });

  it("throws the site's refusal, its words for the file's row", async () => {
    fakeXhr();
    const sending = uploader.upload(file("notes.wav"), () => undefined, new AbortController().signal);
    const words = "That isn't audio this site reads: upload WAV, AIFF, FLAC, Ogg or MP3.";
    only().answer(415, problemBody(415, "discography.not_audio", words));
    const refused = await sending.catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(ApiProblem);
    expect(refused).toMatchObject({ status: 415, code: "discography.not_audio", message: words });
  });

  it("refuses a file over 60 MB before anything is sent, with the FLAC words", async () => {
    fakeXhr();
    const refused = await uploader
      .upload(file("huge.wav", MAX_MASTER_BYTES + 1), () => undefined, new AbortController().signal)
      .catch((error: unknown) => error);
    expect(refused).toBeInstanceOf(ApiProblem);
    expect(refused).toMatchObject({ status: 413, code: "discography.too_large", message: TOO_LARGE });
    expect(FakeXhr.made).toEqual([]);
  });

  it("stops sending when the picker cancels, and sends nothing once it has", async () => {
    fakeXhr();
    const cancel = new AbortController();
    const sending = uploader.upload(file(), () => undefined, cancel.signal);
    cancel.abort();
    await expect(sending).rejects.toMatchObject({ name: "AbortError" });
    expect(only().aborted).toBe(true);

    await expect(uploader.upload(file(), () => undefined, cancel.signal)).rejects.toMatchObject({ name: "AbortError" });
    expect(FakeXhr.made).toHaveLength(1);
  });

  it("says the site couldn't be reached when the connection drops", async () => {
    fakeXhr();
    const sending = uploader.upload(file(), () => undefined, new AbortController().signal);
    only().fail();
    await expect(sending).rejects.toMatchObject({ code: "kernel.unreachable" });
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
