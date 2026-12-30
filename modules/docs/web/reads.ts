// docs' public reads as hooks (`dev plans/contracts/docs.md` §2): the side menu,
// a guide, and what a search of the guides finds. The module's pages read through
// these, and so does a site's own page (`public.ts`).
import { useEffect, useState } from "react";

import { CONTENT_TYPE, MENU, PAGE, SEARCH, useApiQuery, useKernelQuery, type GuideLink, type MenuSection } from "./api";

/** A guide changes when the site is deployed, so one read stays good for a while. */
const FRESH_MS = 5 * 60_000;
/** How long the typing rests before the site is asked. */
export const REST_MS = 250;
/** Site search reads whole words, so fewer letters than this find nothing. */
const FEWEST = 3;
/** The most guides the site gives at once. */
const MOST = 50;

/** The side menu: no sections while the site has no guides. */
export function useDocsMenu() {
  return useApiQuery("get", MENU, undefined, { staleTime: FRESH_MS });
}

/** The guide at `path`, such as /docs/install; its own `path` says if it moved. Any other is an ApiProblem, 404 `docs.page_not_found`. */
export function useGuide(path: string) {
  return useApiQuery("get", PAGE, { params: { query: { path } } }, { staleTime: FRESH_MS });
}

export type Found = GuideLink & { snippet: string };

export type GuideSearch = {
  found: Found[];
  searching: boolean;
  /** The site didn't answer, so `found` is by name alone. */
  failed: boolean;
  /** More guides say it than the site gives at once: another word finds fewer. */
  more: boolean;
};

/** `words` once it has rested for `REST_MS`. */
function useRested(words: string): string {
  const [rested, setRested] = useState(words);
  useEffect(() => {
    const timer = setTimeout(() => {
      setRested(words);
    }, REST_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [words]);
  return rested;
}

/** Every guide the menu names, in its order. */
export function guidesOf(sections: readonly MenuSection[]): GuideLink[] {
  return sections.flatMap((section) => section.pages.flatMap((page) => [page, ...page.pages]));
}

/**
 * What `words` finds: the guides whose name in the menu holds them, at once,
 * then those site search finds by what they say. A search the site won't answer
 * (too many in a minute, say) leaves the names, and says it `failed`.
 */
export function useGuideSearch(words: string, sections: readonly MenuSection[]): GuideSearch {
  const q = words.trim();
  const rested = useRested(q);
  const asks = rested.length >= FEWEST;
  const { data, isError, isFetching } = useKernelQuery(
    "get",
    SEARCH,
    { params: { query: { q: rested, type: CONTENT_TYPE, limit: MOST } } },
    { enabled: asks, retry: false, staleTime: FRESH_MS },
  );
  const answered = asks && rested === q;
  const said = answered ? (data?.items ?? []) : [];
  const snippets = new Map(said.map((hit) => [hit.path, hit.snippet]));
  const named = q ? guidesOf(sections).filter((guide) => guide.title.toLowerCase().includes(q.toLowerCase())) : [];
  const names = new Set(named.map((guide) => guide.path));
  return {
    found: [
      ...named.map(({ title, path }) => ({ title, path, snippet: snippets.get(path) ?? "" })),
      ...said.filter((hit) => !names.has(hit.path)).map(({ title, path, snippet }) => ({ title, path, snippet })),
    ],
    searching: q.length >= FEWEST && (rested !== q || isFetching),
    failed: answered && isError,
    more: answered && Boolean(data?.next_cursor),
  };
}
