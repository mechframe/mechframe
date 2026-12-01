// What a site's own pages read of media's videos (the video contract §2 D and
// §8, 5): featured gives a video as an item, and the page asks media for what
// plays (`GET /api/media/videos?ids=`), as it asks discography for a track.
import { useApiQuery, type PublicVideo } from "../api";

/**
 * The videos among `ids` that are in the library, in the order asked; an id that isn't is left out.
 * At most the first 50 distinct ids are read, the public read's own limit (the video contract's §2 D):
 * a page plays a handful, so a longer list is a mistake, not a page to fetch in parts.
 */
export function useVideos(ids: readonly string[]) {
  const asked = [...new Set(ids)].slice(0, 50);
  const found = useApiQuery(
    "get",
    "/api/media/videos",
    { params: { query: { ids: asked.join(",") } } },
    { enabled: asked.length > 0 },
  );
  const videos: PublicVideo[] = asked.length ? (found.data?.items ?? []) : [];
  return { ...found, videos };
}
