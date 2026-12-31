// A player as a site's page reads it (harness/web/featured.html, at
// /featured.html?slot=<key>; dev plans/contracts/featured.md §4): what's live in
// the slot now, in order, through featured's `useFeatured`, drawn as a plain list
// of titles and lines, and a video of Media's under its line as a plain player built on
// media's `useVideo` and `useVideos` (the video contract's §2 E: the site draws its own).
// How a site draws a player is its own; this only shows the read. Sample words only.
import "../../../themes/machined-dark/tokens.css";
import "../../../themes/machined-light/tokens.css";
import "../../../themes/new-release/tokens.css";
import "../../../themes/vibrant-mindz/tokens.css";
import "./frame.css";

import { ApiProblem, LoadError, defineSite, mountApp } from "@/kernel";
import { useFeatured } from "@/modules/featured/public";
import { useVideo, useVideos, type PublicVideo } from "@/modules/media/public";

/** A video of Media's, played from the bucket: plain buttons, its volume, its state and its place. */
function Player({ video }: { video: PublicVideo }) {
  const { videoRef, stageRef, props, state, toggle, position_ms, muted, toggleMute, volume, setVolume, canSetVolume } = useVideo(video);
  return (
    <div ref={stageRef}>
      <video ref={videoRef} width={320} height={180} {...props} />
      <button type="button" onClick={toggle}>
        {state === "playing" || state === "loading" ? "Pause" : "Play"}
      </button>
      <button type="button" onClick={toggleMute}>
        {muted ? "Unmute" : "Mute"}
      </button>
      {canSetVolume ? (
        <input
          type="range"
          min={0}
          max={100}
          aria-label="Volume"
          value={Math.round(volume * 100)}
          onChange={(event) => {
            setVolume(Number(event.target.value) / 100);
          }}
        />
      ) : null}
      <p>State: {state}</p>
      <p>Seconds in: {Math.floor(position_ms / 1000)}</p>
    </div>
  );
}

function VideoItem({ id }: { id: string }) {
  const { videos } = useVideos([id]);
  const video = videos[0];
  return video ? <Player video={video} /> : null;
}

function Featured() {
  const key = new URLSearchParams(window.location.search).get("slot") ?? "spotlight";
  const found = useFeatured(key);
  if (found.error) {
    // Only a 404 means there's no such player; anything else can be tried again (cubic on #157).
    if (found.error instanceof ApiProblem && found.error.code === "featured.slot_not_found") return <p role="alert">There's no player “{key}”.</p>;
    return <LoadError what="The player" error={found.error} onRetry={() => void found.refetch()} />;
  }
  if (!found.data) return <p role="status">Reading the player…</p>;
  return (
    <section className="frame-long">
      <h1>{found.data.label}</h1>
      {found.data.items.length === 0 ? (
        <p>Nothing is live in it now.</p>
      ) : (
        <ol aria-label={`Live in the ${found.data.label}`}>
          {found.data.items.map((each) => (
            <li key={each.id}>
              {each.ref ? `${each.ref.title}: ${each.ref.line}` : each.link ? `${each.link.title} (youtu.be/${each.link.video_id})` : ""}
              {each.ref?.type === "media.video" ? <VideoItem id={each.ref.id} /> : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

const site = defineSite({
  routes: {
    public: [{ path: "/featured.html", lazy: () => Promise.resolve({ default: Featured }) }],
    member: [],
  },
});

void mountApp({ modules: [], site });
