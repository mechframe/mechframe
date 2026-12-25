// A video's upload from the browser (`dev plans/contracts/video-and-players.md`
// §2 D): read in a <video> first (its length and size, and whether this
// browser plays it at all), an MP4's boxes read for its codecs (H.264 and AAC
// only), its first frame drawn to a WebP; then a ticket, the file sent straight
// to the bucket with its progress by the kernel's `sendFile` (a big one in
// parts, what drops sent again), and the video made from what was read.
// Every refusal is a sentence for the person.
import { ApiProblem, type PartLink, UploadStopped, sendFile } from "@/kernel";

import { api, type Video, type VideoTicket } from "../api";
import { tabHold } from "./tab";

export const VIDEO_ACCEPT = "video/mp4,video/webm";
export const MAX_VIDEO_BYTES = 500 * 1024 * 1024;
/** The widest first frame drawn: the server keeps it at most this wide too. */
export const FRAME_WIDTH = 1920;
/** An MP4's `moov` box past this is refused rather than read into memory. */
const MAX_MOOV_BYTES = 64 * 1024 * 1024;

/** The most top-level boxes read looking for `moov`: an export has a handful (CodeRabbit on #188). */
const MAX_TOP_BOXES = 64;

const VIDEO_CODECS = new Set(["avc1", "avc3"]);
/**
 * AAC as an MP4's `mp4a` entry says it (CodeRabbit on #188): MPEG-4 audio (`esds` object type
 * 0x40) whose AudioSpecificConfig names an AAC object type (1 to 5, or 29), or MPEG-2 AAC
 * (0x66 to 0x68). Anything else is refused: MP3 (0x69, 0x6b, or MPEG-4 audio's type 34), and an
 * entry whose codec can't be read (`mp4a` alone, or `mp4a.40` with no config).
 */
const AUDIO_CODECS = new Set(["mp4a.40.1", "mp4a.40.2", "mp4a.40.3", "mp4a.40.4", "mp4a.40.5", "mp4a.40.29", "mp4a.66", "mp4a.67", "mp4a.68"]);
/** A DecoderConfigDescriptor's fields before its DecoderSpecificInfo: type, stream, buffer and rates. */
const DECODER_CONFIG_FIELDS = 13;
/** An AudioSampleEntry's own fields, before its child boxes. */
const AUDIO_ENTRY_FIELDS = 28;

/** A refusal before anything is sent, in the person's words. */
export class VideoRefused extends Error {}

export function tooBig(file: File): boolean {
  return file.size > MAX_VIDEO_BYTES;
}

/** The type the server takes the file as, from its type or else its name. */
export function videoType(file: File): "video/mp4" | "video/webm" | null {
  if (file.type === "video/mp4" || file.type === "video/webm") return file.type;
  const name = file.name.toLowerCase();
  if (!file.type || file.type === "application/octet-stream") {
    if (name.endsWith(".mp4") || name.endsWith(".m4v")) return "video/mp4";
    if (name.endsWith(".webm")) return "video/webm";
  }
  return null;
}

async function bytesOf(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") return blob.arrayBuffer();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve(reader.result as ArrayBuffer);
    };
    reader.onerror = () => {
      reject(reader.error ?? new Error("The file couldn't be read."));
    };
    reader.readAsArrayBuffer(blob);
  });
}

type Box = { type: string; start: number; body: number; end: number };

function fourcc(view: DataView, at: number): string {
  return String.fromCharCode(view.getUint8(at), view.getUint8(at + 1), view.getUint8(at + 2), view.getUint8(at + 3));
}

/** The boxes in `view` from `from` to `to`, each with where its body starts. */
function boxes(view: DataView, from: number, to: number): Box[] {
  const found: Box[] = [];
  let at = from;
  while (at + 8 <= to) {
    let size = view.getUint32(at);
    const type = fourcc(view, at + 4);
    let body = at + 8;
    if (size === 1) {
      if (at + 16 > to) break;
      size = Number(view.getBigUint64(at + 8));
      body = at + 16;
    } else if (size === 0) {
      size = to - at;
    }
    if (size < body - at || at + size > to) break;
    found.push({ type, start: at, body, end: at + size });
    at += size;
  }
  return found;
}

function child(view: DataView, box: Box, type: string): Box | undefined {
  return boxes(view, box.body, box.end).find((each) => each.type === type);
}

/** Where the file's `moov` box is, read from its top-level boxes' headers alone. */
async function findMoov(file: Blob, signal?: AbortSignal): Promise<{ start: number; end: number } | null> {
  let at = 0;
  for (let read = 0; at + 8 <= file.size; read += 1) {
    // A read under way may finish, but none starts after a cancel (CodeRabbit on #188).
    if (signal?.aborted) throw cancelled();
    if (read >= MAX_TOP_BOXES) {
      throw new VideoRefused("That MP4 is laid out in a way this page can't check. Export it again as an MP4 (H.264 and AAC).");
    }
    const head = new DataView(await bytesOf(file.slice(at, Math.min(file.size, at + 16))));
    let size = head.getUint32(0);
    const type = fourcc(head, 4);
    if (size === 1) {
      if (head.byteLength < 16) return null;
      size = Number(head.getBigUint64(8));
    } else if (size === 0) {
      size = file.size - at;
    }
    if (size < 8) return null;
    if (type === "moov") return { start: at, end: Math.min(file.size, at + size) };
    at += size;
  }
  return null;
}

/** A descriptor's tag and size in an `esds` box (ISO 14496-1): the size in up to four 7-bit bytes. */
function descriptor(view: DataView, at: number): { tag: number; size: number; body: number } {
  const tag = view.getUint8(at);
  let size = 0;
  let next = at + 1;
  for (let count = 0; count < 4; count += 1) {
    const byte = view.getUint8(next);
    next += 1;
    size = (size << 7) | (byte & 0x7f);
    if (!(byte & 0x80)) break;
  }
  return { tag, size, body: next };
}

/** An `mp4a` entry's codec from its `esds` box, as `mp4a.40.2` or `mp4a.6b`, or null when it gives none this can read. */
function audioCodec(view: DataView, entry: Box): string | null {
  try {
    const esds = boxes(view, entry.body + AUDIO_ENTRY_FIELDS, entry.end).find((each) => each.type === "esds");
    if (!esds) return null;
    const es = descriptor(view, esds.body + 4); // after the full box's version and flags
    if (es.tag !== 0x03) return null;
    let at = es.body + 2; // ES_ID
    const flags = view.getUint8(at);
    at += 1;
    if (flags & 0x80) at += 2; // dependsOn_ES_ID
    if (flags & 0x40) at += 1 + view.getUint8(at); // a URL
    if (flags & 0x20) at += 2; // OCR_ES_Id
    const config = descriptor(view, at);
    if (config.tag !== 0x04) return null;
    const kind = view.getUint8(config.body);
    if (kind !== 0x40) return `mp4a.${kind.toString(16).padStart(2, "0")}`;
    // MPEG-4 audio: the AudioSpecificConfig's first five bits name the object type, 31 escaping to six more.
    const info = descriptor(view, config.body + DECODER_CONFIG_FIELDS);
    if (info.tag !== 0x05 || info.size < 1) return "mp4a.40";
    const first = view.getUint8(info.body);
    let type = first >> 3;
    if (type === 31) type = 32 + (((first & 0x07) << 3) | (view.getUint8(info.body + 1) >> 5));
    return `mp4a.40.${String(type)}`;
  } catch (error) {
    if (error instanceof RangeError) return null;
    throw error;
  }
}

function formatOf(view: DataView, entry: Box): string {
  if (entry.type !== "mp4a") return entry.type;
  return audioCodec(view, entry) ?? "mp4a";
}

/** An MP4's sample formats by kind of track: `avc1`, `hev1`, `mp4a.40` and so on. */
export async function mp4Codecs(file: Blob, signal?: AbortSignal): Promise<{ video: string[]; audio: string[] }> {
  const where = await findMoov(file, signal);
  if (where === null) throw new VideoRefused("That file isn't a complete MP4: export it again and upload the new file.");
  if (where.end - where.start > MAX_MOOV_BYTES) {
    throw new VideoRefused("That MP4 is laid out in a way this page can't check. Export it again as an MP4 (H.264 and AAC).");
  }
  if (signal?.aborted) throw cancelled();
  const view = new DataView(await bytesOf(file.slice(where.start, where.end)));
  const [moov] = boxes(view, 0, view.byteLength);
  const found = { video: [] as string[], audio: [] as string[] };
  if (!moov) return found;
  for (const trak of boxes(view, moov.body, moov.end).filter((each) => each.type === "trak")) {
    const mdia = child(view, trak, "mdia");
    if (!mdia) continue;
    const hdlr = child(view, mdia, "hdlr");
    // A full box: version and flags, then pre_defined, then the handler's type.
    const handler = hdlr && hdlr.body + 12 <= hdlr.end ? fourcc(view, hdlr.body + 8) : "";
    const stsd = ((minf) => (minf ? child(view, minf, "stbl") : undefined))(child(view, mdia, "minf"));
    const entries = stsd ? child(view, stsd, "stsd") : undefined;
    if (!entries || entries.body + 8 > entries.end) continue;
    const formats = boxes(view, entries.body + 8, entries.end).map((each) => formatOf(view, each));
    if (handler === "vide") found.video.push(...formats);
    else if (handler === "soun") found.audio.push(...formats);
  }
  return found;
}

/** Why an MP4's codecs won't play on every phone, or null when they will. */
export function codecProblem(codecs: { video: string[]; audio: string[] }): string | null {
  if (codecs.video.length === 0) return "That file has no picture in it. Upload a video with one.";
  if (codecs.video.some((each) => !VIDEO_CODECS.has(each))) {
    return "That video isn't H.264, so some phones and browsers can't play it. Export it as an MP4 with H.264 and AAC, and upload that.";
  }
  if (codecs.audio.some((each) => !AUDIO_CODECS.has(each))) {
    return "That video's sound isn't AAC, so some phones and browsers can't play it. Export it as an MP4 with H.264 and AAC, and upload that.";
  }
  return null;
}

export type Measured = { duration_ms: number; width: number; height: number; element: HTMLVideoElement; done: () => void };

function cancelled(): DOMException {
  return new DOMException("The upload was cancelled.", "AbortError");
}

/** `ok` or `bad` from `target`, or the cancel: whichever comes first lets go of the other listeners (CodeRabbit on #188). */
function once(target: EventTarget, ok: string, signal?: AbortSignal, bad = "error"): Promise<void> {
  return new Promise((resolve, reject) => {
    const off = () => {
      target.removeEventListener(ok, yes);
      target.removeEventListener(bad, no);
      signal?.removeEventListener("abort", stop);
    };
    const yes = () => {
      off();
      resolve();
    };
    const no = () => {
      off();
      reject(new VideoRefused("This browser can't play that file, so the site's visitors may not either. Export it as an MP4 (H.264 and AAC) and upload that."));
    };
    const stop = () => {
      off();
      reject(cancelled());
    };
    if (signal?.aborted) {
      reject(cancelled());
      return;
    }
    target.addEventListener(ok, yes, { once: true });
    target.addEventListener(bad, no, { once: true });
    signal?.addEventListener("abort", stop, { once: true });
  });
}

/** The file in a <video>: its length and size in pixels, or `VideoRefused` when this browser can't play it. */
export async function measure(file: File, signal?: AbortSignal): Promise<Measured> {
  const element = document.createElement("video");
  const address = URL.createObjectURL(file);
  const done = () => {
    element.removeAttribute("src");
    element.load();
    URL.revokeObjectURL(address);
  };
  element.preload = "auto";
  element.muted = true;
  element.playsInline = true;
  const loaded = once(element, "loadeddata", signal);
  element.src = address;
  try {
    await loaded;
    let duration = element.duration;
    if (!Number.isFinite(duration)) {
      // Some WebM files say their length only once read to the end.
      const known = once(element, "durationchange", signal);
      element.currentTime = Number.MAX_SAFE_INTEGER;
      await known;
      duration = element.duration;
      // Back to the start, and wait till it's there: the first frame is drawn next (CodeRabbit on #188).
      const back = once(element, "seeked", signal);
      element.currentTime = 0;
      await back;
    }
    if (!element.videoWidth || !element.videoHeight || !Number.isFinite(duration) || duration <= 0) {
      throw new VideoRefused("That file has no picture this browser can show. Export it as an MP4 (H.264 and AAC) and upload that.");
    }
    return { duration_ms: Math.max(1, Math.round(duration * 1000)), width: element.videoWidth, height: element.videoHeight, element, done };
  } catch (error) {
    done();
    throw error;
  }
}

/** The video's first frame, drawn at most FRAME_WIDTH wide, as a WebP (or a PNG where a browser can't make WebP). */
export async function firstFrame(element: HTMLVideoElement, signal?: AbortSignal): Promise<Blob> {
  if (element.currentTime !== 0) {
    const seeked = once(element, "seeked", signal);
    element.currentTime = 0;
    await seeked;
  }
  const scale = Math.min(1, FRAME_WIDTH / element.videoWidth);
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(element.videoWidth * scale));
  canvas.height = Math.max(1, Math.round(element.videoHeight * scale));
  const drawing = canvas.getContext("2d");
  if (!drawing) throw new VideoRefused("This browser couldn't draw the video's first frame. Try another browser.");
  drawing.drawImage(element, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob);
        else reject(new VideoRefused("This browser couldn't draw the video's first frame. Try another browser."));
      },
      "image/webp",
      0.85,
    );
  });
}

/** Everything checked before a byte is sent: its type, its size, its codecs, that it plays. */
export async function check(file: File, signal?: AbortSignal): Promise<{ type: "video/mp4" | "video/webm"; measured: Measured; frame: Blob }> {
  const type = videoType(file);
  if (type === null) throw new VideoRefused(`${file.name} isn't an MP4 or WebM. Export it as an MP4 (H.264 and AAC) and upload that.`);
  if (tooBig(file)) throw new VideoRefused(`${file.name} is over 500 MB, so it wasn't uploaded`);
  if (type === "video/mp4") {
    const problem = codecProblem(await mp4Codecs(file, signal));
    if (problem) throw new VideoRefused(problem);
  }
  if (signal?.aborted) throw cancelled();
  const measured = await measure(file, signal);
  try {
    return { type, measured, frame: await firstFrame(measured.element, signal) };
  } finally {
    measured.done();
  }
}

/** A video's title from its file's name: the name without its extension. */
export function titleOf(file: File): string {
  const name = file.name.replace(/\.[^.]+$/, "").trim();
  return (name || "Video").slice(0, 200);
}

/** The steps that differ between a new video and a replaced one: its ticket, the links for a big file's
 * parts, what makes the video from the landed file, and the ticket's cancel. */
type Steps = {
  ticket: (type: "video/mp4" | "video/webm") => Promise<VideoTicket | undefined>;
  links: (uploadId: string, numbers: number[]) => Promise<PartLink[] | undefined>;
  make: (form: FormData) => Promise<Video | undefined>;
  cancel: (uploadId: string) => Promise<unknown>;
};

/** What an upload tells its row as it goes: `sent` its bytes, `finishing` true once the file is in the bucket and
 * false again if parts of it never came and are sent again, and `waiting` while something that dropped waits to be. */
type Told = { sent: (bytes: number) => void; finishing: ((finishing: boolean) => void) | undefined; waiting: ((waiting: boolean) => void) | undefined };

/** `send`, the tab held until the bucket has the file: from there its video is made whether anyone stays or not.
 * A cancel lets go at once, though `send` may still wait for its ticket, to give it back (CodeRabbit on #300). */
async function sendHeld(file: File, signal: AbortSignal, told: Told, steps: Steps): Promise<Video> {
  const hold = tabHold();
  const letGo = () => {
    hold(false);
  };
  const finishing = (now: boolean) => {
    hold(!now && !signal.aborted);
    told.finishing?.(now);
  };
  signal.addEventListener("abort", letGo, { once: true });
  hold(!signal.aborted);
  try {
    return await send(file, signal, { ...told, finishing }, steps);
  } finally {
    signal.removeEventListener("abort", letGo);
    letGo();
  }
}

/** A file checked, sent straight to the bucket on a ticket and made into a video by `make`. */
async function send(file: File, signal: AbortSignal, told: Told, steps: Steps): Promise<Video> {
  const { type, measured, frame } = await check(file, signal);
  // Cancelled while the file was being read: no ticket is asked for (CodeRabbit on #188).
  if (signal.aborted) throw cancelled();
  const ticket = await steps.ticket(type);
  if (!ticket) throw new Error("The library answered without a ticket.");
  try {
    return await sendFile(ticket, file, {
      links: async (numbers) => {
        const links = await steps.links(ticket.id, numbers);
        if (!links) throw new Error("The library answered without the parts' links.");
        return links;
      },
      sent: told.sent,
      ...(told.waiting ? { waiting: told.waiting } : {}),
      signal,
      finish: async () => {
        // The file is in the bucket: from here a cancel can't stop the video being made (CodeRabbit on #188).
        told.finishing?.(true);
        const form = new FormData();
        form.append("upload_id", ticket.id);
        form.append("duration_ms", String(measured.duration_ms));
        form.append("width", String(measured.width));
        form.append("height", String(measured.height));
        form.append("frame", frame, frame.type === "image/webp" ? "frame.webp" : "frame.png");
        try {
          const video = await steps.make(form);
          if (!video) throw new Error("The library answered without the video.");
          return video;
        } catch (error) {
          // Parts that never came are sent again, and a cancel stops those (cubic on #292).
          if (ticket.parts && error instanceof ApiProblem && error.code === "kernel.upload_missing") told.finishing?.(false);
          throw error;
        }
      },
    });
  } catch (error) {
    // A cancel, or anything refused after the ticket: the ticket and what landed go.
    void steps.cancel(ticket.id).catch(() => undefined);
    throw error instanceof UploadStopped ? new VideoRefused(error.message) : error;
  }
}

/** One video, checked, sent straight to the bucket and made: what the library now has. */
export async function uploadVideo(
  file: File,
  sent: (bytes: number) => void,
  signal: AbortSignal,
  finishing?: (finishing: boolean) => void,
  waiting?: (waiting: boolean) => void,
): Promise<Video> {
  return sendHeld(file, signal, { sent, finishing, waiting }, {
    ticket: async (type) => (await api.POST("/api/media/admin/videos/uploads", { body: { filename: file.name, content_type: type, size: file.size } })).data,
    links: async (uploadId, numbers) =>
      (await api.POST("/api/media/admin/videos/uploads/{upload_id}/parts", { params: { path: { upload_id: uploadId } }, body: { numbers } })).data?.links,
    make: async (form) => {
      form.append("title", titleOf(file));
      return (await api.POST("/api/media/admin/videos", { body: form as never, bodySerializer: () => form })).data;
    },
    cancel: (uploadId) => api.DELETE("/api/media/admin/videos/uploads/{upload_id}", { params: { path: { upload_id: uploadId } } }),
  });
}

/** A video's file replaced by another (`dev plans/contracts/video-replace.md`): the same checks as an
 * upload, the file sent under the video's own id, and the video as it now is. Its id, title, poster,
 * captions and link stay. */
export async function replaceVideo(
  id: string,
  file: File,
  sent: (bytes: number) => void,
  signal: AbortSignal,
  finishing?: (finishing: boolean) => void,
  waiting?: (waiting: boolean) => void,
): Promise<Video> {
  const path = { video_id: id };
  return sendHeld(file, signal, { sent, finishing, waiting }, {
    ticket: async (type) =>
      (await api.POST("/api/media/admin/videos/{video_id}/uploads", { params: { path }, body: { filename: file.name, content_type: type, size: file.size } })).data,
    links: async (uploadId, numbers) =>
      (await api.POST("/api/media/admin/videos/{video_id}/uploads/{upload_id}/parts", { params: { path: { video_id: id, upload_id: uploadId } }, body: { numbers } })).data?.links,
    make: async (form) => (await api.PUT("/api/media/admin/videos/{video_id}/file", { params: { path }, body: form as never, bodySerializer: () => form })).data,
    cancel: (uploadId) => api.DELETE("/api/media/admin/videos/{video_id}/uploads/{upload_id}", { params: { path: { video_id: id, upload_id: uploadId } } }),
  });
}

/** The words for a failed upload. */
export function failure(error: unknown): string {
  if (error instanceof VideoRefused) return error.message;
  if (error instanceof ApiProblem) return error.detail;
  return "The upload didn't go through. Try again.";
}
