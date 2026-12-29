// What a site's own pages (and other modules listing episodes in `requires`) may
// import from episodes' web, as `@/modules/episodes/public` (SPEC 7, decision
// 0057): the public reads, so a dish's page lists its episodes, the player that
// waits for Play, a card for a list, and their types.
export { EpisodeCard } from "./components/EpisodeCard";
export type { EpisodeCardProps } from "./components/EpisodeCard";
export { EpisodePlayer } from "./components/EpisodePlayer";
export type { EpisodePlayerProps } from "./components/EpisodePlayer";
export { useEpisode, useEpisodes } from "./reads";
export type { UseEpisodes } from "./reads";
export { EPISODES, dayWords, episodePath } from "./api";
export type { EpisodeList, LiveEpisode, Picture as EpisodePicture } from "./api";
