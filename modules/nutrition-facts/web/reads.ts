// The live panels as a hook (`dev plans/contracts/nutrition-facts.md` §2), for
// a site's own page or a module that lists `nutrition-facts` in `requires`
// (`public.ts`).
import { PUBLIC_LIST, useApiQuery } from "./api";

/** The things one read may ask for. */
export const MAX_ASKED = 20;

/**
 * The live panels for some things of one type, in the order asked: a dish's
 * page asks once for all its versions, `useNutrition("dishes.version", ids)`.
 * One with no live panel isn't in the answer. Asks nothing for no ids, and for
 * the first 20 of more.
 */
export function useNutrition(type: string, ids: readonly string[]) {
  const asked = ids.slice(0, MAX_ASKED);
  return useApiQuery("get", PUBLIC_LIST, { params: { query: { type, ids: asked } } }, { enabled: asked.length > 0 });
}
