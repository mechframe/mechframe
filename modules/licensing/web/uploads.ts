// A beat's files on their way up (0.1.1): a ticket, the file sent straight to the
// bucket by the kernel's `sendFile` (a big one in parts, what drops sent again),
// then kept as the beat's file of its format. They're held here, not by the
// editor, so an upload goes on while other admin pages are used in the same tab,
// and its row is there again when the beat is opened. Closing or reloading the
// tab would lose one, so the browser asks first.
import { useMemo, useSyncExternalStore } from "react";

import { ApiProblem, UploadStopped, sendFile } from "@/kernel";

import { FILES, type Beat, type BeatFormat } from "./admin";
import { api } from "./api";

export type Upload = {
  id: number;
  beat: string;
  format: BeatFormat;
  name: string;
  bytes: number;
  sent: number;
  /** Something dropped, and waits to be sent again. */
  waiting: boolean;
  /** The bucket has it, and the beat is taking it: a cancel can't stop that. */
  finishing: boolean;
  cancel: () => void;
};

let going: readonly Upload[] = [];
let turns = 0;
const listeners = new Set<() => void>();

function set(next: readonly Upload[]) {
  going = next;
  for (const each of listeners) each();
}

function change(id: number, now: Partial<Upload>) {
  set(going.map((each) => (each.id === id ? { ...each, ...now } : each)));
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The beat's uploads as they stand, one a format at most. */
export function useUploads(beat: string | null): readonly Upload[] {
  const all = useSyncExternalStore(subscribe, () => going);
  return useMemo(() => all.filter((each) => each.beat === beat), [all, beat]);
}

/** Cancels every upload of `beat`, or of every beat: a deleted beat's, and a test's at its end. */
export function stopUploads(beat?: string): void {
  for (const each of [...going]) if (beat === undefined || each.beat === beat) each.cancel();
}

/** The browser's own question before the tab is closed or reloaded, while a file would be lost with it. */
function tabHold(): (holds: boolean) => void {
  const ask = (event: BeforeUnloadEvent) => {
    event.preventDefault();
  };
  return (holds) => {
    if (holds) window.addEventListener("beforeunload", ask);
    else window.removeEventListener("beforeunload", ask);
  };
}

function refusal(status: number, code: string, detail: string): ApiProblem {
  return new ApiProblem({ type: `urn:mechframe:problem:${code}`, title: "Not uploaded", status, detail, code });
}

function giveUp(uploadId: string): void {
  void api.DELETE("/api/licensing/admin/uploads/{upload_id}", { params: { path: { upload_id: uploadId } } }).catch(() => undefined);
}

async function send(beat: string, format: BeatFormat, file: File, signal: AbortSignal, told: (now: Partial<Upload>) => void): Promise<Beat> {
  const { data: ticket } = await api.POST("/api/licensing/admin/works/{work_id}/uploads", {
    params: { path: { work_id: beat } },
    body: { format, filename: file.name, size: file.size },
  });
  if (!ticket) throw refusal(502, "kernel.unexpected_answer", "The site answered without a ticket.");
  try {
    signal.throwIfAborted();
    return await sendFile(ticket, file, {
      links: async (numbers) => {
        const { data } = await api.POST("/api/licensing/admin/uploads/{upload_id}/parts", { params: { path: { upload_id: ticket.id } }, body: { numbers } });
        if (!data) throw refusal(502, "kernel.unexpected_answer", "The site answered without the parts' links.");
        return data.links;
      },
      sent: (sent) => {
        told({ sent });
      },
      waiting: (waiting) => {
        told({ waiting });
      },
      signal,
      finish: async () => {
        told({ finishing: true });
        try {
          const { data } = await api.POST("/api/licensing/admin/works/{work_id}/files", {
            params: { path: { work_id: beat } },
            body: { format, upload_id: ticket.id },
          });
          if (!data) throw refusal(502, "kernel.unexpected_answer", "The site answered without the beat.");
          return data;
        } catch (error) {
          // Parts that never came are sent again, and a cancel stops those.
          if (ticket.parts && error instanceof ApiProblem && error.code === "kernel.upload_missing") told({ finishing: false });
          throw error;
        }
      },
    });
  } catch (error) {
    giveUp(ticket.id);
    throw error instanceof UploadStopped ? refusal(422, "licensing.upload_stopped", error.message) : error;
  }
}

/** `file` sent as the beat's `format`: the beat with it, or null when it was cancelled. Refused here when it's empty or too large. */
export async function upload(beat: string, format: BeatFormat, file: File): Promise<Beat | null> {
  const kind = FILES.find((each) => each.format === format);
  if (file.size === 0) throw refusal(422, "licensing.empty_file", `${file.name} is empty.`);
  if (kind && file.size > kind.most) throw refusal(413, "licensing.too_large", `${file.name} is too large. ${kind.hint}`);
  const controller = new AbortController();
  const id = (turns += 1);
  const hold = tabHold();
  const forget = () => {
    hold(false);
    set(going.filter((each) => each.id !== id));
  };
  let finishing = false;
  const cancel = () => {
    controller.abort();
    // While the beat is taking it a cancel can't stop it, so its row stays until that's answered.
    if (!finishing) forget();
  };
  set([...going, { id, beat, format, name: file.name, bytes: file.size, sent: 0, waiting: false, finishing: false, cancel }]);
  hold(true);
  try {
    return await send(beat, format, file, controller.signal, (now) => {
      if (now.finishing !== undefined) {
        finishing = now.finishing;
        hold(!finishing && !controller.signal.aborted);
      }
      change(id, now);
    });
  } catch (error) {
    if (controller.signal.aborted) return null;
    throw error;
  } finally {
    forget();
  }
}
