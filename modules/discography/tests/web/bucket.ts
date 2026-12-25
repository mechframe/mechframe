/**
 * The bucket behind the browser's XMLHttpRequest, which `sendFile` puts each
 * file or part with: a PUT lands at once, after `drops` that are cut off, or
 * waits for the test while `held`. And the ticket the site would have given.
 */
import { vi } from "vitest";

export const UPLOADS = "/api/discography/admin/uploads";
export const TICKET = "91111111-1111-4111-8111-111111111111";
export const BUCKET = "https://bucket.mechframe.test/discography/uploads/one";

type Ticket = { id: string; url: string | null; headers: Record<string, string>; expires_at: string; parts: { size: number; count: number } | null };

export class Bucket {
  static puts: Bucket[] = [];
  static drops = 0;
  static held = false;
  upload: { onprogress: ((event: { loaded: number; total: number }) => void) | null } = { onprogress: null };
  status = 0;
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  url = "";
  size = 0;
  headers: Record<string, string> = {};
  aborted = false;

  open(_method: string, url: string): void {
    this.url = url;
  }

  setRequestHeader(name: string, value: string): void {
    this.headers[name] = value;
  }

  send(body: Blob): void {
    this.size = body.size;
    Bucket.puts.push(this);
    if (Bucket.held) return;
    queueMicrotask(() => {
      if (Bucket.drops > 0) {
        Bucket.drops -= 1;
        this.onerror?.();
      } else this.land();
    });
  }

  abort(): void {
    this.aborted = true;
    this.onabort?.();
  }

  progress(loaded: number): void {
    this.upload.onprogress?.({ loaded, total: this.size });
  }

  land(): void {
    this.status = 200;
    this.onload?.();
  }
}

/** The nth PUT the bucket has had, or the test fails here. */
export function put(nth = 0): Bucket {
  const found = Bucket.puts[nth];
  if (!found) throw new Error(`The bucket has had ${String(Bucket.puts.length)} files.`);
  return found;
}

export function fakeBucket(): void {
  Bucket.puts = [];
  Bucket.drops = 0;
  Bucket.held = false;
  vi.stubGlobal("XMLHttpRequest", Bucket);
}

/** What `POST /admin/uploads` answers for a file sent whole. */
export function ticket(): Ticket {
  return { id: TICKET, url: BUCKET, headers: { "content-type": "audio/wav" }, expires_at: "2027-01-01T00:00:00Z", parts: null };
}

/** And for one sent in parts of `size` bytes: no address of its own, as each part has one. */
export function ticketInParts(size: number, count: number): Ticket {
  return { ...ticket(), url: null, headers: {}, parts: { size, count } };
}
