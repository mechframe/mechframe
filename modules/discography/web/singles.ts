// "Upload a track" (0.1.6, the video contract's §2 F): what discography's
// `refs.upload` entry loads (decision 0081). A picker, featured's, hands it each
// file: `upload` makes it a single in Music, its bytes told as they go and its
// drops too (0.1.9, `sending.ts`), and `readiness` says how far that single is
// from the site, null once it's there.
import type { RefReadiness, RefUploader } from "@/kernel";

import { api, type FullTrack } from "./api";
import { refusal, uploadSingle } from "./sending";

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
  async upload(file, sent, signal, waiting) {
    const track = await uploadSingle(file, signal, { sent, waiting });
    return { id: track.id, title: track.title };
  },
  async readiness(id, signal) {
    const { data } = await api.GET("/api/discography/admin/tracks/{track_id}", { params: { path: { track_id: id } }, signal });
    if (!data) throw refusal(502, "kernel.unexpected_answer", "The site answered without the track.");
    return readinessOf(data);
  },
};

export default uploader;
