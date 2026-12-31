/**
 * `SiteTools` (decision 0160): the tools staff use on the site's own pages, the
 * parts of `site.tools` the person may see. The site frame draws it on every
 * public and member page, whatever header and footer the site gives, and
 * nothing is loaded for anyone else. It's put at the end of the body, out of the
 * site's own layout and its styles for what's in a page. `snag-list` fills it
 * with its flag. A part that fails is left out, and the page stays as it was.
 */
import { Suspense } from "react";
import { createPortal } from "react-dom";

import { lazyPart } from "../app/lazy";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { useSlot } from "./slots";

export function SiteTools() {
  const entries = useSlot("site.tools");
  if (entries.length === 0) return null;
  return createPortal(
    entries.map((entry) => {
      const Part = lazyPart(entry.lazy);
      return (
        // Nothing in its place when it fails: whoever looks at the page has the page.
        <ErrorBoundary key={entry.key} where={`${entry.module}'s part of site.tools`} fallback={() => null}>
          <Suspense fallback={null}>
            <Part />
          </Suspense>
        </ErrorBoundary>
      );
    }),
    document.body,
  );
}
