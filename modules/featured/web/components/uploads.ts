// The picker's uploads (the video contract §2 G; decisions 0081 and 0084): a file
// goes to the module that owns the type, through its `refs.upload` entry, and the
// thing it makes is added to the player's list. Players holds them, not the picker,
// so closing the picker or changing tabs stops nothing; leaving the page does, and
// the page asks first. They go one at a time, and `readiness`, where the entry
// gives one, is asked until the thing is ready or says it failed.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ApiProblem, failureWords, type RefReadiness, type RefUploadEntry, type RefUploader } from "@/kernel";

import { SLOT, api, type AdminRef } from "../api";

/** How often a thing being made ready is asked about. */
export const ASK_EVERY_MS = 2000;

/** An entry as a slot gives it, with its module's key. */
export type Offer = RefUploadEntry & { key: string };

export type Upload = {
  /** A key of its own, for the row. */
  n: number;
  slotKey: string;
  type: string;
  into: string;
  fileName: string;
  fileSize: number;
  /** Bytes sent so far. */
  sent: number;
  /** While it goes up: something waits to be sent again, dropped or answered with an error that's tried again (decision 0115). */
  waiting: boolean;
  /** Waiting or going up; made, its thing in `ref`; or refused, with the words why. */
  stage: "sending" | "made" | "refused";
  /** The thing made: its `live` and `line` are brought up to date once it's ready. */
  ref: AdminRef | null;
  /** How far the thing is from ready; null once it is, or when its entry never says. */
  readiness: RefReadiness | null;
  words: string;
};

type Events = {
  /** A thing is made: it goes in the player's list. */
  onMade: (slotKey: string, type: string, ref: AdminRef) => void;
  /** A thing made is ready: its row in the list reads it again. */
  onReady: (slotKey: string, type: string, ref: AdminRef) => void;
};

export type Uploads = {
  all: readonly Upload[];
  /** True while a file is waiting or going up: leaving the page would stop it. */
  sending: boolean;
  start: (slotKey: string, offer: Offer, files: readonly File[]) => void;
  /** Stops a file that isn't made yet, and drops its row; drops a refused one. */
  cancel: (n: number) => void;
  /** Drops the rows of a player's things that are in and ready: the picker's list has them. */
  prune: (slotKey: string) => void;
};

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    signal.addEventListener("abort", done, { once: true });
  });
}

function wordsOf(error: unknown): string {
  if (error instanceof ApiProblem) return Object.values(error.errors).flat().join(" ") || error.detail;
  return error instanceof Error ? failureWords(error) : "The upload didn't go through. Try again.";
}

/** Whether it's been stopped, read afresh: it changes while an await waits. */
function stopped(signal: AbortSignal): boolean {
  return signal.aborted;
}

/** A refusal that asking again won't change. */
function settled(error: unknown): boolean {
  return error instanceof ApiProblem && error.status >= 400 && error.status < 500 && error.status !== 429;
}

let made = 0;

export function useUploads({ onMade, onReady }: Events): Uploads {
  const queryClient = useQueryClient();
  const [all, setAll] = useState<Upload[]>([]);
  const controllers = useRef(new Map<number, AbortController>());
  // One file at a time, in the order they were chosen.
  const queue = useRef<Promise<void>>(Promise.resolve());
  // The latest events: an upload outlives the render that started it.
  const events = useRef({ onMade, onReady });
  useEffect(() => {
    events.current = { onMade, onReady };
  });
  useEffect(() => {
    const live = controllers.current;
    return () => {
      for (const controller of live.values()) controller.abort();
    };
  }, []);

  const patch = (n: number, change: Partial<Upload>) => {
    setAll((now) => now.map((each) => (each.n === n ? { ...each, ...change } : each)));
  };

  /** The thing as the picker would show it, newest edit first; by its title if it isn't on that page. */
  async function find(slotKey: string, type: string, thing: { id: string; title: string }): Promise<AdminRef> {
    for (const q of [undefined, thing.title.slice(0, 200)]) {
      try {
        const { data } = await api.GET("/api/featured/admin/slots/{key}/pick", {
          params: { path: { key: slotKey }, query: { type, ...(q ? { q } : {}) } },
        });
        const found = data?.items.find((each) => each.id === thing.id);
        if (found) return found;
      } catch {
        break; // The list reads it at its next save.
      }
    }
    return { type, id: thing.id, title: thing.title, line: "", image: null, path: null, live: false, kind: null };
  }

  const reread = () => {
    void queryClient.invalidateQueries({ queryKey: ["get", `${SLOT}/pick`] });
  };

  async function follow(upload: Upload, uploader: RefUploader, thing: { id: string; title: string }, signal: AbortSignal): Promise<void> {
    if (!uploader.readiness) return;
    while (!stopped(signal)) {
      let answer: RefReadiness | null;
      try {
        answer = await uploader.readiness(thing.id, signal);
      } catch (error) {
        if (stopped(signal)) return;
        if (settled(error)) {
          patch(upload.n, { readiness: { percent: null, words: wordsOf(error), failed: true } });
          return;
        }
        await wait(ASK_EVERY_MS, signal); // The last words stay while the site can't be asked.
        continue;
      }
      if (stopped(signal)) return;
      if (answer === null) {
        const ref = await find(upload.slotKey, upload.type, thing);
        patch(upload.n, { ref, readiness: null });
        events.current.onReady(upload.slotKey, upload.type, ref);
        reread();
        return;
      }
      patch(upload.n, { readiness: answer });
      if (answer.failed) return;
      await wait(ASK_EVERY_MS, signal);
    }
  }

  async function send(upload: Upload, offer: Offer, file: File, signal: AbortSignal): Promise<void> {
    if (stopped(signal)) return;
    try {
      const { default: uploader } = await offer.lazy();
      if (stopped(signal)) return;
      const thing = await uploader.upload(
        file,
        (sent) => {
          if (!stopped(signal)) patch(upload.n, { sent });
        },
        signal,
        (waiting) => {
          if (!stopped(signal)) patch(upload.n, { waiting });
        },
      );
      // Cancelled as it landed: it isn't added.
      if (stopped(signal)) return;
      const ref = await find(upload.slotKey, upload.type, thing);
      const readiness = uploader.readiness ? { percent: null, words: `It's in ${upload.into}.`, failed: false } : null;
      patch(upload.n, { stage: "made", sent: file.size, ref, readiness });
      events.current.onMade(upload.slotKey, upload.type, ref);
      reread();
      void follow(upload, uploader, thing, signal);
    } catch (error) {
      if (!stopped(signal)) patch(upload.n, { stage: "refused", words: wordsOf(error) });
    }
  }

  return {
    all,
    sending: all.some((each) => each.stage === "sending"),
    start: (slotKey, offer, files) => {
      for (const file of files) {
        made += 1;
        const upload: Upload = {
          n: made,
          slotKey,
          type: offer.type,
          into: offer.into,
          fileName: file.name,
          fileSize: file.size,
          sent: 0,
          waiting: false,
          stage: "sending",
          ref: null,
          readiness: null,
          words: "",
        };
        const controller = new AbortController();
        controllers.current.set(upload.n, controller);
        setAll((now) => [...now, upload]);
        queue.current = queue.current.then(() => send(upload, offer, file, controller.signal));
      }
    },
    cancel: (n) => {
      controllers.current.get(n)?.abort();
      controllers.current.delete(n);
      setAll((now) => now.filter((each) => each.n !== n));
    },
    prune: (slotKey) => {
      setAll((now) => now.filter((each) => !(each.slotKey === slotKey && each.stage === "made" && each.readiness === null)));
    },
  };
}
