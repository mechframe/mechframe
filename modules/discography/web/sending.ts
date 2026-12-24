// A song's file from the browser to Music (0.1.9, decision 0117,
// `dev plans/contracts/masters-in-parts.md`): a ticket, the file sent straight to
// the private bucket by the kernel's `sendFile` (a big one in parts, what drops
// sent again), then the ticket spent: on a track, a single or a new master.
// Everything that stops one is an ApiProblem with words for the page.
import { ApiProblem, UploadStopped, sendFile } from "@/kernel";

import { api, MAX_MASTER_BYTES, NOT_AUDIO, TOO_LARGE, type FullTrack } from "./api";

/** What an upload tells the page as it goes. */
export type Told = {
  /** How many of the file's bytes are sent; it falls back when a part is lost. */
  sent: (bytes: number) => void;
  /** True while something that dropped waits for its next try. */
  waiting?: ((waiting: boolean) => void) | undefined;
  /** True once the bucket has the file and the track is being made, which a cancel can't stop. */
  finishing?: ((finishing: boolean) => void) | undefined;
};

export function refusal(status: number, code: string, detail: string): ApiProblem {
  return new ApiProblem({ type: `urn:mechframe:problem:${code}`, title: "Not uploaded", status, detail, code });
}

/** `file` sent, and what `make` answers for its ticket. Refused here when it's too large, before anything is sent. */
async function sendMaster(file: File, signal: AbortSignal, told: Told, make: (uploadId: string) => Promise<FullTrack | undefined>): Promise<FullTrack> {
  if (file.size > MAX_MASTER_BYTES) throw refusal(413, "discography.too_large", TOO_LARGE);
  if (file.size === 0) throw refusal(415, "discography.not_audio", NOT_AUDIO);
  signal.throwIfAborted();
  const { data: ticket } = await api.POST("/api/discography/admin/uploads", { body: { filename: file.name, size: file.size } });
  if (!ticket) throw refusal(502, "kernel.unexpected_answer", "The site answered without a ticket.");
  try {
    return await sendFile(ticket, file, {
      links: async (numbers) => {
        const { data } = await api.POST("/api/discography/admin/uploads/{upload_id}/parts", { params: { path: { upload_id: ticket.id } }, body: { numbers } });
        if (!data) throw refusal(502, "kernel.unexpected_answer", "The site answered without the parts' links.");
        return data.links;
      },
      sent: told.sent,
      ...(told.waiting ? { waiting: told.waiting } : {}),
      signal,
      finish: async () => {
        told.finishing?.(true);
        try {
          const track = await make(ticket.id);
          if (!track) throw refusal(502, "kernel.unexpected_answer", "The site answered without the track.");
          return track;
        } catch (error) {
          // Parts that never came are sent again, and a cancel stops those.
          if (ticket.parts && error instanceof ApiProblem && error.code === "kernel.upload_missing") told.finishing?.(false);
          throw error;
        }
      },
    });
  } catch (error) {
    // A cancel, or anything refused after the ticket: the ticket and what landed go.
    void api.DELETE("/api/discography/admin/uploads/{upload_id}", { params: { path: { upload_id: ticket.id } } }).catch(() => undefined);
    throw error instanceof UploadStopped ? refusal(422, "discography.upload_stopped", error.message) : error;
  }
}

/** A new track at the end of the release from `file`. */
export function uploadTrack(releaseId: string, file: File, signal: AbortSignal, told: Told): Promise<FullTrack> {
  return sendMaster(
    file,
    signal,
    told,
    async (upload_id) => (await api.POST("/api/discography/admin/releases/{release_id}/tracks/upload", { params: { path: { release_id: releaseId } }, body: { upload_id } })).data,
  );
}

/** A new master for the track: the old stream plays until the new one is ready. */
export function replaceAudio(trackId: string, file: File, signal: AbortSignal, told: Told): Promise<FullTrack> {
  return sendMaster(
    file,
    signal,
    told,
    async (upload_id) => (await api.PUT("/api/discography/admin/tracks/{track_id}/audio", { params: { path: { track_id: trackId } }, body: { upload_id } })).data,
  );
}

/** A single in Music from `file` (0.1.6): a draft that goes live once its stream file is made. */
export function uploadSingle(file: File, signal: AbortSignal, told: Told): Promise<FullTrack> {
  return sendMaster(file, signal, told, async (upload_id) => (await api.POST("/api/discography/admin/singles", { body: { upload_id } })).data);
}
