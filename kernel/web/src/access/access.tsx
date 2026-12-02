/**
 * Entitlements (hook 9, decision 0052; `kernel.entitlements` on the server).
 *
 * A module that locks a thing (a paid file, a member-only video) asks whether
 * this person may open it, and draws the thing, or how to get in:
 *
 *     const { granted, offers, loading } = useAccess("downloads.file", file.id);
 *     if (loading) return <Skeleton />;
 *     if (!granted) return <JoinLinks offers={offers} />;  // [{ module, label, link }]
 *     return <a href={file.url}>Download</a>;
 *
 * `granted` is false while it loads and when the server can't be asked (or the session
 * can't be read), and it's asked again as the person who signs in or out: the last person's answer
 * never stands for the next. A visitor is never granted, and still gets the
 * offers, so a locked thing can say how to get it. It only decides what to
 * draw: the locked route checks again every time (SPEC 14.8, the server decides).
 */
import { useQuery } from "@tanstack/react-query";

import { ApiProblem, api } from "../api/client";
import type { components } from "../api/schema";
import { useSession } from "../session/session";

/** How to get in: "Join Gold", a path on the site, and the module that offers it. */
export type AccessOffer = components["schemas"]["OfferShown"];

export type Access = {
  /** Whether the person may open the thing now. */
  granted: boolean;
  /** How to get in, empty once granted. */
  offers: AccessOffer[];
  /** True until the session and the answer are both read. */
  loading: boolean;
};

const LOADING: Access = { granted: false, offers: [], loading: true };
const DENIED: Access = { granted: false, offers: [], loading: false };

/** Whether this person may open the thing `id` of `kind` (`<module id>.<name>`), and how to get in until they can. */
export function useAccess(kind: string, id: string): Access {
  const session = useSession();
  // Asked only once who's asking is known: a session that can't be read has no person to
  // key an answer under, and the cookie it can't read might still be a signed-in person's
  // (CodeRabbit on #200).
  const known = session.status === "signed-in" || session.status === "signed-out";
  // The person is in the key, so another person's answer is never this one's.
  const person = session.status === "signed-in" ? session.user.id : "visitor";
  const ask = known && kind !== "" && id !== "";
  const query = useQuery<components["schemas"]["Access"], ApiProblem>({
    queryKey: ["kernel", "access", person, kind, id],
    queryFn: async () => {
      const { data } = await api.GET("/api/kernel/access", { params: { query: { kind, id } } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    enabled: ask,
  });
  if (session.status === "loading") return LOADING;
  if (!ask || query.isError) return DENIED;
  if (query.data === undefined) return LOADING;
  return { granted: query.data.granted, offers: query.data.offers, loading: false };
}
