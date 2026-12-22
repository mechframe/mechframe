/**
 * `sendFile` against a bucket the test answers (decision 0115, contract
 * `dev plans/contracts/uploads-in-parts.md`): one PUT or parts, each sent again
 * when the line drops or goes quiet, and a bar that says 100% only once the
 * bucket has the file.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiProblem } from "../api/problem";
import { ANSWER_MS, STALL_MS, sendFile, type SendTicket, UploadStopped } from "./send";

/** One PUT as the bucket sees it: held until the test moves, answers or cuts it. */
class Put {
  static made: Put[] = [];
  url = "";
  headers: Record<string, string> = {};
  body: Blob = new Blob();
  status = 0;
  over = false;
  upload: { onprogress: ((event: { loaded: number }) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;

  open(method: string, url: string) {
    expect(method).toBe("PUT");
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: Blob) {
    this.body = body;
    Put.made.push(this);
  }
  abort() {
    if (this.over) return;
    this.over = true;
    this.onabort?.();
  }
  move(loaded: number) {
    this.upload.onprogress?.({ loaded });
  }
  answer(status = 200) {
    this.over = true;
    this.status = status;
    this.onload?.();
  }
  cut() {
    this.over = true;
    this.onerror?.();
  }
  /** Which part this PUT carries, and on which of its links. */
  get part(): string {
    return this.url.replace("https://bucket.test/", "");
  }
}

const open = () => Put.made.filter((put) => !put.over);
const settle = () => vi.advanceTimersByTimeAsync(0);

const WHOLE: SendTicket = { url: "https://bucket.test/whole", headers: { "Content-Type": "video/mp4" }, parts: null };
/** 25 bytes in parts of 10: two whole ones and one of 5. */
const PARTS: SendTicket = { url: null, headers: {}, parts: { size: 10, count: 3 } };
const FILE = new File(["abcdefghijklmnopqrstuvwxy"], "clip.mp4", { type: "video/mp4" });

function start(ticket: SendTicket, more: Partial<Parameters<typeof sendFile>[2]> = {}) {
  const controller = new AbortController();
  const asked: Record<number, number> = {};
  const links = vi.fn((numbers: number[]) =>
    Promise.resolve(
      numbers.map((number) => {
        asked[number] = (asked[number] ?? 0) + 1;
        return { number, url: `https://bucket.test/${String(number)}-link${String(asked[number])}` };
      }),
    ),
  );
  const sent: number[] = [];
  const waiting: boolean[] = [];
  const result = { state: "sending" as "sending" | "done" | "failed", error: null as unknown };
  const finished = sendFile(ticket, FILE, {
    links,
    sent: (bytes) => sent.push(bytes),
    waiting: (now) => waiting.push(now),
    signal: controller.signal,
    ...more,
  }).then(
    () => {
      result.state = "done";
    },
    (error: unknown) => {
      result.state = "failed";
      result.error = error;
    },
  );
  return { controller, links, sent, waiting, result, finished };
}

let online = true;

beforeEach(() => {
  Put.made = [];
  online = true;
  vi.useFakeTimers();
  vi.stubGlobal("XMLHttpRequest", Put);
  vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("one PUT", () => {
  it("sends the whole file with the ticket's headers and asks for no part", async () => {
    const run = start(WHOLE);
    await settle();
    const [put] = Put.made;
    expect(put?.headers).toEqual({ "Content-Type": "video/mp4" });
    expect(put?.body).toBe(FILE);
    put?.move(25);
    // Every byte handed over isn't the bucket's answer: the bar stops short of full.
    expect(run.sent.at(-1)).toBe(24);
    expect(run.result.state).toBe("sending");
    put?.answer();
    await run.finished;
    expect(run.sent.at(-1)).toBe(25);
    expect(run.links).not.toHaveBeenCalled();
  });

  it("is sent again when the line drops", async () => {
    const run = start(WHOLE);
    await settle();
    Put.made[0]?.cut();
    await vi.advanceTimersByTimeAsync(1000);
    expect(Put.made).toHaveLength(2);
    Put.made[1]?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("stops at once when the bucket refuses it, since its link won't change", async () => {
    const run = start(WHOLE);
    await settle();
    Put.made[0]?.answer(403);
    await run.finished;
    expect(run.result.error).toEqual(new UploadStopped("The bucket didn't take the file. Try again."));
    expect(Put.made).toHaveLength(1);
  });
});

describe("parts", () => {
  it("sends each part's own bytes, three at a time", async () => {
    const run = start(PARTS);
    await settle();
    expect(open().map((put) => put.part)).toEqual(["1-link1", "2-link1", "3-link1"]);
    expect(await Promise.all(Put.made.map((put) => put.body.text()))).toEqual(["abcdefghij", "klmnopqrst", "uvwxy"]);
    expect(Put.made.every((put) => put.body.type === "" && Object.keys(put.headers).length === 0)).toBe(true);
    for (const put of open()) put.answer();
    await run.finished;
    expect(run.sent.at(-1)).toBe(25);
    expect(run.waiting).toEqual([]);
  });

  it("has no more than three on their way", async () => {
    const run = start({ url: null, headers: {}, parts: { size: 5, count: 5 } });
    await settle();
    expect(open()).toHaveLength(3);
    Put.made[1]?.answer();
    await settle();
    expect(open().map((put) => put.part)).toEqual(["1-link1", "3-link1", "4-link1"]);
    run.controller.abort();
    await run.finished;
  });

  it("sends only the part that was cut off again, on a fresh link", async () => {
    const run = start(PARTS);
    await settle();
    const [one, two, three] = Put.made;
    one?.answer();
    three?.answer();
    await settle();
    two?.move(6);
    expect(run.sent.at(-1)).toBe(21);
    two?.cut();
    await settle();
    expect(run.sent.at(-1)).toBe(15); // what the cut part had sent doesn't count
    expect(run.waiting).toEqual([true]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(open().map((put) => put.part)).toEqual(["2-link2"]);
    Put.made.at(-1)?.move(3);
    expect(run.waiting).toEqual([true, false]);
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
    expect(run.sent.at(-1)).toBe(25);
  });

  it("gives up on a part that goes quiet, and sends it again", async () => {
    const run = start(PARTS);
    await settle();
    const [one, two, three] = Put.made;
    one?.answer();
    three?.answer();
    two?.move(4);
    await vi.advanceTimersByTimeAsync(STALL_MS - 1);
    expect(two?.over).toBe(false);
    two?.move(5); // still moving, however slowly
    await vi.advanceTimersByTimeAsync(STALL_MS - 1);
    expect(two?.over).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(two?.over).toBe(true);
    await vi.advanceTimersByTimeAsync(1000);
    expect(open().map((put) => put.part)).toEqual(["2-link2"]);
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("leaves a part alone while the others move, since a slow line may send them one by one", async () => {
    const run = start(PARTS);
    await settle();
    const [one, two, three] = Put.made;
    three?.answer();
    for (let quiet = 0; quiet < ANSWER_MS - 20_000; quiet += 20_000) {
      await vi.advanceTimersByTimeAsync(20_000);
      one?.move(1);
    }
    expect(two?.over).toBe(false);
    // One that never moves at all is still given up in the end, the line busy or not.
    await vi.advanceTimersByTimeAsync(20_000);
    expect(two?.over).toBe(true);
    expect(one?.over).toBe(false);
    run.controller.abort();
    await run.finished;
  });

  it("doesn't wait for ever at 100% for an answer that never comes", async () => {
    // Staging, 2026-12-22: every byte handed over, then 20 minutes of nothing.
    const run = start(PARTS);
    await settle();
    const [one, two, three] = Put.made;
    one?.answer();
    three?.answer();
    two?.move(10);
    await vi.advanceTimersByTimeAsync(STALL_MS);
    expect(two?.over).toBe(false); // the bucket has longer to answer than a line has to move
    await vi.advanceTimersByTimeAsync(ANSWER_MS - STALL_MS);
    expect(two?.over).toBe(true);
    await vi.advanceTimersByTimeAsync(1000);
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("asks for a fresh link when the bucket says one has run out", async () => {
    const run = start(PARTS);
    await settle();
    Put.made[0]?.answer(403);
    Put.made[1]?.answer();
    Put.made[2]?.answer();
    await vi.advanceTimersByTimeAsync(1000);
    expect(open().map((put) => put.part)).toEqual(["1-link2"]);
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("stops after five more tries, and stops the others with it", async () => {
    const run = start(PARTS);
    await settle();
    for (const wait of [1, 2, 4, 8, 16]) {
      open()
        .find((put) => put.part.startsWith("1-"))
        ?.cut();
      for (const put of open()) put.move(1);
      await vi.advanceTimersByTimeAsync(wait * 1000 - 1);
      expect(open().some((put) => put.part.startsWith("1-"))).toBe(false);
      await vi.advanceTimersByTimeAsync(1);
      expect(open().some((put) => put.part.startsWith("1-"))).toBe(true);
    }
    open()
      .find((put) => put.part.startsWith("1-"))
      ?.cut();
    await run.finished;
    expect(run.result.error).toEqual(new UploadStopped("The upload stopped before it finished. Check the connection and try again."));
    expect(open()).toEqual([]);
  });

  it("waits while the computer is offline without using up its tries", async () => {
    const run = start(PARTS);
    await settle();
    Put.made[1]?.answer();
    Put.made[2]?.answer();
    // More often than there are tries (CodeRabbit and cubic on #291).
    for (let drop = 0; drop < 8; drop += 1) {
      online = false;
      open()[0]?.cut();
      await vi.advanceTimersByTimeAsync(10 * 60_000);
      expect(open()).toEqual([]);
      expect(run.result.state).toBe("sending");
      online = true;
      window.dispatchEvent(new Event("online"));
      await settle();
      expect(open()).toHaveLength(1);
    }
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("stops every part and asks for nothing more once it's cancelled", async () => {
    const run = start(PARTS);
    await settle();
    Put.made[0]?.cut();
    run.controller.abort();
    await run.finished;
    expect(run.result.error).toMatchObject({ name: "AbortError" });
    expect(open()).toEqual([]);
    // The part that was cut had a second's wait before its next link.
    const asked = run.links.mock.calls.length;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(run.links).toHaveBeenCalledTimes(asked);
    expect(Put.made).toHaveLength(3);
  });

  it("doesn't wait for a link that never comes, cancelled or not (Codex on #291)", async () => {
    const never = () => new Promise<never>(() => undefined);
    const cancelled = start(PARTS, { links: never });
    await settle();
    cancelled.controller.abort();
    await settle();
    expect(cancelled.result.error).toMatchObject({ name: "AbortError" });

    let calls = 0;
    const run = start(PARTS, {
      links: (numbers) => {
        calls += 1;
        return calls <= 3 ? never() : Promise.resolve(numbers.map((number) => ({ number, url: `https://bucket.test/${String(number)}` })));
      },
    });
    await vi.advanceTimersByTimeAsync(STALL_MS);
    expect(run.waiting).toEqual([true]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(open()).toHaveLength(3);
    for (const put of open()) put.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
  });

  it("doesn't finish an upload cancelled as its last byte landed (CodeRabbit on #291)", async () => {
    const finish = vi.fn(() => Promise.resolve());
    const run = start(PARTS, {
      finish,
      sent: (bytes) => {
        if (bytes === FILE.size) run.controller.abort();
      },
    });
    await settle();
    for (const put of open()) put.answer();
    await run.finished;
    expect(run.result.error).toMatchObject({ name: "AbortError" });
    expect(finish).not.toHaveBeenCalled();
  });

  it("sends nothing on a link that comes with the cancel (CodeRabbit on #291)", async () => {
    const run = start(PARTS);
    // The links are asked for and answered by now, and no part has gone yet.
    expect(run.links).toHaveBeenCalledTimes(3);
    run.controller.abort();
    await run.finished;
    expect(run.result.error).toMatchObject({ name: "AbortError" });
    await settle();
    expect(Put.made).toEqual([]);
  });

  it("doesn't wait for the line once it's cancelled as the line drops", async () => {
    const controller = new AbortController();
    const run = start(WHOLE, {
      signal: controller.signal,
      waiting: () => {
        controller.abort();
      },
    });
    await settle();
    online = false;
    Put.made[0]?.cut();
    await settle();
    expect(run.result.error).toMatchObject({ name: "AbortError" });
  });

  it("sends nothing when it was cancelled before it began", async () => {
    const controller = new AbortController();
    controller.abort();
    const run = start(PARTS, { signal: controller.signal });
    await run.finished;
    expect(run.result.error).toMatchObject({ name: "AbortError" });
    expect(Put.made).toEqual([]);
  });

  it("tries again when the site can't be reached for a link, and not when it refuses one", async () => {
    let calls = 0;
    const run = start(PARTS, {
      links: (numbers) => {
        calls += 1;
        if (calls === 1) return Promise.reject(ApiProblem.unreachable());
        return Promise.resolve(numbers.map((number) => ({ number, url: `https://bucket.test/${String(number)}` })));
      },
    });
    await vi.advanceTimersByTimeAsync(1000);
    expect(open()).toHaveLength(3);
    for (const put of open()) put.answer();
    await run.finished;
    expect(run.result.state).toBe("done");

    const gone = new ApiProblem({ type: "", title: "Not found", status: 404, detail: "There's no such upload.", code: "kernel.upload_not_found" });
    const refused = start(PARTS, { links: () => Promise.reject(gone) });
    await refused.finished;
    expect(refused.result.error).toBe(gone);
  });
});

describe("the finish", () => {
  const missing = (numbers: unknown) =>
    new ApiProblem({ type: "", title: "Conflict", status: 409, detail: "The file hasn't arrived yet.", code: "kernel.upload_missing", missing: numbers });

  it("sends the parts the site says never came, once, and finishes again", async () => {
    const finish = vi.fn<() => Promise<void>>().mockRejectedValueOnce(missing([2])).mockResolvedValueOnce();
    const run = start(PARTS, { finish });
    await settle();
    for (const put of open()) put.answer();
    await settle();
    expect(open().map((put) => put.part)).toEqual(["2-link2"]);
    Put.made.at(-1)?.answer();
    await run.finished;
    expect(run.result.state).toBe("done");
    expect(finish).toHaveBeenCalledTimes(2);
  });

  it("answers what the finish answers, and passes on any other refusal", async () => {
    const controller = new AbortController();
    const done = sendFile(WHOLE, FILE, { links: () => Promise.resolve([]), sent: () => undefined, signal: controller.signal, finish: () => Promise.resolve("the video") });
    await settle();
    Put.made[0]?.answer();
    expect(await done).toBe("the video");

    const refusal = missing(undefined);
    const run = start(WHOLE, { finish: () => Promise.reject(refusal) });
    await settle();
    open()[0]?.answer();
    await run.finished;
    expect(run.result.error).toBe(refusal);
  });
});
