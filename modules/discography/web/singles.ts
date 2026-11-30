// "Upload a track" (0.1.6, the video contract's §2 F): what discography's
// `refs.upload` entry loads (decision 0081). A picker, featured's, hands it each
// file: `upload` makes it a single in Music through POST /admin/singles, telling
// its bytes as they go, and `readiness` says how far that single is from the
// site, null once it's there.
//
// The file goes by XMLHttpRequest, not the typed client: fetch tells nothing of
// a body as it's sent, and a 60 MB master on a slow line needs its percent. Its
// answer is read as the client reads one, a refusal thrown as an ApiProblem.
import { ApiProblem, type RefReadiness, type RefUploader } from "@/kernel";

import { api, asForm, MAX_MASTER_BYTES, TOO_LARGE, type FullTrack } from "./api";

/** Where a single is made from a file. */
export const SINGLES = "/api/discography/admin/singles";

/** Why a cancelled upload stopped: the signal's own reason, or an AbortError. */
function aborted(signal: AbortSignal): Error {
  return signal.reason instanceof Error ? signal.reason : new DOMException("The upload was cancelled.", "AbortError");
}

function refusal(status: number, code: string, detail: string): ApiProblem {
  return new ApiProblem({ type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code });
}

/** The track a single from `file` holds, or the site's refusal; `sent` hears its bytes. */
function sendSingle(file: File, sent: (bytes: number) => void, signal: AbortSignal): Promise<FullTrack> {
  if (signal.aborted) return Promise.reject(aborted(signal));
  if (file.size > MAX_MASTER_BYTES) return Promise.reject(refusal(413, "discography.too_large", TOO_LARGE));
  return new Promise<FullTrack>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const cancel = () => {
      xhr.abort();
    };
    const done = () => {
      signal.removeEventListener("abort", cancel);
    };
    xhr.open("POST", SINGLES);
    // The form's own bytes are counted too: never more than the file's.
    xhr.upload.onprogress = (event) => {
      sent(Math.min(event.loaded, file.size));
    };
    xhr.onload = () => {
      done();
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as FullTrack);
        } catch {
          reject(refusal(xhr.status, "kernel.unexpected_answer", "The site answered without the track."));
        }
        return;
      }
      const type = xhr.getResponseHeader("content-type") ?? "application/json";
      void ApiProblem.from(new Response(xhr.responseText, { status: xhr.status, headers: { "content-type": type } })).then(reject);
    };
    xhr.onerror = () => {
      done();
      reject(ApiProblem.unreachable());
    };
    xhr.onabort = () => {
      done();
      reject(aborted(signal));
    };
    signal.addEventListener("abort", cancel, { once: true });
    xhr.send(asForm(file));
  });
}

/**
 * What the picker's row says while the single's stream file is made, or once it
 * failed. It promises the site only while the job will publish the single or it's
 * live already, and calls it a draft only while it is one: someone may schedule or
 * unpublish it meanwhile (CodeRabbit on #187).
 */
function readinessOf(track: FullTrack): RefReadiness | null {
  const { audio } = track;
  if (audio.state === "processing") {
    const making = audio.percent ? `Making the stream file ${String(audio.percent)}%` : "Making the stream file";
    const goesLive = track.publish_when_ready || track.release_status === "published";
    return { percent: audio.percent, words: `A new single in Music. ${making}${goesLive ? ": it's on the site once that's done." : "."}`, failed: false };
  }
  if (audio.state === "failed") {
    const why = audio.error_words ?? "The stream file couldn't be made.";
    const kept = track.release_status === "draft" ? ", kept as a draft" : "";
    return { percent: null, words: `A new single in Music${kept}. ${why}`, failed: true };
  }
  return null;
}

const uploader: RefUploader = {
  async upload(file, sent, signal) {
    const track = await sendSingle(file, sent, signal);
    return { id: track.id, title: track.title };
  },
  async readiness(id, signal) {
    const { data } = await api.GET("/api/discography/admin/tracks/{track_id}", { params: { path: { track_id: id } }, signal });
    if (!data) throw refusal(502, "kernel.unexpected_answer", "The site answered without the track.");
    return readinessOf(data);
  },
};

export default uploader;
