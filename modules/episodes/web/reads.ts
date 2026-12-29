// episodes' public reads as hooks (`dev plans/contracts/episodes.md` §2): the
// published episodes a page at a time, all of them or those about one thing,
// and one episode. The module's pages read through these, and so does a site's
// own page or a module that lists episodes in `requires` (`public.ts`).
import { useInfiniteQuery } from "@tanstack/react-query";

import { PUBLIC_LIST, PUBLIC_ONE, api, useApiQuery } from "./api";

export type UseEpisodes = {
  /** The thing they're about, as item references name it: a dish's, for its own page. */
  about?: { type: string; id: string };
  /** Episodes a page, 1 to 60; the server's 24 when left out. */
  limit?: number;
};

/** The published episodes, newest date first, a page at a time; asks nothing while `about`'s id is empty. */
export function useEpisodes({ about, limit }: UseEpisodes = {}) {
  const query = {
    ...(about ? { about_type: about.type, about_id: about.id } : {}),
    ...(limit === undefined ? {} : { limit }),
  };
  return useInfiniteQuery({
    queryKey: ["get", PUBLIC_LIST, { params: { query } }, "pages"],
    enabled: about?.id !== "",
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PUBLIC_LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the episodes.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

/** The published episode at `slug`; any other slug is an ApiProblem, 404 `episodes.episode_not_found`. */
export function useEpisode(slug: string) {
  return useApiQuery("get", PUBLIC_ONE, { params: { path: { slug } } }, { enabled: slug !== "" });
}
