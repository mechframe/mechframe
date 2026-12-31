// galleries' public reads as hooks (`dev plans/contracts/galleries.md` §2): the
// published albums a page at a time, one album with its first photos, and the
// rest of its photos as they're asked for. The module's pages read through
// these, and so does a site's own page (`public.ts`).
import { useInfiniteQuery } from "@tanstack/react-query";

import { PUBLIC_LIST, PUBLIC_ONE, PUBLIC_PHOTOS, api, useApiQuery, type GalleryPhoto, type LiveAlbumPage } from "./api";

export type UseAlbums = {
  /** Albums a page, 1 to 60; the server's 24 when left out. */
  limit?: number;
};

/** The published albums, newest day first, a page at a time. */
export function useAlbums({ limit }: UseAlbums = {}) {
  const query = limit === undefined ? {} : { limit };
  return useInfiniteQuery({
    queryKey: ["get", PUBLIC_LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PUBLIC_LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the albums.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

/** The published album at `slug`, with its first 60 photos; any other slug is an ApiProblem, 404 `galleries.album_not_found`. */
export function useAlbum(slug: string) {
  return useApiQuery("get", PUBLIC_ONE, { params: { path: { slug } } }, { enabled: slug !== "" });
}

export type AlbumPhotosRead = {
  /** The photos read so far, in order. */
  photos: GalleryPhoto[];
  hasMore: boolean;
  loading: boolean;
  /** Why the next photos didn't come, or null. */
  error: Error | null;
  /** Asks for the next ones. */
  more: () => void;
};

/** An album's photos: the first ones it came with, then a page of 100 each time `more` is called. */
export function useAlbumPhotos({ slug, photos: first }: Pick<LiveAlbumPage, "slug" | "photos">): AlbumPhotosRead {
  const rest = useInfiniteQuery({
    queryKey: ["get", PUBLIC_PHOTOS, { params: { path: { slug } } }, "after", first.next_cursor],
    // Asked for by `more` alone: the album has its first photos in it.
    enabled: false,
    initialPageParam: first.next_cursor,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PUBLIC_PHOTOS, { params: { path: { slug }, query: { limit: 100, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the photos.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  // Each once, though the album changed between two reads.
  const photos = [...new Map([...first.items, ...(rest.data?.pages.flatMap((page) => page.items) ?? [])].map((photo) => [photo.id, photo])).values()];
  return {
    photos,
    hasMore: rest.data ? rest.hasNextPage : first.next_cursor !== null,
    loading: rest.isFetching,
    error: rest.error,
    more: () => {
      // Two asks at once are one: the second joins the first and doesn't start it over.
      void rest.fetchNextPage({ cancelRefetch: false });
    },
  };
}
