/**
 * A landing's token (K4 contract §2): a link from a mail opens the page with
 * `#token=`. A browser keeps what follows a `#` to itself, so the token isn't
 * in the request, nor in the `Referer` of the page's own scripts, and no
 * server, host or log on the way holds it (decision 0147). `?token=` is read
 * too: an account's links were mailed so before, and work for up to 7 days,
 * and an unsubscribe link still is.
 *
 * It's read once and taken out of the address bar before the page is painted,
 * so it stays out of the history, a bookmark and a shared screenshot. The
 * page acts on it only when the person presses its button, never on load,
 * since mail scanners open links.
 */
import { createElement, useLayoutEffect, useState, type ComponentType } from "react";
import { useLocation, useNavigate } from "react-router";

/** What a landing is given: its link's token, "" when the link has none, and which opening of the page this is. */
export type FromMail = { token: string; opening: number };

const params = (part: string) => new URLSearchParams(part.slice(1));

/** `search` or `hash` without its token, and as it was when it has none. */
function without(part: string): string {
  const rest = params(part);
  if (!rest.has("token")) return part;
  rest.delete("token");
  const left = rest.toString();
  return left && part.charAt(0) + left;
}

/**
 * `Page` with its link's token. A link that differs from the page's address
 * only after its `#` loads nothing when it's opened in the same tab, so each
 * token that arrives draws the page from the start, as a load would.
 */
export function fromMail(Page: ComponentType<FromMail>): ComponentType {
  return function Landed() {
    const { pathname, search, hash } = useLocation();
    const navigate = useNavigate();
    const carried = params(hash).get("token") ?? params(search).get("token");
    const [link, setLink] = useState({ token: carried ?? "", opening: 0, arriving: carried !== null });
    if (link.arriving !== (carried !== null)) {
      setLink(carried === null ? { ...link, arriving: false } : { token: carried, opening: link.opening + 1, arriving: true });
    }
    useLayoutEffect(() => {
      if (carried === null) return;
      void navigate({ pathname, search: without(search), hash: without(hash) }, { replace: true });
    }, [carried, pathname, search, hash, navigate]);
    return createElement(Page, { key: link.opening, token: link.token, opening: link.opening });
  };
}
