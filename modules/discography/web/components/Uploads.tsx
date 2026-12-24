// The songs on their way up on Music's own pages (0.1.9): each one's row, as
// Media draws a video's. The page holds them, not the form beside them, so a
// long upload locks nothing, and its row is still there after another track was
// picked and back.
import { useRef, useState } from "react";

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
  /** Sends `file`, its row told as it goes: what `send` answers, or null when it was cancelled. */
  run: (key: string, file: File, send: (signal: AbortSignal, told: Told) => Promise<FullTrack>) => Promise<FullTrack | null>;
};

export function useMasterUploads(): MasterUploads {
  const [uploads, setUploads] = useState<(MasterUpload & { turn: number })[]>([]);
  const turns = useRef(0);

  async function run(key: string, file: File, send: (signal: AbortSignal, told: Told) => Promise<FullTrack>): Promise<FullTrack | null> {
    const controller = new AbortController();
    const turn = (turns.current += 1);
    const change = (now: Partial<MasterUpload>) => {
      setUploads((all) => all.map((each) => (each.turn === turn ? { ...each, ...now } : each)));
    };
    const forget = () => {
      setUploads((all) => all.filter((each) => each.turn !== turn));
    };
    const cancel = () => {
      controller.abort();
      forget();
    };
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

  return { of: (key) => uploads.find((each) => each.key === key), run };
}

/** A song's upload: its name, its bar, how far it's got, and Cancel until the bucket has it. */
export function UploadRow({ upload, more = 0 }: { upload: MasterUpload; more?: number }) {
  const percent = upload.bytes ? Math.min(100, Math.round((upload.sent / upload.bytes) * 100)) : 0;
  const size = `${String(Math.max(1, Math.round(upload.bytes / 1024 ** 2)))} MB`;
  return (
    <div className="mf-music-upload">
      <span className="mf-music-upload-name">{upload.name}</span>
      {upload.finishing ? (
        <span className="mf-music-hint">Finishing…</span>
      ) : (
        <Button size="small" aria-label={`Cancel ${upload.name}`} onClick={upload.cancel}>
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
