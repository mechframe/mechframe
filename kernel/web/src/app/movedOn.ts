/**
 * An address the app has no page for, reached by a link inside the app, asks the
 * site once whether it moved (hook 17, decision 0154): only the server knows the old
 * addresses staff wrote down. A page opened from outside was answered by the server
 * already, so it isn't asked again. The answer isn't read, only whether it's a move,
 * and the page stands as it is meanwhile, with any song still playing.
 */
import { useEffect } from "react";
import { NavigationType, useLocation, useNavigationType } from "react-router";

/** Leaves for `href`, in place of this one in the browser's history. */
export const browser = {
  leave(href: string): void {
    window.location.replace(href);
  },
};

export function useMovedOn(): void {
  const { pathname, search, hash } = useLocation();
  const how = useNavigationType();
  useEffect(() => {
    if (how === NavigationType.Pop || pathname === "/admin" || pathname.startsWith("/admin/")) return;
    let here = true;
    // Without a last slash, which the server takes off with a move of its own.
    const path = pathname.replace(/\/+$/, "") || "/";
    const asked = new Request(new URL(`${path}${search}`, window.location.origin), { method: "HEAD", redirect: "manual" });
    fetch(asked).then(
      (answer) => {
        if (here && answer.type === "opaqueredirect") browser.leave(`${pathname}${search}${hash}`);
      },
      () => undefined, // offline, or the site is down: it's a page not found all the same
    );
    return () => {
      here = false;
    };
  }, [how, pathname, search, hash]);
}
