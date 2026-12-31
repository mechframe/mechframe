/**
 * media 0.2.0's videos in the browser (`dev plans/contracts/video-and-players.md`
 * §2 D and §7): an MP4's codecs read from its boxes (fixtures built here with
 * `avc1` and `hev1`), the first frame drawn at most 1920 wide to a WebP, the
 * `refs.upload` entry, and the Video tab's states. Every answer comes from a
 * fetch that answers by method and path.
 */
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem } from "@/kernel";
import { renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import type { Video } from "../../web/api";
import uploader from "../../web/components/videoUploader";
import { FRAME_WIDTH, VideoRefused, check, codecProblem, firstFrame, measure, mp4Codecs, replaceVideo, titleOf, videoType } from "../../web/components/videos";
import media from "../../web/module.web";
import AdminMedia from "../../web/pages/AdminMedia";
import { VideoTab, length, size } from "../../web/pages/VideoTab";

// --- MP4 fixtures: just the boxes the check reads ---------------------------------------

type Bytes = Uint8Array<ArrayBuffer>;

function box(type: string, ...parts: Bytes[]): Bytes {
  const body = parts.reduce((sum, part) => sum + part.length, 0);
  const out = new Uint8Array(8 + body);
  new DataView(out.buffer).setUint32(0, 8 + body);
  for (let at = 0; at < 4; at += 1) out[4 + at] = type.charCodeAt(at);
  let at = 8;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

function bytes(...values: number[]): Bytes {
  return new Uint8Array(values);
}

function text(words: string): Bytes {
  return Uint8Array.from({ length: words.length }, (_, at) => words.charCodeAt(at));
}

function track(handler: string, format: string): Bytes {
  // hdlr: version and flags, pre_defined, then the handler's type.
  const hdlr = box("hdlr", bytes(0, 0, 0, 0), bytes(0, 0, 0, 0), text(handler), new Uint8Array(12));
  // stsd: version and flags, one entry, then the entry (a box named by its format).
  const stsd = box("stsd", bytes(0, 0, 0, 0), bytes(0, 0, 0, 1), box(format, new Uint8Array(16)));
  return box("trak", box("tkhd", new Uint8Array(12)), box("mdia", box("mdhd", new Uint8Array(12)), hdlr, box("minf", box("stbl", stsd))));
}

function mp4(tracks: Bytes[], { moovLast = false } = {}): File {
  const ftyp = box("ftyp", text("isom"), bytes(0, 0, 2, 0), text("isomavc1"));
  const moov = box("moov", box("mvhd", new Uint8Array(12)), ...tracks);
  const mdat = box("mdat", new Uint8Array(64));
  const parts = moovLast ? [ftyp, mdat, moov] : [ftyp, moov, mdat];
  return new File(parts, "Live at the Paradise.mp4", { type: "video/mp4" });
}

function trackWith(handler: string, entry: Bytes): Bytes {
  const hdlr = box("hdlr", bytes(0, 0, 0, 0), bytes(0, 0, 0, 0), text(handler), new Uint8Array(12));
  const stsd = box("stsd", bytes(0, 0, 0, 0), bytes(0, 0, 0, 1), entry);
  return box("trak", box("mdia", hdlr, box("minf", box("stbl", stsd))));
}

/**
 * An `mp4a` entry whose `esds` names its object type (0x40 MPEG-4 audio, 0x6b MP3) and, for
 * MPEG-4 audio, its AudioSpecificConfig's object type (2 AAC-LC, 5 HE-AAC, 34 MP3).
 */
function mp4a(objectType: number, audioType?: number): Bytes {
  // DecoderConfigDescriptor: the object type, the stream type, a 3-byte buffer size and two 4-byte rates.
  const config = bytes(objectType, 0x15, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
  // Types past 30 escape: five bits of 31, then six of the type less 32.
  const asc = audioType === undefined ? [] : audioType < 31 ? [audioType << 3, 0x10] : [(31 << 3) | ((audioType - 32) >> 3), ((audioType - 32) & 7) << 5];
  const specific = audioType === undefined ? new Uint8Array(0) : bytes(0x05, 0x02, ...asc);
  const decoder = bytes(0x04, config.length + specific.length);
  const es = bytes(0x03, 3 + decoder.length + config.length + specific.length, 0, 1, 0);
  return box("mp4a", new Uint8Array(28), box("esds", bytes(0, 0, 0, 0), es, decoder, config, specific));
}

describe("an MP4's codecs", () => {
  it("reads the sound's own object type from its esds, and refuses MP3 under mp4a (CodeRabbit on #188)", async () => {
    const heAac = await mp4Codecs(mp4([track("vide", "avc1"), trackWith("soun", mp4a(0x40, 5))]));
    expect(heAac.audio).toEqual(["mp4a.40.5"]);
    expect(codecProblem(heAac)).toBeNull();
    const mp3 = await mp4Codecs(mp4([track("vide", "avc1"), trackWith("soun", mp4a(0x6b))]));
    expect(mp3.audio).toEqual(["mp4a.6b"]);
    expect(codecProblem(mp3)).toMatch(/sound isn't AAC/);
  });

  it("refuses MPEG-4 audio that isn't AAC, and sound whose codec it can't read (CodeRabbit on #188)", async () => {
    const layer3 = await mp4Codecs(mp4([track("vide", "avc1"), trackWith("soun", mp4a(0x40, 34))]));
    expect(layer3.audio).toEqual(["mp4a.40.34"]);
    expect(codecProblem(layer3)).toMatch(/sound isn't AAC/);
    const unread = await mp4Codecs(mp4([track("vide", "avc1"), track("soun", "mp4a")]));
    expect(unread.audio).toEqual(["mp4a"]);
    expect(codecProblem(unread)).toMatch(/sound isn't AAC/);
    const silent = await mp4Codecs(mp4([track("vide", "avc1")]));
    expect(codecProblem(silent)).toBeNull(); // a video with no sound is fine
  });

  it("gives up on a file of too many top-level boxes rather than read them all", async () => {
    const free = Array.from({ length: 70 }, () => box("free", new Uint8Array(8)));
    const file = new File([box("ftyp", text("isom")), ...free, box("moov")], "boxes.mp4", { type: "video/mp4" });

    await expect(mp4Codecs(file)).rejects.toThrow("laid out in a way this page can't check");
  });

  it("reads H.264 and AAC, and takes them", async () => {
    const codecs = await mp4Codecs(mp4([track("vide", "avc1"), trackWith("soun", mp4a(0x40, 2))]));

    expect(codecs).toEqual({ video: ["avc1"], audio: ["mp4a.40.2"] });
    expect(codecProblem(codecs)).toBeNull();
  });

  it("finds the boxes after the picture too, as an export not made for the web lays them out", async () => {
    const codecs = await mp4Codecs(mp4([track("vide", "avc3"), track("soun", "mp4a")], { moovLast: true }));

    expect(codecs).toEqual({ video: ["avc3"], audio: ["mp4a"] });
  });

  it("refuses HEVC, sound that isn't AAC, and a file with no picture", async () => {
    const hevc = await mp4Codecs(mp4([track("vide", "hev1"), track("soun", "mp4a")]));
    expect(codecProblem(hevc)).toMatch(/isn't H\.264/);
    const ac3 = await mp4Codecs(mp4([track("vide", "avc1"), track("soun", "ac-3")]));
    expect(codecProblem(ac3)).toMatch(/sound isn't AAC/);
    const silent = await mp4Codecs(mp4([track("soun", "mp4a")]));
    expect(codecProblem(silent)).toMatch(/no picture/);
  });

  it("refuses a file that isn't a whole MP4", async () => {
    const cut = new File([box("ftyp", text("isom"))], "cut.mp4", { type: "video/mp4" });

    await expect(mp4Codecs(cut)).rejects.toBeInstanceOf(VideoRefused);
  });
});

describe("before a byte is sent", () => {
  it("takes MP4 and WebM by type, or by name when the browser gives none", () => {
    expect(videoType(new File(["x"], "a.mp4", { type: "video/mp4" }))).toBe("video/mp4");
    expect(videoType(new File(["x"], "a.webm", { type: "" }))).toBe("video/webm");
    expect(videoType(new File(["x"], "a.mov", { type: "video/quicktime" }))).toBeNull();
  });

  it("refuses another type, and HEVC, with the words to fix it", async () => {
    await expect(check(new File(["x"], "Clip.mov", { type: "video/quicktime" }))).rejects.toThrow("Clip.mov isn't an MP4 or WebM");
    await expect(check(mp4([track("vide", "hev1")]))).rejects.toThrow(/isn't H\.264/);
  });

  it("titles a video from its file's name", () => {
    expect(titleOf(new File(["x"], "Live at the Paradise.mp4"))).toBe("Live at the Paradise");
  });
});

describe("the first frame", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("is drawn at most 1920 wide, the video's shape, to a WebP", async () => {
    const drawImage = vi.fn();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage } as unknown as CanvasRenderingContext2D);
    const toBlob = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (this: HTMLCanvasElement, done: BlobCallback, type?: string) {
      done(new Blob([`${String(this.width)}x${String(this.height)}`], type ? { type } : {}));
    });
    const element = document.createElement("video");
    Object.defineProperties(element, { videoWidth: { value: 3840 }, videoHeight: { value: 2160 }, currentTime: { value: 0, writable: true } });

    const frame = await firstFrame(element);

    expect(FRAME_WIDTH).toBe(1920);
    expect(drawImage).toHaveBeenCalledWith(element, 0, 0, 1920, 1080);
    expect(toBlob.mock.calls[0]?.[1]).toBe("image/webp");
    expect(frame.type).toBe("image/webp");
    expect(await frame.text()).toBe("1920x1080");
  });
});

describe("Upload a video, where another module adds one", () => {
  it("is offered through refs.upload to whoever may upload a video", () => {
    const [entry] = media.slots?.["refs.upload"] ?? [];

    expect(entry).toMatchObject({
      type: "media.video",
      label: "Upload a video",
      hint: "MP4 or WebM, up to 500 MB. It goes into Media too.",
      into: "Media",
      accept: "video/mp4,video/webm",
      multiple: false,
      permission: "media.video.upload",
    });
  });

  it("refuses a file with an ApiProblem whose words go on its row", async () => {
    const refused = uploader.upload(new File(["x"], "Clip.mov", { type: "video/quicktime" }), () => undefined, new AbortController().signal);

    await expect(refused).rejects.toBeInstanceOf(ApiProblem);
    await expect(refused).rejects.toMatchObject({ detail: expect.stringContaining("isn't an MP4 or WebM") as unknown });
  });
});

// --- the Video tab ----------------------------------------------------------------------

// An upload outlives its page and holds the tab: one a test leaves going would hold it in the next test too.
const holds = vi.hoisted(() => new Set<(holds: boolean) => void>());
vi.mock("../../web/components/tab", async (original) => {
  const real = await original<{ tabHold: () => (holds: boolean) => void }>();
  return {
    tabHold: () => {
      const hold = real.tabHold();
      holds.add(hold);
      return hold;
    },
  };
});

type Answer = { status: number; body?: unknown };

function routed(answers: Record<string, Answer>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const found = answers[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      return Promise.resolve(
        new Response(found.body === undefined ? null : JSON.stringify(found.body), {
          status: found.status,
          headers: { "content-type": found.status >= 400 ? "application/problem+json" : "application/json" },
        }),
      );
    }),
  );
}

afterEach(() => {
  for (const hold of holds) hold(false);
  holds.clear();
  vi.unstubAllGlobals();
});

function video(overrides: Partial<Video> = {}): Video {
  const id = overrides.id ?? "33333333-3333-4333-8333-333333333333";
  return {
    id,
    version: 1,
    title: "Live at the Paradise",
    src: `https://files.test/media/videos/${id}/a.mp4`,
    content_type: "video/mp4",
    bytes: 412 * 1024 * 1024,
    duration_ms: 192_000,
    width: 1920,
    height: 1080,
    filename: "video-2.mp4",
    poster: { url: `https://files.test/media/videos/${id}/frame-1-1920.webp`, srcset: `https://files.test/media/videos/${id}/frame-1-1920.webp 1920w`, width: 1920, height: 1080 },
    poster_image_id: null,
    captions: `https://files.test/media/videos/${id}/c.vtt`,
    youtube_url: null,
    youtube_id: null,
    uploaded_by: { id: "44444444-4444-4444-8444-444444444444", name: "Big Haas" },
    created_at: "2026-11-30T12:00:00+00:00",
    ...overrides,
  };
}

const staff = testUser({
  roles: ["member", "editor"],
  second_factor: true,
  permissions: ["media.image.upload", "media.image.manage", "media.video.upload", "media.video.manage"],
});
const CAPTIONED = video();
const BARE = video({ id: "55555555-5555-4555-8555-555555555555", filename: "video-4.webm", content_type: "video/webm", captions: null, title: "Cypher" });

describe("the Video tab", () => {
  it("says a length and a size as people read them", () => {
    expect(length(192_000)).toBe("3:12");
    expect(length(3_725_000)).toBe("1:02:05");
    expect(size(412 * 1024 * 1024)).toBe("412 MB");
  });

  it("lists the videos, calls out those without captions, and shows one with where it's used", async () => {
    routed({
      "GET /api/media/admin/videos": { status: 200, body: { items: [CAPTIONED, BARE], next_cursor: null, no_captions: 1 } },
      [`GET /api/media/admin/videos/${CAPTIONED.id}`]: {
        status: 200,
        body: { ...CAPTIONED, used_in: [{ label: "Videos player", link: "/admin/featured?slot=videos" }] },
      },
    });
    renderWithKernel(<AdminMedia />, { path: "/admin/media?tab=video", session: staff });

    expect(await screen.findByRole("tab", { name: "Video", selected: true })).toBeInTheDocument();
    expect(await screen.findByText("1 video has no captions")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fix it" })).toHaveAttribute("href", "/admin/media?tab=video&no_captions=1");
    expect(screen.getByText("MP4 or WebM, up to 500 MB each.")).toBeInTheDocument();
    const bare = screen.getByRole("button", { name: "3:12 video-4.webm No captions, Cypher" });
    expect(within(bare).getByText("No captions")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "3:12 video-2.mp4, Live at the Paradise" }));
    // An example of a link, faint in the empty box, and never a value a save could send.
    const link = await screen.findByRole("textbox", { name: "YouTube link (optional)" });
    expect(link).toHaveAttribute("placeholder", "https://youtu.be/…");
    expect(link).toHaveValue("");
    expect(screen.queryByText(/not saved/)).toBeNull();

    expect(await screen.findByRole("link", { name: "Videos player" })).toHaveAttribute("href", "/admin/featured?slot=videos");
    expect(screen.getByText("MP4: H.264 and AAC")).toBeInTheDocument();
    expect(screen.getByText("3:12, 1920 × 1080, 412 MB")).toBeInTheDocument();
    expect(screen.getByText("video-2.vtt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByText("A file that's in use can't be deleted until it's removed from those pages.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Replace the file" })).toBeNull();
  });

  it("refuses a file over 500 MB before it's sent, as the board says", async () => {
    routed({ "GET /api/media/admin/videos": { status: 200, body: { items: [], next_cursor: null, no_captions: 0 } } });
    renderWithKernel(<AdminMedia />, { path: "/admin/media?tab=video", session: staff });
    const huge = new File(["x"], "video-6.mp4", { type: "video/mp4" });
    Object.defineProperty(huge, "size", { value: 500 * 1024 * 1024 + 1 });

    await userEvent.upload(screen.getByLabelText("Upload a video"), huge);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("video-6.mp4 is over 500 MB, so it wasn't uploaded")).toBeInTheDocument();
    expect(within(alert).getByText("A video can be up to 500 MB. Export a smaller copy (MP4, H.264 and AAC) and upload that.")).toBeInTheDocument();
  });

  it("asks for nothing about videos while the Images tab is open", async () => {
    routed({ "GET /api/media/admin/images": { status: 200, body: { items: [], next_cursor: null, missing_alt: 0 } } });
    renderWithKernel(<AdminMedia />, { path: "/admin/media", session: staff });

    expect(await screen.findByRole("tab", { name: "Images", selected: true })).toBeInTheDocument();
    const asked = vi.mocked(fetch).mock.calls.map(([request]) => new URL((request as Request).url).pathname);
    expect(asked.some((path) => path.includes("/videos"))).toBe(false);
  });
});

describe("the Video tab's panel (Codex on #188)", () => {
  const PICKED = video({ poster_image_id: "66666666-6666-4666-8666-666666666666" });

  it("keeps a title typed but not saved when the poster changes", async () => {
    routed({
      "GET /api/media/admin/videos": { status: 200, body: { items: [PICKED], next_cursor: null, no_captions: 0 } },
      [`GET /api/media/admin/videos/${PICKED.id}`]: { status: 200, body: { ...PICKED, used_in: [] } },
      [`PATCH /api/media/admin/videos/${PICKED.id}`]: { status: 200, body: { ...PICKED, version: 2, poster_image_id: null, used_in: [] } },
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${PICKED.id}`, session: staff });
    const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    await userEvent.clear(title);
    await userEvent.type(title, "Live at the Paradise (full set)");
    await userEvent.click(screen.getByRole("button", { name: "Use the first frame" }));

    expect(await screen.findByRole("button", { name: "Use the first frame" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Title: what the site calls it" })).toHaveValue("Live at the Paradise (full set)");
  });

  it("plays with CORS, so captions from the bucket's own address load", async () => {
    routed({
      "GET /api/media/admin/videos": { status: 200, body: { items: [CAPTIONED], next_cursor: null, no_captions: 0 } },
      [`GET /api/media/admin/videos/${CAPTIONED.id}`]: { status: 200, body: { ...CAPTIONED, used_in: [] } },
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${CAPTIONED.id}`, session: staff });

    await userEvent.click(await screen.findByRole("button", { name: "Play Live at the Paradise" }));

    const player = document.querySelector("video.mf-media-player");
    expect(player).toHaveAttribute("crossorigin", "anonymous");
    expect(player?.querySelector("track")).toHaveAttribute("src", CAPTIONED.captions);
  });
});

describe("a draft's version (CodeRabbit on #188)", () => {
  it("saves against the version it was typed on, carried past the panel's own poster change", async () => {
    const picked = video({ poster_image_id: "66666666-6666-4666-8666-666666666666" });
    const sent: { version: number }[] = [];
    let version = 1;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        const path = new URL(request.url).pathname;
        const answer = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
        if (request.method === "GET" && path === "/api/media/admin/videos") return answer({ items: [picked], next_cursor: null, no_captions: 0 });
        if (path !== `/api/media/admin/videos/${picked.id}`) throw new TypeError("Failed to fetch");
        if (request.method === "GET") return answer({ ...picked, version, used_in: [] });
        const body = (await request.json()) as { version: number };
        sent.push(body);
        version += 1;
        return answer({ ...picked, version, poster_image_id: null, used_in: [] });
      }),
    );
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${picked.id}`, session: staff });
    const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    await userEvent.type(title, " (full set)");
    await userEvent.click(screen.getByRole("button", { name: "Use the first frame" }));
    expect(await screen.findByRole("button", { name: "Use the first frame" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => {
      expect(sent).toHaveLength(2);
    });
    expect(sent.map((each) => each.version)).toEqual([1, 2]);
  });
});

describe("a draft's version past a captions change (Codex on #188)", () => {
  it("saves against the version the panel's own captions change gave", async () => {
    const sent: { method: string; version?: number }[] = [];
    let version = 1;
    let captions: string | null = CAPTIONED.captions;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        const path = new URL(request.url).pathname;
        const answer = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
        if (request.method === "GET" && path === "/api/media/admin/videos") return answer({ items: [CAPTIONED], next_cursor: null, no_captions: 0 });
        if (!path.startsWith(`/api/media/admin/videos/${CAPTIONED.id}`)) throw new TypeError("Failed to fetch");
        if (request.method === "GET") return answer({ ...CAPTIONED, version, captions, used_in: [] });
        if (request.method === "DELETE") {
          sent.push({ method: "DELETE" });
          version += 1;
          captions = null;
          return answer({ ...CAPTIONED, version, captions, used_in: [] });
        }
        const body = (await request.json()) as { version: number };
        sent.push({ method: request.method, version: body.version });
        version += 1;
        return answer({ ...CAPTIONED, version, captions, used_in: [] });
      }),
    );
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${CAPTIONED.id}`, session: staff });
    const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    await userEvent.type(title, " (full set)");
    // Short words in one row, each with its whole name for a screen reader (VM Website's WD4, the owner's pick).
    expect(screen.getByRole("button", { name: "Replace captions" })).toHaveTextContent(/^Replace$/);
    expect(screen.getByRole("button", { name: "Remove captions" })).toHaveTextContent(/^Remove$/);
    await userEvent.click(screen.getByRole("button", { name: "Remove captions" }));
    expect(await screen.findByRole("button", { name: "Add captions" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => {
      expect(sent).toHaveLength(2);
    });
    expect(sent).toEqual([{ method: "DELETE" }, { method: "PATCH", version: 2 }]);
  });
});

describe("an upload's row and its cancel (CodeRabbit on #188)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("offers Cancel until the file is in the bucket, even at 100% sent, then says Finishing", async () => {
    routed({ "GET /api/media/admin/videos": { status: 200, body: { items: [], next_cursor: null, no_captions: 0 } } });
    const row = { key: "a", name: "video-6.mp4", bytes: 100, sent: 100, finishing: false, waiting: false, cancel: vi.fn() };
    const sending = renderWithKernel(<VideoTab uploads={[row]} tooLarge={null} selected={null} onSelect={vi.fn()} held={null} onHold={vi.fn()} />, { path: "/admin/media?tab=video", session: staff });

    expect(await screen.findByRole("button", { name: "Cancel" })).toBeInTheDocument();
    sending.unmount();
    renderWithKernel(<VideoTab uploads={[{ ...row, finishing: true }]} tooLarge={null} selected={null} onSelect={vi.fn()} held={null} onHold={vi.fn()} />, { path: "/admin/media?tab=video", session: staff });
    expect(await screen.findByText("Finishing…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
  });

  it("stops measuring a file on cancel and lets go of its address", async () => {
    const revoke = vi.fn();
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:local/1"), revokeObjectURL: revoke }));
    const controller = new AbortController();

    const measuring = measure(new File(["x"], "Clip.webm", { type: "video/webm" }), controller.signal);
    controller.abort();

    await expect(measuring).rejects.toMatchObject({ name: "AbortError" });
    expect(revoke).toHaveBeenCalledWith("blob:local/1");
  });
});

describe("a save that crosses another's change (CodeRabbit on #188)", () => {
  it("keeps what was typed, and the next save goes over the version just read", async () => {
    const sent: number[] = [];
    let version = 1;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        const path = new URL(request.url).pathname;
        const answer = (body: unknown, status = 200) =>
          new Response(JSON.stringify(body), { status, headers: { "content-type": status >= 400 ? "application/problem+json" : "application/json" } });
        if (request.method === "GET" && path === "/api/media/admin/videos") return answer({ items: [CAPTIONED], next_cursor: null, no_captions: 0 });
        if (path !== `/api/media/admin/videos/${CAPTIONED.id}`) throw new TypeError("Failed to fetch");
        if (request.method === "GET") return answer({ ...CAPTIONED, version, used_in: [] });
        const body = (await request.json()) as { version: number };
        sent.push(body.version);
        if (sent.length === 1) {
          version = 2; // someone else saved meanwhile
          return answer({ type: "urn:mechframe:problem:media.changed", title: "Conflict", status: 409, detail: "Changed.", code: "media.changed", version: 2 }, 409);
        }
        version += 1;
        return answer({ ...CAPTIONED, version, title: "Live at the Paradise (full set)", used_in: [] });
      }),
    );
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${CAPTIONED.id}`, session: staff });
    const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    await userEvent.type(title, " (full set)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/What you typed is kept/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title: what the site calls it" })).toHaveValue("Live at the Paradise (full set)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => {
      expect(sent).toEqual([1, 2]);
    });
  });
});

describe("a captions change that crossed another's save (CodeRabbit on #188)", () => {
  it("leaves the draft on its own version, so its save meets the other change", async () => {
    const sent: number[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        const path = new URL(request.url).pathname;
        const answer = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
        if (request.method === "GET" && path === "/api/media/admin/videos") return answer({ items: [CAPTIONED], next_cursor: null, no_captions: 0 });
        if (!path.startsWith(`/api/media/admin/videos/${CAPTIONED.id}`)) throw new TypeError("Failed to fetch");
        if (request.method === "GET") return answer({ ...CAPTIONED, version: 1, used_in: [] });
        // Someone else saved version 2 meanwhile: the captions removal answers version 3.
        if (request.method === "DELETE") return answer({ ...CAPTIONED, version: 3, captions: null, used_in: [] });
        sent.push(((await request.json()) as { version: number }).version);
        return answer({ ...CAPTIONED, version: 4, captions: null, used_in: [] });
      }),
    );
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${CAPTIONED.id}`, session: staff });
    const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    await userEvent.type(title, " (full set)");
    await userEvent.click(screen.getByRole("button", { name: "Remove captions" }));
    expect(await screen.findByRole("button", { name: "Add captions" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => {
      expect(sent).toEqual([1]);
    });
  });
});

describe("reading an MP4 after a cancel (CodeRabbit on #188)", () => {
  it("starts no further read once cancelled", async () => {
    const controller = new AbortController();
    controller.abort();

    await expect(mp4Codecs(mp4([track("vide", "avc1")]), controller.signal)).rejects.toMatchObject({ name: "AbortError" });
  });
});

// --- Replace for a video (V1, `dev plans/contracts/video-replace.md`) ---------------------------

/** The bucket's side of an XMLHttpRequest PUT: held until the test lands it, aborted as the browser would. */
class Bucket {
  static puts: Bucket[] = [];
  upload: { onprogress: ((event: { loaded: number }) => void) | null } = { onprogress: null };
  status = 0;
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  url = "";
  aborted = false;
  open(_method: string, url: string) {
    this.url = url;
  }
  setRequestHeader() {
    return undefined;
  }
  send() {
    Bucket.puts.push(this);
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  progress(loaded: number) {
    this.upload.onprogress?.({ loaded });
  }
  land(status = 200) {
    this.status = status;
    this.onload?.();
  }
  drop() {
    this.onerror?.();
  }
}

const PLAYED = ["videoWidth", "videoHeight", "duration", "currentTime", "load", "src"] as const;
let saved: [string, PropertyDescriptor | undefined][] = [];

/** A browser that plays a 4-second 1280 × 720 WebM and draws its first frame, and a bucket that holds each PUT. */
function playable() {
  Bucket.puts = [];
  vi.stubGlobal("XMLHttpRequest", Bucket);
  Object.assign(URL, { createObjectURL: vi.fn(() => "blob:local/2"), revokeObjectURL: vi.fn() });
  saved = PLAYED.map((key) => [key, Object.getOwnPropertyDescriptor(HTMLVideoElement.prototype, key)]);
  Object.defineProperties(HTMLVideoElement.prototype, {
    videoWidth: { configurable: true, get: () => 1280 },
    videoHeight: { configurable: true, get: () => 720 },
    duration: { configurable: true, get: () => 4 },
    currentTime: { configurable: true, get: () => 0, set: () => undefined },
    load: { configurable: true, value: () => undefined },
    src: {
      configurable: true,
      get: () => "",
      set(this: HTMLVideoElement, value: string) {
        if (value) queueMicrotask(() => this.dispatchEvent(new Event("loadeddata")));
      },
    },
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((done: BlobCallback, type?: string) => {
    done(new Blob(["frame"], type ? { type } : {}));
  });
}

const TICKET = { id: "77777777-7777-4777-8777-777777777777", url: "https://bucket.test/uploads/7", headers: { "content-type": "video/webm" }, expires_at: "2026-12-02T23:00:00+00:00", parts: null };
/** The same for a big file: two parts of 1 KB, each on its own link (decision 0115). */
const IN_PARTS = { ...TICKET, url: null, headers: {}, parts: { size: 1024, count: 2 } };
const LINKS = { links: [1, 2].map((number) => ({ number, url: `https://bucket.test/uploads/7?part=${String(number)}` })) };
const RECUT = () => new File([new Uint8Array(2048)], "Recut.webm", { type: "video/webm" });

type Asked = { method: string; path: string; fields?: string[]; numbers?: number[] };

/** The video element as jsdom has it, after `playable`. */
function unplayable() {
  for (const [key, descriptor] of saved) {
    if (descriptor) Object.defineProperty(HTMLVideoElement.prototype, key, descriptor);
    else Reflect.deleteProperty(HTMLVideoElement.prototype, key);
  }
  saved = [];
}

/** The library's answers by method and path, and every request asked of it, with a form's field names and the parts a link was asked for. */
function library(answers: Record<string, Answer | Promise<Answer>>): Asked[] {
  const asked: Asked[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      const entry: Asked = { method: request.method, path };
      // The form's field names from its raw body: undici can't parse back a form jsdom's File went into.
      if ((request.headers.get("content-type") ?? "").startsWith("multipart/form-data")) {
        entry.fields = [...(await request.clone().text()).matchAll(/; name="([^"]+)"/g)].map((found) => found[1] ?? "").sort();
      }
      if (path.endsWith("/parts")) entry.numbers = ((await request.clone().json()) as { numbers: number[] }).numbers;
      asked.push(entry);
      const found = await answers[`${request.method} ${path}`];
      if (!found) throw new TypeError("Failed to fetch");
      return new Response(found.body === undefined ? null : JSON.stringify(found.body), {
        status: found.status,
        headers: { "content-type": found.status >= 400 ? "application/problem+json" : "application/json" },
      });
    }),
  );
  return asked;
}

const MISMATCH = { type: "urn:mechframe:problem:kernel.upload_mismatch", title: "Unprocessable", status: 422, detail: "That file isn't the video it says it is.", code: "kernel.upload_mismatch" };
/** What the library says when it finds the second part isn't in the bucket. */
const MISSING = { type: "urn:mechframe:problem:kernel.upload_missing", title: "Conflict", status: 409, detail: "The file isn't in the bucket yet.", code: "kernel.upload_missing", missing: [2] };

describe("a video's file replaced", () => {
  afterEach(() => {
    unplayable();
    vi.restoreAllMocks();
  });

  it("goes to the bucket on the video's own ticket and is made on its own path, with no title", async () => {
    playable();
    const asked = library({
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, filename: "Recut.webm", used_in: [] } },
    });

    const replaced = replaceVideo(BARE.id, RECUT(), () => undefined, new AbortController().signal);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    Bucket.puts[0]?.land();

    await expect(replaced).resolves.toMatchObject({ id: BARE.id, version: 2, filename: "Recut.webm" });
    expect(Bucket.puts[0]?.url).toBe(TICKET.url);
    expect(asked).toEqual([
      { method: "POST", path: `/api/media/admin/videos/${BARE.id}/uploads` },
      { method: "PUT", path: `/api/media/admin/videos/${BARE.id}/file`, fields: ["duration_ms", "frame", "height", "upload_id", "width"] },
    ]);
  });

  it("cancels its ticket on the video's own path when the library refuses the file", async () => {
    playable();
    const asked = library({
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 422, body: MISMATCH },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });

    const replaced = replaceVideo(BARE.id, RECUT(), () => undefined, new AbortController().signal);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    Bucket.puts[0]?.land();

    await expect(replaced).rejects.toMatchObject({ code: "kernel.upload_mismatch" });
    await vi.waitFor(() => {
      expect(asked.at(-1)).toEqual({ method: "DELETE", path: `/api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}` });
    });
  });

  it("goes in parts when it's big, each on a link from the video's own path", async () => {
    playable();
    const asked = library({
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: IN_PARTS },
      [`POST /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}/parts`]: { status: 200, body: LINKS },
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, used_in: [] } },
    });
    const sent = vi.fn();
    const finishing = vi.fn();

    const replaced = replaceVideo(BARE.id, RECUT(), sent, new AbortController().signal, finishing);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    expect(Bucket.puts.map((each) => each.url).sort()).toEqual(LINKS.links.map((link) => link.url));
    Bucket.puts[0]?.land();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(finishing).not.toHaveBeenCalled();
    Bucket.puts[1]?.land();

    await expect(replaced).resolves.toMatchObject({ version: 2 });
    expect(finishing.mock.calls).toEqual([[true]]);
    expect(sent).toHaveBeenLastCalledWith(2048);
    expect(asked.flatMap((each) => (each.numbers ? [each.numbers] : []))).toEqual([[1], [2]]);
    expect(asked.map((each) => `${each.method} ${each.path}`)).toEqual([
      `POST /api/media/admin/videos/${BARE.id}/uploads`,
      `POST /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}/parts`,
      `POST /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}/parts`,
      `PUT /api/media/admin/videos/${BARE.id}/file`,
    ]);
  });

  it("isn't finishing while a part the library never got is sent again (cubic on #292)", async () => {
    playable();
    const file = `PUT /api/media/admin/videos/${BARE.id}/file`;
    const answers: Record<string, Answer> = {
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: IN_PARTS },
      [`POST /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}/parts`]: { status: 200, body: LINKS },
      [file]: { status: 409, body: MISSING },
    };
    const asked = library(answers);
    const finishing = vi.fn();

    const replaced = replaceVideo(BARE.id, RECUT(), () => undefined, new AbortController().signal, finishing);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    Bucket.puts[0]?.land();
    Bucket.puts[1]?.land();
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(3);
    });
    expect(finishing.mock.calls).toEqual([[true], [false]]);
    expect(asked.flatMap((each) => (each.numbers ? [each.numbers] : []))).toEqual([[1], [2], [2]]);
    answers[file] = { status: 200, body: { ...BARE, version: 2, used_in: [] } };
    Bucket.puts[2]?.land();

    await expect(replaced).resolves.toMatchObject({ version: 2 });
    expect(finishing.mock.calls).toEqual([[true], [false], [true]]);
  });

  it("says why in the page's own words when the bucket won't take the file", async () => {
    playable();
    library({
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });

    const replaced = replaceVideo(BARE.id, RECUT(), () => undefined, new AbortController().signal);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    Bucket.puts[0]?.land(403);

    await expect(replaced).rejects.toEqual(new VideoRefused("The bucket didn't take the file. Try again."));
  });

  it("refuses a file that isn't MP4 or WebM before it asks for a ticket", async () => {
    const asked = library({});

    await expect(replaceVideo(BARE.id, new File(["x"], "Clip.mov", { type: "video/quicktime" }), () => undefined, new AbortController().signal)).rejects.toBeInstanceOf(VideoRefused);
    expect(asked).toEqual([]);
  });
});

describe("a big video from another module's picker", () => {
  afterEach(() => {
    unplayable();
    vi.restoreAllMocks();
  });

  it("tells its row when a part drops, and when it's on its way again", async () => {
    playable();
    library({
      "POST /api/media/admin/videos/uploads": { status: 201, body: IN_PARTS },
      [`POST /api/media/admin/videos/uploads/${TICKET.id}/parts`]: { status: 200, body: LINKS },
      [`DELETE /api/media/admin/videos/uploads/${TICKET.id}`]: { status: 204 },
    });
    const waiting: boolean[] = [];
    const controller = new AbortController();

    const upload = uploader.upload(RECUT(), () => undefined, controller.signal, (now) => waiting.push(now));
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    Bucket.puts[0]?.progress(512);
    expect(waiting).toEqual([]);
    Bucket.puts[1]?.drop();
    await vi.waitFor(() => {
      expect(waiting).toEqual([true]);
    });
    await vi.waitFor(
      () => {
        expect(Bucket.puts).toHaveLength(3);
      },
      { timeout: 3000 },
    );
    Bucket.puts[2]?.progress(512);
    await vi.waitFor(() => {
      expect(waiting).toEqual([true, false]);
    });

    controller.abort();
    await expect(upload).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("Replace in the video's panel", () => {
  afterEach(() => {
    unplayable();
    vi.restoreAllMocks();
  });

  const listed = { status: 200, body: { items: [BARE], next_cursor: null, no_captions: 1 } };
  const opened = { status: 200, body: { ...BARE, used_in: [] } };

  it("sits between Copy link and Delete, for who may manage videos only", async () => {
    library({ "GET /api/media/admin/videos": listed, [`GET /api/media/admin/videos/${BARE.id}`]: opened });
    const shown = renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

    const actions = (await screen.findByRole("button", { name: "Delete" })).parentElement as HTMLElement;
    expect(within(actions).getAllByRole("button").map((button) => button.textContent)).toEqual(["Copy link", "Replace", "Delete"]);
    expect(within(actions).getByLabelText("Replace the file")).toHaveAttribute("accept", "video/mp4,video/webm");
    shown.unmount();

    const uploader = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["media.image.upload", "media.video.upload"] });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: uploader });
    await screen.findByRole("button", { name: "Delete" });
    expect(screen.queryByRole("button", { name: "Replace" })).toBeNull();
  });

  it("says the connection dropped while a part waits to be sent again, then goes on", async () => {
    playable();
    library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: IN_PARTS },
      [`POST /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}/parts`]: { status: 200, body: LINKS },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

    await userEvent.upload(await screen.findByLabelText("Replace the file"), RECUT());
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    // There and empty from the start: a screen reader says what's put into it (WCAG's ARIA22).
    const row = screen.getByRole("progressbar", { name: "Replacing Recut.webm" }).parentElement as HTMLElement;
    const status = within(row).getByRole("status");
    expect(status).toBeEmptyDOMElement();
    act(() => {
      Bucket.puts[0]?.progress(512);
      Bucket.puts[1]?.drop();
    });

    expect(await screen.findByText("Connection dropped. Trying again.")).toBe(status);
    expect(within(row).getByText("25% of 2 KB")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByRole("progressbar", { name: "Replacing Recut.webm" })).toHaveAttribute("aria-valuenow", "25");
    await vi.waitFor(
      () => {
        expect(Bucket.puts).toHaveLength(3);
      },
      { timeout: 3000 },
    );
    act(() => {
      Bucket.puts[2]?.progress(512);
    });
    expect(await screen.findByText("50% of 2 KB")).not.toHaveAttribute("aria-hidden");
    expect(status).toBeEmptyDOMElement();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  });

  // The panel's row and the grid's are each wired on their own.
  for (const [where, label, begin, make] of [
    ["the panel", "Replace the file", `/api/media/admin/videos/${BARE.id}/uploads`, `PUT /api/media/admin/videos/${BARE.id}/file`],
    ["the grid", "Upload a video", "/api/media/admin/videos/uploads", "POST /api/media/admin/videos"],
  ] as const) {
    it(`gives Cancel back in ${where} while a part the library never got is sent again (cubic on #292)`, async () => {
      playable();
      library({
        "GET /api/media/admin/videos": listed,
        [`GET /api/media/admin/videos/${BARE.id}`]: opened,
        [`POST ${begin}`]: { status: 201, body: IN_PARTS },
        [`POST ${begin}/${TICKET.id}/parts`]: { status: 200, body: LINKS },
        [`DELETE ${begin}/${TICKET.id}`]: { status: 204 },
        [make]: { status: 409, body: MISSING },
      });
      renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

      await userEvent.upload(await screen.findByLabelText(label), RECUT());
      await vi.waitFor(() => {
        expect(Bucket.puts).toHaveLength(2);
      });
      act(() => {
        Bucket.puts[0]?.land();
        Bucket.puts[1]?.land();
      });
      await vi.waitFor(() => {
        expect(Bucket.puts).toHaveLength(3);
      });

      expect(await screen.findByRole("button", { name: "Cancel" })).toBeInTheDocument();
      expect(screen.queryByText("Finishing…")).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
      expect(Bucket.puts[2]?.aborted).toBe(true);
      expect(screen.queryByRole("progressbar")).toBeNull();
    });
  }

  it("puts the replace's row in the preview's place, holds the panel's buttons, and Cancel stops it", async () => {
    playable();
    const asked = library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

    await userEvent.upload(await screen.findByLabelText("Replace the file"), RECUT());
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    act(() => {
      Bucket.puts[0]?.progress(819);
    });

    const bar = await screen.findByRole("progressbar", { name: "Replacing Recut.webm" });
    expect(bar).toHaveAttribute("aria-valuenow", "39");
    expect(screen.getByText("Replacing Recut.webm")).toBeInTheDocument();
    expect(screen.getByText("39% of 2 KB")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play Cypher" })).toBeNull();
    for (const name of ["Copy link", "Replace", "Delete", "Save", "Pick from Media", "Add captions"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(Bucket.puts[0]?.aborted).toBe(true);
    expect(await screen.findByRole("button", { name: "Play Cypher" })).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.getByRole("button", { name: "Replace" })).toBeEnabled();
    await vi.waitFor(() => {
      expect(asked.at(-1)).toEqual({ method: "DELETE", path: `/api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}` });
    });
    expect(screen.queryByText(/didn't go through/)).toBeNull();
  });

  it("keeps a second replace's row when the first, cancelled while its ticket was asked for, ends after it starts (Codex and CodeRabbit on #209)", async () => {
    playable();
    const asked = library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });
    // The first ticket's answer waits until the second replace is sending.
    const answer = globalThis.fetch;
    let release: () => void = () => undefined;
    const held = new Promise<void>((done) => {
      release = done;
    });
    let first = true;
    vi.stubGlobal("fetch", async (request: Request) => {
      if (first && request.method === "POST" && new URL(request.url).pathname.endsWith("/uploads")) {
        first = false;
        await held;
      }
      return answer(request);
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

    await userEvent.upload(await screen.findByLabelText("Replace the file"), RECUT());
    await screen.findByRole("progressbar", { name: "Replacing Recut.webm" });
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.upload(screen.getByLabelText("Replace the file"), new File([new Uint8Array(4096)], "Second.webm", { type: "video/webm" }));
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });

    // The first's ticket comes back now: it was cancelled, so its ticket goes and it ends.
    release();
    await vi.waitFor(() => {
      expect(asked.filter((entry) => entry.method === "DELETE")).toHaveLength(1);
    });
    await act(() => new Promise((done) => setTimeout(done, 50)));

    expect(screen.getByRole("progressbar", { name: "Replacing Second.webm" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Replace" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(Bucket.puts[0]?.aborted).toBe(true);
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  it("says so once replaced, reads the new file's facts, and keeps a title typed to save on the new version", async () => {
    playable();
    const saved: number[] = [];
    const asked = library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, filename: "Recut.webm", bytes: 2048, duration_ms: 4000, width: 1280, height: 720, used_in: [] } },
      [`PATCH /api/media/admin/videos/${BARE.id}`]: { status: 200, body: { ...BARE, version: 3, filename: "Recut.webm", title: "Cypher (recut)", used_in: [] } },
    });
    const patch = vi.mocked(fetch).getMockImplementation();
    vi.mocked(fetch).mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = input as Request;
      if (request.method === "PATCH") saved.push(((await request.clone().json()) as { version: number }).version);
      return (patch as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>)(input, init);
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), " (recut)");

    await userEvent.upload(screen.getByLabelText("Replace the file"), RECUT());
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    act(() => {
      Bucket.puts[0]?.land();
    });

    expect(await screen.findByText("Replaced: every page that places it plays the new file.")).toBeInTheDocument();
    expect(await screen.findByText("Recut.webm", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText("0:04, 1280 × 720, 2 KB")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title: what the site calls it" })).toHaveValue("Cypher (recut)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => {
      expect(saved).toEqual([2]);
    });
    expect(asked.some((each) => each.method === "DELETE")).toBe(false);
  });

  it("leaves a draft on its own version when someone saved meanwhile, so its Save meets their change (CodeRabbit on #207)", async () => {
    playable();
    const saved: number[] = [];
    library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      // Version 2 was another editor's title; the replace made 3.
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 3, title: "Cypher (live)", filename: "Recut.webm", used_in: [] } },
      [`PATCH /api/media/admin/videos/${BARE.id}`]: { status: 200, body: { ...BARE, version: 4, title: "Cypher (recut)", used_in: [] } },
    });
    const answer = vi.mocked(fetch).getMockImplementation();
    vi.mocked(fetch).mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = input as Request;
      if (request.method === "PATCH") saved.push(((await request.clone().json()) as { version: number }).version);
      return (answer as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>)(input, init);
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), " (recut)");

    await userEvent.upload(screen.getByLabelText("Replace the file"), RECUT());
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    act(() => {
      Bucket.puts[0]?.land();
    });
    expect(await screen.findByText("Replaced: every page that places it plays the new file.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await vi.waitFor(() => {
      expect(saved).toEqual([1]);
    });
  });

  it("says what was refused, in the problem's words, and leaves the video as it was", async () => {
    playable();
    library({
      "GET /api/media/admin/videos": listed,
      [`GET /api/media/admin/videos/${BARE.id}`]: opened,
      [`POST /api/media/admin/videos/${BARE.id}/uploads`]: { status: 201, body: TICKET },
      [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 422, body: MISMATCH },
      [`DELETE /api/media/admin/videos/${BARE.id}/uploads/${TICKET.id}`]: { status: 204 },
    });
    renderWithKernel(<AdminMedia />, { path: `/admin/media?tab=video&video=${BARE.id}`, session: staff });

    await userEvent.upload(await screen.findByLabelText("Replace the file"), RECUT());
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    act(() => {
      Bucket.puts[0]?.land();
    });

    expect(await screen.findByText(MISMATCH.detail)).toBeInTheDocument();
    expect(screen.getByText(BARE.filename, { selector: "dd" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Play Cypher" })).toBeInTheDocument();
  });
});

describe("leaving Media while a file is going up (the owner, 2026-12-24)", () => {
  afterEach(() => {
    unplayable();
    vi.restoreAllMocks();
  });

  const PICTURE = {
    id: "66666666-6666-4666-8666-666666666666",
    filename: "door.png",
    alt: "",
    decorative: false,
    width: 800,
    height: 600,
    bytes: 2048,
    version: 1,
    url: "/img/door.png",
    srcset: "/img/door.png 800w",
    created_at: "2026-11-20T10:00:00+00:00",
    uses: [],
  };
  const other = { ...CAPTIONED, used_in: [] };
  const uploads = "/api/media/admin/videos/uploads";
  const replaces = `/api/media/admin/videos/${BARE.id}/uploads`;

  /** Media at `path` in the whole app, so a move to another page takes it away, with the library behind it. */
  function opened(path: string, answers: Record<string, Answer | Promise<Answer>> = {}) {
    playable();
    const asked = library({
      "GET /api/media/admin/videos": { status: 200, body: { items: [CAPTIONED, BARE], next_cursor: null, no_captions: 1 } },
      [`GET /api/media/admin/videos/${BARE.id}`]: { status: 200, body: { ...BARE, used_in: [] } },
      [`GET /api/media/admin/videos/${CAPTIONED.id}`]: { status: 200, body: other },
      "GET /api/media/admin/images": { status: 200, body: { items: [PICTURE], next_cursor: null, missing_alt: 1 } },
      [`GET /api/media/admin/images/${PICTURE.id}`]: { status: 200, body: PICTURE },
      [`POST ${uploads}`]: { status: 201, body: TICKET },
      [`DELETE ${uploads}/${TICKET.id}`]: { status: 204 },
      [`POST ${replaces}`]: { status: 201, body: TICKET },
      [`DELETE ${replaces}/${TICKET.id}`]: { status: 204 },
      ...answers,
    });
    return { asked, ...renderApp({ path, modules: [media], session: staff, strict: true }) };
  }

  /** `file` picked at `label`, and on its way to the bucket as the `nth` PUT. */
  async function send(label: string, file = RECUT(), nth = 1) {
    await userEvent.upload(await screen.findByLabelText(label), file);
    await vi.waitFor(() => {
      expect(Bucket.puts).toHaveLength(nth);
    });
  }

  /** Whether a closed tab or a reload gets the browser's own question. */
  function asksBeforeClosing(): boolean {
    const closing = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(closing);
    return closing.defaultPrevented;
  }

  const question = () => screen.findByRole("dialog", { name: "A file is still going up" });

  /** The page left for the Dashboard, with nothing asked. */
  async function leave(router: ReturnType<typeof opened>["router"]) {
    void router.navigate("/admin");
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
      expect(document.querySelector("input[type=file]")).toBeNull(); // drawn until the Dashboard's code is here
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  }

  it("goes on with new videos on another page, where a closed tab still asks, and says once each is in", async () => {
    const names = ["Recut.webm", "Two.webm"];
    const made = {
      ...BARE,
      get filename() {
        return names.shift(); // each video made has its own file's
      },
    };
    const { asked, router } = opened("/admin/media?tab=video", { "POST /api/media/admin/videos": { status: 201, body: made } });
    await screen.findByLabelText("Upload a video");
    expect(asksBeforeClosing()).toBe(false);
    await send("Upload a video");
    await send("Upload a video", new File([new Uint8Array(2048)], "Two.webm", { type: "video/webm" }), 2);
    expect(asksBeforeClosing()).toBe(true);

    await leave(router);
    expect(Bucket.puts.map((each) => each.aborted)).toEqual([false, false]);
    expect(asksBeforeClosing()).toBe(true);
    act(() => {
      Bucket.puts[0]?.land();
    });
    expect(await screen.findByText("Recut.webm is in the library.")).toBeInTheDocument();
    expect(asksBeforeClosing()).toBe(true); // the other one is still going
    expect(screen.queryByText("Two.webm is in the library.")).toBeNull();
    act(() => {
      Bucket.puts[1]?.land();
    });
    expect(await screen.findByText("Two.webm is in the library.")).toBeInTheDocument();
    expect(asked.filter((each) => each.method === "POST" && each.path === "/api/media/admin/videos")).toHaveLength(2);
    expect(asksBeforeClosing()).toBe(false);
  });

  it("lets go of the tab as soon as an upload is cancelled, its ticket still on its way (CodeRabbit on #300)", async () => {
    let answer: (ticket: Answer) => void = () => undefined;
    const ticket = new Promise<Answer>((done) => {
      answer = done;
    });
    const { asked } = opened("/admin/media?tab=video", { [`POST ${uploads}`]: ticket });
    await userEvent.upload(await screen.findByLabelText("Upload a video"), RECUT());
    await vi.waitFor(() => {
      expect(asked).toContainEqual({ method: "POST", path: uploads });
    });
    expect(asksBeforeClosing()).toBe(true);
    await userEvent.click(await screen.findByRole("button", { name: /^Cancel/ }));
    expect(asksBeforeClosing()).toBe(false);

    answer({ status: 201, body: TICKET });
    await vi.waitFor(() => {
      expect(asked).toContainEqual({ method: "DELETE", path: `${uploads}/${TICKET.id}` });
    });
    expect(asksBeforeClosing()).toBe(false);
  });

  it("names the video that failed on the page they've gone to", async () => {
    const { router } = opened("/admin/media?tab=video", {
      "POST /api/media/admin/videos": { status: 422, body: { type: "about:blank", title: "Refused", status: 422, code: "media.bad_frame", detail: "That video can't be read." } },
    });
    await send("Upload a video");
    await leave(router);
    act(() => {
      Bucket.puts[0]?.land();
    });
    expect(await screen.findByText("Recut.webm didn't go up. That video can't be read.")).toBeInTheDocument();
    expect(asksBeforeClosing()).toBe(false);
  });

  it("lets the tab go once the upload is cancelled", async () => {
    opened("/admin/media?tab=video");
    await send("Upload a video");
    await userEvent.click(screen.getByRole("button", { name: /^Cancel/ }));
    await vi.waitFor(() => {
      expect(asksBeforeClosing()).toBe(false);
    });
  });

  // An image is one request: it goes on with the page left, and is lost with the tab (cubic on #300).
  for (const [what, label, method, path] of [
    ["a new image", "Upload an image", "POST", "/api/media/admin/images"],
    ["an image's new file", "Replace the file", "PUT", `/api/media/admin/images/${PICTURE.id}/file`],
  ] as const) {
    it(`asks before the tab closes while ${what} is going up, on another page too`, async () => {
      let answer: (value: Answer) => void = () => undefined;
      const { router } = opened("/admin/media");
      const answers = vi.mocked(fetch).getMockImplementation() as (request: Request) => Promise<Response>;
      vi.mocked(fetch).mockImplementation((async (request: Request) => {
        if (request.method !== method || new URL(request.url).pathname !== path) return answers(request);
        const given = await new Promise<Answer>((resolve) => (answer = resolve));
        return new Response(JSON.stringify(given.body), { status: given.status, headers: { "content-type": "application/json" } });
      }) as typeof fetch);
      await userEvent.click(await screen.findByRole("button", { name: /^door\.png/ }));
      expect(asksBeforeClosing()).toBe(false);
      await userEvent.upload(await screen.findByLabelText(label), new File([new Uint8Array(64)], "door.png", { type: "image/png" }));
      expect(asksBeforeClosing()).toBe(true);

      await leave(router);
      expect(asksBeforeClosing()).toBe(true);
      answer({ status: 200, body: { ...PICTURE, version: 2 } });
      expect(await screen.findByText(method === "POST" ? "door.png is in the library." : "Replaced: every page that places it shows the new file.")).toBeInTheDocument();
      expect(asksBeforeClosing()).toBe(false);
    });
  }

  // One that fails once its page is left is named, as a video is: a new image by its file, a new file by
  // the image it was for (VM Website's UP7). On its own page the reason alone is enough.
  const why = "That file isn't an image the site can read.";
  for (const [what, label, method, path, named] of [
    ["a new image", "Upload an image", "POST", "/api/media/admin/images", `porch.png didn't go up. ${why}`],
    ["an image's new file", "Replace the file", "PUT", `/api/media/admin/images/${PICTURE.id}/file`, `The new file for door.png didn't go up. ${why}`],
  ] as const) {
    /** `what` picked and refused once `refuse` is called, so a test says where the person is by then. */
    async function refused() {
      let refuse: () => void = () => undefined;
      const { router } = opened("/admin/media");
      const answers = vi.mocked(fetch).getMockImplementation() as (request: Request) => Promise<Response>;
      vi.mocked(fetch).mockImplementation((async (request: Request) => {
        if (request.method !== method || new URL(request.url).pathname !== path) return answers(request);
        await new Promise<void>((resolve) => (refuse = resolve));
        const problem = { type: "about:blank", title: "Refused", status: 422, code: "media.bad_image", detail: why };
        return new Response(JSON.stringify(problem), { status: 422, headers: { "content-type": "application/problem+json" } });
      }) as typeof fetch);
      await userEvent.click(await screen.findByRole("button", { name: /^door\.png/ }));
      await userEvent.upload(await screen.findByLabelText(label), new File([new Uint8Array(64)], "porch.png", { type: "image/png" }));
      expect(asksBeforeClosing()).toBe(true);
      return {
        router,
        refuse: () => {
          refuse();
        },
      };
    }

    it(`names ${what} that failed on the page they've gone to`, async () => {
      const { router, refuse } = await refused();
      await leave(router);
      refuse();
      expect(await screen.findByText(named)).toBeInTheDocument();
      expect(asksBeforeClosing()).toBe(false);
    });

    it(`says only why ${what} failed while its page is open`, async () => {
      const { refuse } = await refused();
      refuse();
      expect(await screen.findByText(why)).toBeInTheDocument();
      expect(asksBeforeClosing()).toBe(false);
    });
  }

  it("asks before a replace is left for another page; Stay keeps it going and Leave anyway stops it", async () => {
    const { asked, router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await send("Replace the file");
    expect(asksBeforeClosing()).toBe(true);
    void router.navigate("/admin");
    const asking = await question();
    expect(asking).toHaveTextContent("If you leave now, it stops.");
    await userEvent.click(within(asking).getByRole("button", { name: "Stay" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(Bucket.puts[0]?.aborted).toBe(false);
    expect(router.state.location.pathname).toBe("/admin/media");

    void router.navigate("/admin");
    await userEvent.click(within(await question()).getByRole("button", { name: "Leave anyway" }));
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
      expect(Bucket.puts[0]?.aborted).toBe(true);
      expect(asked).toContainEqual({ method: "DELETE", path: `${replaces}/${TICKET.id}` });
      expect(asksBeforeClosing()).toBe(false);
    });
    expect(screen.queryByText(/didn't go (through|up)/)).toBeNull();
  });

  // The router asks one blocker, the last one drawn: a panel that asked its own question would hide the page's.
  it("asks about a replace from the Images tab too, with an image open", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await send("Replace the file");
    await userEvent.click(screen.getByRole("tab", { name: "Images" }));
    await userEvent.click(await screen.findByRole("button", { name: /^door\.png/ }));
    await screen.findByRole("textbox", { name: /^Alt text/ });
    void router.navigate("/admin");
    expect(await question()).toBeInTheDocument();
    expect(Bucket.puts[0]?.aborted).toBe(false);
  });

  it("asks about what's typed alone while a new video goes up, and leaving without it keeps the video going", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), "!");
    await send("Upload a video");
    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    await userEvent.click(within(asking).getByRole("button", { name: "Leave without saving" }));
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
    });
    expect(Bucket.puts[0]?.aborted).toBe(false);
  });

  it("says what isn't saved is lost with a replace too", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), "!");
    await send("Replace the file");
    void router.navigate("/admin");
    expect(await question()).toHaveTextContent("If you leave now, it stops, and the changes you haven't saved are lost.");
  });

  it("asks nothing once the file is in the bucket: the video is made whether you're here or not", async () => {
    let make: (answer: Answer) => void = () => undefined;
    const { router } = opened("/admin/media?tab=video");
    const answers = vi.mocked(fetch).getMockImplementation() as (request: Request) => Promise<Response>;
    vi.mocked(fetch).mockImplementation((async (request: Request) => {
      if (request.method !== "POST" || new URL(request.url).pathname !== "/api/media/admin/videos") return answers(request);
      const answer = await new Promise<Answer>((resolve) => (make = resolve));
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": "application/json" } });
    }) as typeof fetch);
    await send("Upload a video");
    act(() => {
      Bucket.puts[0]?.land();
    });
    expect(await screen.findByText("Finishing…")).toBeInTheDocument();

    await vi.waitFor(() => {
      expect(asksBeforeClosing()).toBe(false);
    });
    void router.navigate("/admin");
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    make({ status: 201, body: { ...BARE, filename: "Recut.webm" } });
    expect(await screen.findByText("Recut.webm is in the library.")).toBeInTheDocument();
  });

  it("says so when a replace is done while it's asking, and leaves the choice", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`, { [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, filename: "Recut.webm", used_in: [] } } });
    await send("Replace the file");
    void router.navigate("/admin");
    await question();
    act(() => {
      Bucket.puts[0]?.land();
    });

    const over = await screen.findByRole("dialog", { name: "No file is going up" });
    expect(over).toHaveTextContent("Stay to see how it went.");
    expect(router.state.location.pathname).toBe("/admin/media");
    await userEvent.click(within(over).getByRole("button", { name: "Leave anyway" }));
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
    });
  });

  // A person pressing Stay as the last file goes in still presses Stay (VM Website's UP5).
  it("keeps its two buttons once the file is done with something typed, and asks about that alone the next time", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`, { [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, filename: "Recut.webm", used_in: [] } } });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), "!");
    await send("Replace the file");
    void router.navigate("/admin");
    const [stay, leave] = within(await question()).getAllByRole("button");
    act(() => {
      Bucket.puts[0]?.land();
    });

    const over = await screen.findByRole("dialog", { name: "No file is going up" });
    expect(over).toHaveTextContent("If you leave now, the changes you haven't saved are lost.");
    expect(within(over).getByRole("button", { name: "Stay" })).toBe(stay);
    expect(within(over).getByRole("button", { name: "Leave anyway" })).toBe(leave);
    await userEvent.click(within(over).getByRole("button", { name: "Stay" }));
    expect(router.state.location.pathname).toBe("/admin/media");

    void router.navigate("/admin");
    const unsaved = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    expect(unsaved).toHaveTextContent("This video's title and link have changes that aren't saved.");
  });

  for (const [what, typed, words] of [
    ["nothing typed", "", "Stay to see how it went."],
    ["something typed", "!", "If you open the other video now, the changes you haven't saved are lost."],
  ] as const) {
    it(`keeps the other video's question and its two buttons once a replace is done, with ${what}`, async () => {
      const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`, {
        [`PUT /api/media/admin/videos/${BARE.id}/file`]: { status: 200, body: { ...BARE, version: 2, filename: "Recut.webm", used_in: [] } },
      });
      const title = await screen.findByRole("textbox", { name: "Title: what the site calls it" });
      if (typed) await userEvent.type(title, typed);
      await send("Replace the file");
      await userEvent.click(screen.getByRole("button", { name: "3:12 video-2.mp4, Live at the Paradise" }));
      const [stay, open] = within(await question()).getAllByRole("button");
      act(() => {
        Bucket.puts[0]?.land();
      });

      const over = await screen.findByRole("dialog", { name: "No file is going up" });
      expect(over).toHaveTextContent(words);
      expect(within(over).getByRole("button", { name: "Stay" })).toBe(stay);
      expect(within(over).getByRole("button", { name: "Open it anyway" })).toBe(open);
      await userEvent.click(within(over).getByRole("button", { name: "Stay" }));
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(router.state.location.search).toContain(BARE.id);
      expect(screen.getByRole("textbox", { name: "Title: what the site calls it" })).toBeInTheDocument();
    });
  }

  it("asks before another video is opened over what's typed, the way back first", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await userEvent.type(await screen.findByRole("textbox", { name: "Title: what the site calls it" }), "!");
    const other = () => screen.getByRole("button", { name: "3:12 video-2.mp4, Live at the Paradise" });
    await userEvent.click(other());
    const asking = await screen.findByRole("dialog", { name: "Your changes aren't saved" });
    const keep = within(asking).getByRole("button", { name: "Keep editing" });
    expect(keep.nextElementSibling).toBe(within(asking).getByRole("button", { name: "Leave it" }));
    expect(keep.parentElement).toHaveClass("mf-dialog-actions");
    await userEvent.click(keep);
    expect(router.state.location.search).toContain(BARE.id);
    await userEvent.click(other());
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Your changes aren't saved" })).getByRole("button", { name: "Leave it" }));
    expect(await screen.findByDisplayValue("Live at the Paradise")).toBeInTheDocument();
  });

  it("asks before a replace is left for another page or another video, and keeps it over the Images tab", async () => {
    const { router } = opened(`/admin/media?tab=video&video=${BARE.id}`);
    await send("Replace the file");
    expect(asksBeforeClosing()).toBe(true);
    void router.navigate("/admin");
    await userEvent.click(within(await question()).getByRole("button", { name: "Stay" }));

    await userEvent.click(screen.getByRole("button", { name: "3:12 video-2.mp4, Live at the Paradise" }));
    const asking = await question();
    expect(asking).toHaveTextContent("If you open the other video now, it stops.");
    await userEvent.click(within(asking).getByRole("button", { name: "Stay" }));
    expect(screen.getByRole("progressbar", { name: "Replacing Recut.webm" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Images" }));
    await userEvent.click(screen.getByRole("tab", { name: "Video" }));
    expect(screen.getByRole("progressbar", { name: "Replacing Recut.webm" })).toBeInTheDocument();
    expect(Bucket.puts[0]?.aborted).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: "3:12 video-2.mp4, Live at the Paradise" }));
    await userEvent.click(within(await question()).getByRole("button", { name: "Open it anyway" }));
    expect(await screen.findByDisplayValue("Live at the Paradise")).toBeInTheDocument();
    expect(Bucket.puts[0]?.aborted).toBe(true);
    expect(asksBeforeClosing()).toBe(false);
  });

  it("keeps a replace going when it's the first without captions and the Images tab is opened", async () => {
    opened("/admin/media?tab=video&no_captions=1", {
      "GET /api/media/admin/videos": { status: 200, body: { items: [BARE], next_cursor: null, no_captions: 1 } },
    });
    await send("Replace the file");
    await userEvent.click(screen.getByRole("tab", { name: "Images" }));
    await userEvent.click(screen.getByRole("tab", { name: "Video" }));
    expect(await screen.findByRole("progressbar", { name: "Replacing Recut.webm" })).toBeInTheDocument();
    expect(Bucket.puts[0]?.aborted).toBe(false);
  });

  it("opens no finished upload over a replace that's still going", async () => {
    const made = { ...CAPTIONED, id: "88888888-8888-4888-8888-888888888888", filename: "New.webm", title: "New" };
    opened(`/admin/media?tab=video&video=${BARE.id}`, {
      "POST /api/media/admin/videos": { status: 201, body: made },
      [`GET /api/media/admin/videos/${made.id}`]: { status: 200, body: { ...made, used_in: [] } },
    });
    await send("Upload a video", new File([new Uint8Array(2048)], "New.webm", { type: "video/webm" }));
    await send("Replace the file", RECUT(), 2);
    act(() => {
      Bucket.puts[0]?.land();
    });
    expect(await screen.findByText("New.webm is in the library.")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Replacing Recut.webm" })).toBeInTheDocument();
    expect(Bucket.puts[1]?.aborted).toBe(false);
  });

  it("asks about an image's unsaved alt text from the Video tab, and saves it on the way", async () => {
    const saved = { ...PICTURE, alt: "A door", version: 2 };
    const { asked, router } = opened("/admin/media", { [`PATCH /api/media/admin/images/${PICTURE.id}`]: { status: 200, body: saved } });
    await userEvent.click(await screen.findByRole("button", { name: /^door\.png/ }));
    await userEvent.type(await screen.findByRole("textbox", { name: /^Alt text/ }), "A door");
    await userEvent.click(screen.getByRole("tab", { name: "Video" }));
    await userEvent.click(await screen.findByRole("button", { name: "3:12 video-4.webm No captions, Cypher" }));
    await screen.findByRole("textbox", { name: "Title: what the site calls it" });

    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    expect(asking).toHaveTextContent("This image's alt text has changes that aren't saved.");
    // Its save ends with the library read again: the question keeps its words until then.
    let read: () => void = () => undefined;
    const answers = vi.mocked(fetch).getMockImplementation() as (request: Request) => Promise<Response>;
    vi.mocked(fetch).mockImplementation((async (request: Request) => {
      if (new URL(request.url).pathname === "/api/media/admin/images") await new Promise<void>((resolve) => (read = resolve));
      return answers(request);
    }) as typeof fetch);
    await userEvent.click(within(asking).getByRole("button", { name: "Save and leave" }));
    await vi.waitFor(() => {
      expect(asked.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(within(asking).getByRole("button", { name: "Saving…" })).toBeInTheDocument();
    expect(asking).toHaveTextContent("This image's alt text has changes that aren't saved.");
    await vi.waitFor(() => {
      read();
      expect(router.state.location.pathname).toBe("/admin");
    });
    expect(asked.some((each) => each.method === "PATCH")).toBe(true);
  });
});
