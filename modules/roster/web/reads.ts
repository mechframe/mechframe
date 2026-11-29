// roster's public reads as hooks (`dev plans/contracts/roster.md` §2): the shown
// members, one member's page, the disciplines with a shown member, and the
// Collective page's words. roster's pages read through these, and so does a
// site's own Collective view or homepage ring (`public.ts`, decision 0057).
import { PAGE, PUBLIC_DISCIPLINES, PUBLIC_LIST, PUBLIC_ONE, useApiQuery } from "./api";

/** The shown members in staff's order, of one discipline when it's named. */
export function useMembers({ discipline = "" }: { discipline?: string } = {}) {
  return useApiQuery("get", PUBLIC_LIST, discipline ? { params: { query: { discipline } } } : {});
}

/** The shown member at `slug`, or the move an old slug left; any other is 404 `roster.profile_not_found`. */
export function useMember(slug: string) {
  return useApiQuery("get", PUBLIC_ONE, { params: { path: { slug } } }, { enabled: slug !== "" });
}

/** The disciplines with a shown member, in the order staff set. */
export function useDisciplines() {
  return useApiQuery("get", PUBLIC_DISCIPLINES);
}

/** The Collective page's title and lead, and where "Book {name}" goes. */
export function useCollectivePage() {
  return useApiQuery("get", PAGE);
}
