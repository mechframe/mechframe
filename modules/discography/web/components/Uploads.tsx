// The songs on their way up on Music's own pages (0.1.9): each one's row, as
// Media draws a video's. The page holds them, not the form beside them, so a
// long upload locks nothing, and its row is still there after another track was
// picked and back.
import { useEffect, useRef, useState, type RefObject } from "react";

import { Button } from "@/kernel";

import type { FullTrack } from "../api";
import type { Told } from "../sending";

export type MasterUpload = {
  /** What it's for: a track's id, or the release's list. */
  key: string;
  name: string;
  bytes: number;
  sent: number;
  waiting: boolean;
  finishing: boolean;
  cancel: () => void;
};

export type MasterUploads = {
  /** The one on its way for `key`. */
  of: (key: string) => MasterUpload | undefined;
  /** How many leaving the page would stop: one whose track is being made is made whether anyone stays or not. */
  sending: number;
  /** Cancels what's on its way for `key` now, whatever a draw before had. */
  stop: (key: string) => void;
  /** Sends `file`, its row told as it goes: what `send` answers, or null when it was cancelled. */
  run: (key: string, file: File, send: (signal: AbortSignal, told: Told) => Promise<FullTrack>) => Promise<FullTrack | null>;
};

export function useMasterUploads(): MasterUploads {
  const [uploads, setUploads] = useState<(MasterUpload & { turn: number })[]>([]);
  const turns = useRef(0);
  const going = useRef(new Map<number, { key: string; cancel: () => void }>());
  // Leaving the page stops them, as it says before it's left: their rows and Cancel go with it.
  useEffect(() => {
    const live = going.current;
    return () => {
      for (const each of [...live.values()]) each.cancel();
    };
  }, []);

  async function run(key: string, file: File, send: (signal: AbortSignal, told: Told) => Promise<FullTrack>): Promise<FullTrack | null> {
    const controller = new AbortController();
    const turn = (turns.current += 1);
    const change = (now: Partial<MasterUpload>) => {
      setUploads((all) => all.map((each) => (each.turn === turn ? { ...each, ...now } : each)));
    };
    const forget = () => {
      going.current.delete(turn);
      setUploads((all) => all.filter((each) => each.turn !== turn));
    };
    // While its track is being made a cancel can't stop it, so its row stays until that's answered.
    // Parts that turn out never to have come aren't sent again then.
    let made = false;
    const cancel = () => {
      controller.abort();
      if (!made) forget();
    };
    going.current.set(turn, { key, cancel });
    setUploads((all) => [...all, { key, turn, name: file.name, bytes: file.size, sent: 0, waiting: false, finishing: false, cancel }]);
    try {
      return await send(controller.signal, {
        sent: (sent) => {
          change({ sent });
        },
        waiting: (waiting) => {
          change({ waiting });
        },
        finishing: (finishing) => {
          made = finishing;
          change({ finishing });
        },
      });
    } catch (error) {
      if (controller.signal.aborted) return null;
      throw error;
    } finally {
      forget();
    }
  }

  function stop(key: string) {
    for (const each of [...going.current.values()]) if (each.key === key) each.cancel();
  }

  return { of: (key) => uploads.find((each) => each.key === key), sending: uploads.filter((each) => !each.finishing).length, stop, run };
}

/** What tells the page the focus is on a button that goes with an upload. */
type Held = { onFocus: () => void; onBlur: () => void };

/**
 * The keyboard's place, kept as an upload's buttons come and go (VM Website's
 * UP2): from one that went to the next song's Cancel, or to the button that
 * starts an upload once it can be pressed again. A place taken elsewhere stays.
 * `held` goes on each button that goes with an upload, `cancelRef` on the row's
 * Cancel and `startRef` on the button that starts one.
 */
export function useUploadPlace(): { held: Held; cancelRef: RefObject<HTMLButtonElement | null>; startRef: RefObject<HTMLButtonElement | null> } {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const startRef = useRef<HTMLButtonElement>(null);
  // Still true once the button with the focus is gone: React says no blur for one it takes away.
  const mine = useRef(false);
  // Any other place taken ends that, once the button is gone too. It hears each focus before `held` does.
  useEffect(() => {
    const elsewhere = () => {
      mine.current = false;
    };
    document.addEventListener("focusin", elsewhere, true);
    return () => {
      document.removeEventListener("focusin", elsewhere, true);
    };
  }, []);
  useEffect(() => {
    if (!mine.current || document.activeElement !== document.body) return;
    const next = cancelRef.current ?? (startRef.current?.disabled ? null : startRef.current);
    if (!next) return; // a song is finishing: the next button isn't there yet
    next.focus({ preventScroll: true });
  });
  const held: Held = {
    onFocus: () => {
      mine.current = true;
    },
    onBlur: () => {
      mine.current = false;
    },
  };
  return { held, cancelRef, startRef };
}

/** A song's upload: its name, its bar, how far it's got, and Cancel until the bucket has it. */
export function UploadRow({ upload, held, cancelRef, more = 0 }: { upload: MasterUpload; held: Held; cancelRef: RefObject<HTMLButtonElement | null>; more?: number }) {
  const percent = upload.bytes ? Math.min(100, Math.round((upload.sent / upload.bytes) * 100)) : 0;
  const size = `${String(Math.max(1, Math.round(upload.bytes / 1024 ** 2)))} MB`;
  return (
    <div className="mf-music-upload">
      <span className="mf-music-upload-name">{upload.name}</span>
      {upload.finishing ? (
        <span className="mf-music-hint">Finishing…</span>
      ) : (
        <Button {...held} ref={cancelRef} size="small" aria-label={`Cancel ${upload.name}`} onClick={upload.cancel}>
          Cancel
        </Button>
      )}
      <span role="progressbar" aria-label={`Uploading ${upload.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} className="mf-music-progress">
        <span style={{ width: `${String(percent)}%` }} />
      </span>
      <span className="mf-music-hint mf-music-upload-said">
        {/* Here from the start, empty: a screen reader says what's put into it, not one that comes with its words. */}
        <span role="status">{upload.waiting ? "Connection dropped. Trying again." : null}</span>
        {upload.waiting ? null : (
          <span>
            {percent}% of {size}
            {more ? `, ${String(more)} more after it` : ""}
          </span>
        )}
      </span>
    </div>
  );
}
