// An episode's player (`dev plans/contracts/episodes.md` §2): embeds' own, its
// facade waiting for a press on every page, whatever the visitor allowed
// before, with the episode's picture behind it. Nothing is asked of YouTube
// until Play.
import { Embed } from "@/modules/embeds/public";

import type { LiveEpisode } from "../api";

export type EpisodePlayerProps = { episode: Pick<LiveEpisode, "title" | "video" | "picture"> };

export function EpisodePlayer({ episode }: EpisodePlayerProps) {
  return <Embed link={episode.video.url} words={episode.title} facade="always" {...(episode.picture ? { poster: episode.picture.url } : {})} />;
}
