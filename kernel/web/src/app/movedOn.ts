/**
 * An address the app has no page for, reached by a link inside the app, asks the
 * site once whether it moved (hook 17, decision 0154): only the server knows the old
 * addresses staff wrote down. Or whether it's a file, such as a feed a module makes
 * (hook 19, decision 0161), which the browser opens itself. A page opened from outside
 * was answered by the server already, so it isn't asked again. The answer isn't read,
 * only which of these it is, and the page stands as it is meanwhile, with any song
 * still playing.
 */
import { useEffect } from "react";
import { NavigationType, useLocation, useNavigationType } from "react-router";

/** A file rather than a page: a page is the app's own shell, whatever its address. */
const isFile = (answer: Response): boolean => {
  const type = answer.headers.get("content-type");
  return answer.ok && type !== null && !type.startsWith("text/html");
};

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
        if (here && (answer.type === "opaqueredirect" || isFile(answer))) browser.leave(`${pathname}${search}${hash}`);
      },
      () => undefined, // offline, or the site is down: it's a page not found all the same
    );
    return () => {
      here = false;
    };
  }, [how, pathname, search, hash]);
}
