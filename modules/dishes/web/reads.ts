// dishes' reads as hooks (`dev plans/contracts/dishes.md` §2), for the pages a
// site draws itself: the published dishes in order, and one dish's page. Someone
// who edits or signs off dishes gets a draft there too, so whoever signs it off
// reads the real page first (`public.ts`, decision 0057).
import { useMemo } from "react";

import { holds, useSession, type ApiProblem } from "@/kernel";

import { EITHER, PREVIEW, PUBLIC_LIST, PUBLIC_ONE, useApiQuery, type DishPreview } from "./api";

/** The published dishes in the site's order; with `home`, those with a place on the home page. */
export function useDishes({ home = false }: { home?: boolean } = {}) {
  return useApiQuery("get", PUBLIC_LIST, home ? { params: { query: { home } } } : {});
}

export type DishRead = {
  /** The dish; `draft` is true when only the people who work on dishes can open it. */
  data: DishPreview | undefined;
  /** Why there's none: 404 `dishes.dish_not_found` for a draft and for no such dish alike. */
  error: ApiProblem | null;
  /** Whether it's still being read, a draft's second read included. */
  isPending: boolean;
  refetch: () => void;
};

/**
 * The dish at `slug`. The public read is asked first; when it finds none and the
 * person holds either of dishes' permissions, the preview is, so they see the
 * draft where it will be. Mark it: `noindex={dish.draft}` on `<Seo>`, and
 * `<DraftNote dish={dish} />` on the page.
 */
export function useDish(slug: string): DishRead {
  const session = useSession();
  const at = { params: { path: { slug } } };
  const live = useApiQuery("get", PUBLIC_ONE, at, { enabled: slug !== "" });
  const missing = live.error?.status === 404;
  const may = session.status === "signed-in" && holds(session.can, EITHER);
  const draft = useApiQuery("get", PREVIEW, at, { enabled: slug !== "" && missing && may });
  const published = missing ? undefined : live.data;
  // A read that only failed keeps the draft; one that says it's gone, or not theirs, puts it away.
  const refused = [401, 403, 404].includes(draft.error?.status ?? 0);
  const seen = missing && may && !refused ? draft.data : undefined;
  const data = useMemo<DishPreview | undefined>(() => (published ? { ...published, draft: false } : seen), [published, seen]);
  // Not yet known who's asking, or their draft is on its way: no "not found" flashes first.
  const waiting = missing && (session.status === "loading" || (may && draft.isPending));
  const error = data || waiting ? null : ((missing && may ? draft.error : null) ?? live.error);
  return {
    data,
    error,
    isPending: live.isPending || waiting,
    refetch: () => {
      void live.refetch();
      if (missing && may) void draft.refetch();
    },
  };
}
