/**
 * A file sent from the browser straight to the bucket, on a ticket a module's
 * server began with `kernel.uploads` (decisions 0080 and 0115; contract
 * `dev plans/contracts/uploads-in-parts.md`).
 *
 * - A ticket is one PUT, or a big file's parts: three on their way at once,
 *   each on a link asked for as it's sent.
 * - What drops, or goes quiet, is sent again: a PUT is stopped once no byte of
 *   the upload has moved for `STALL_MS`, or none of its own, nor an answer, for
 *   `ANSWER_MS`. A browser waits for either without end, and says only that it
 *   failed (staging, 2026-12-22: a 400 MB video sat at 100% for 20 minutes).
 * - `sent` is told what's on its way and what the bucket has taken, and the
 *   whole size only once the bucket has it all. What `finish` then takes is the
 *   module's to say, in its own words.
 */
import { ApiProblem } from "../api/problem";

/** How long the whole upload may go without a byte moving. */
export const STALL_MS = 30_000;
/** How long one PUT may, while others move or once its last byte is handed over: a slow
 * line may send the parts one by one, and still hold bytes the browser counts as sent. */
export const ANSWER_MS = 180_000;
/** The wait before each new try; after the last one the upload stops. */
const RETRY_MS = [1000, 2000, 4000, 8000, 16_000];
/** How many parts are on their way at once. */
const AT_ONCE = 3;

/** Why an upload stopped, in words for the page. */
export class UploadStopped extends Error {}

/** What a module's server answered for a new upload: one PUT (`url` with `headers`) or `parts`. */
export type SendTicket = {
  url: string | null;
  headers: Record<string, string>;
  parts: { size: number; count: number } | null;
};

export type PartLink = { number: number; url: string };

export type SendOptions<T = void> = {
  /** A fresh link for each of these parts, from the module's own route. */
  links: (numbers: number[]) => Promise<PartLink[]>;
  /** How many bytes are sent, out of the file's size. It falls back when a part is lost. */
  sent: (bytes: number) => void;
  /** True while something that dropped waits for its next try, false once it moves again. */
  waiting?: (waiting: boolean) => void;
  signal: AbortSignal;
  /** The module's own finish, once the bucket has the file. What it answers is what
   * `sendFile` does; if it says parts never came, they're sent and it's asked once more. */
  finish?: () => Promise<T>;
};

const cancelled = () => new DOMException("The upload was cancelled.", "AbortError");
const lost = () => new UploadStopped("The upload stopped before it finished. Check the connection and try again.");
const refused = () => new UploadStopped("The bucket didn't take the file. Try again.");

/** When a byte of the upload last moved, on any of its PUTs. */
type Line = { moved: number };

// A signal already aborted never says so again, so each wait below asks first: the cancel
// may have come just before it, with a link or from one of the page's own callbacks.

/** The answer's HTTP status; 0 for a line that dropped or went quiet. */
function put(url: string, headers: Record<string, string>, body: Blob, moved: (bytes: number) => void, line: Line, signal: AbortSignal): Promise<number> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(cancelled());
      return;
    }
    const request = new XMLHttpRequest();
    let watch: ReturnType<typeof setTimeout> | undefined;
    let mine = Date.now();
    let handedOver = false;
    const stop = () => {
      request.abort();
    };
    const over = () => {
      clearTimeout(watch);
      signal.removeEventListener("abort", stop);
    };
    const look = () => {
      clearTimeout(watch);
      const now = Date.now();
      const own = ANSWER_MS - (now - mine);
      const whole = handedOver ? own : STALL_MS - (now - Math.max(mine, line.moved));
      if (Math.min(own, whole) <= 0) stop();
      else watch = setTimeout(look, Math.min(own, whole));
    };
    request.open("PUT", url);
    for (const [name, value] of Object.entries(headers)) request.setRequestHeader(name, value);
    request.upload.onprogress = (event) => {
      mine = line.moved = Date.now();
      handedOver = event.loaded >= body.size;
      look();
      moved(event.loaded);
    };
    request.onload = () => {
      over();
      resolve(request.status);
    };
    request.onerror = () => {
      over();
      resolve(0);
    };
    request.onabort = () => {
      over();
      if (signal.aborted) reject(cancelled());
      else resolve(0);
    };
    signal.addEventListener("abort", stop, { once: true });
    look();
    request.send(body);
  });
}

/** Resolves after `ms`, or as soon as `event` comes to the window; rejects on a cancel. */
function pause(signal: AbortSignal, ms: number | null, event?: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(cancelled());
      return;
    }
    const timer = ms === null ? undefined : setTimeout(done, ms);
    function over() {
      clearTimeout(timer);
      signal.removeEventListener("abort", stop);
      if (event) window.removeEventListener(event, done);
    }
    function done() {
      over();
      resolve();
    }
    function stop() {
      over();
      reject(cancelled());
    }
    signal.addEventListener("abort", stop, { once: true });
    if (event) window.addEventListener(event, done);
  });
}

/** What `asked` answers, or null once it has taken STALL_MS. A cancel doesn't wait for it. */
function answered<T>(asked: Promise<T>, signal: AbortSignal): Promise<T | null> {
  let over: (() => void) | undefined;
  const first = new Promise<null>((resolve, reject) => {
    const stop = () => {
      reject(cancelled());
    };
    const timer = setTimeout(resolve, STALL_MS, null);
    signal.addEventListener("abort", stop, { once: true });
    over = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", stop);
    };
    if (signal.aborted) stop();
  });
  return Promise.race([asked, first]).finally(() => over?.());
}

/** Whether a link the site didn't give may come on another try: it was out of reach, busy or failing. */
const passing = (error: unknown) => error instanceof ApiProblem && (error.status === 0 || error.status === 429 || error.status >= 500);

/** The parts a finish says never came; null for any other failure. */
function missingParts(error: unknown): number[] | null {
  if (!(error instanceof ApiProblem) || error.code !== "kernel.upload_missing") return null;
  const missing = error.extra.missing;
  return Array.isArray(missing) && missing.length > 0 && missing.every((number) => typeof number === "number") ? missing : null;
}

/** One thing to send: a part, or the whole file as number 1. */
type Piece = { number: number; body: Blob };

async function send<T>(ticket: SendTicket, file: Blob, options: SendOptions<T>, only?: number[]): Promise<void> {
  const { parts, url: whole } = ticket;
  if (!parts && whole === null) throw new Error("The ticket has neither a link nor parts.");
  const all: Piece[] = parts
    ? Array.from({ length: parts.count }, (_, index) => ({ number: index + 1, body: file.slice(index * parts.size, (index + 1) * parts.size) }))
    : [{ number: 1, body: file }];
  const queue = only ? all.filter((piece) => only.includes(piece.number)) : all;

  // Its own signal, so one part's end stops the rest as the person's cancel does.
  const stopping = new AbortController();
  const stop = () => {
    stopping.abort();
  };
  const given = () => options.signal.aborted;
  if (given()) throw cancelled();
  options.signal.addEventListener("abort", stop, { once: true });
  const signal = stopping.signal;

  const line: Line = { moved: Date.now() };
  const moving = new Map<number, number>();
  let taken = all.reduce((bytes, piece) => bytes + (queue.includes(piece) ? 0 : piece.body.size), 0);
  let left = queue.length;
  const tell = () => {
    const onTheWay = [...moving.values()].reduce((sum, bytes) => sum + bytes, 0);
    options.sent(left === 0 ? file.size : Math.max(0, Math.min(file.size - 1, taken + onTheWay)));
  };
  const troubled = new Set<number>();
  const trouble = (number: number, is: boolean) => {
    const before = troubled.size > 0;
    if (is) troubled.add(number);
    else troubled.delete(number);
    if (before !== troubled.size > 0) options.waiting?.(!before);
  };

  /** One try: the bucket's status, or 0 when the line, or the site for a link, was lost. */
  const attempt = async (piece: Piece): Promise<number> => {
    if (signal.aborted) throw cancelled();
    let url = whole;
    if (parts) {
      try {
        const links = await answered(options.links([piece.number]), signal);
        if (links === null) return 0;
        url = links.find((link) => link.number === piece.number)?.url ?? null;
      } catch (error) {
        if (passing(error)) return 0;
        throw error;
      }
    }
    if (url === null) throw new Error(`The site answered without part ${String(piece.number)}'s link.`);
    return put(
      url,
      parts ? {} : ticket.headers,
      piece.body,
      (bytes) => {
        moving.set(piece.number, Math.min(bytes, piece.body.size));
        trouble(piece.number, false);
        tell();
      },
      line,
      signal,
    );
  };

  const deliver = async (piece: Piece): Promise<void> => {
    for (let tries = 0; ; ) {
      const status = await attempt(piece);
      moving.delete(piece.number);
      if (status >= 200 && status < 300) {
        taken += piece.body.size;
        left -= 1;
        trouble(piece.number, false);
        tell();
        return;
      }
      tell();
      // Offline, a try fails at once and says nothing of the line: wait for it, however long
      // and however often, and then go on.
      if (status === 0 && !navigator.onLine) {
        trouble(piece.number, true);
        await pause(signal, null, "online");
        continue;
      }
      // A part's 403 may be a link that ran out, and the next try has a new one. The whole
      // file's link stays what it is, and any other refusal says the same thing again.
      const again = status === 0 || status === 408 || status === 429 || status >= 500 || (status === 403 && parts !== null);
      const wait = RETRY_MS[tries];
      tries += 1;
      if (!again || wait === undefined) throw status === 0 ? lost() : refused();
      trouble(piece.number, true);
      await pause(signal, wait);
    }
  };

  const next = [...queue];
  const lane = async () => {
    for (let piece = next.shift(); piece; piece = next.shift()) await deliver(piece);
  };
  try {
    await Promise.all(Array.from({ length: Math.min(AT_ONCE, queue.length) }, lane));
  } catch (error) {
    stop();
    throw given() ? cancelled() : error;
  } finally {
    options.signal.removeEventListener("abort", stop);
  }
}

/**
 * Sends `file` on `ticket`, then asks `finish`, and answers what it does.
 * Throws an `UploadStopped` with words for the page when the line or the
 * bucket won't have it, an `AbortError` when `signal` is aborted before the
 * bucket has the file, and whatever `links` or `finish` threw otherwise. Once
 * `finish` is asked a cancel stops nothing, as the server may be making the
 * file: say so on the page. Cancelling the ticket is the caller's.
 */
export async function sendFile<T = void>(ticket: SendTicket, file: Blob, options: SendOptions<T>): Promise<T> {
  const finish = async (): Promise<T> => {
    if (options.signal.aborted) throw cancelled();
    return options.finish ? options.finish() : (undefined as T);
  };
  await send(ticket, file, options);
  try {
    return await finish();
  } catch (error) {
    const missing = ticket.parts ? missingParts(error) : null;
    if (!missing) throw error;
    await send(ticket, file, options, missing);
    return finish();
  }
}
