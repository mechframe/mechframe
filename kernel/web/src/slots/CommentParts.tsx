/**
 * `CommentParts` (decision 0069): where a module's public page draws the
 * comments under one of its things, the parts of `content.comments`, each
 * given the thing's content type and id as item references name it (hook 11).
 * `comments` fills it with its section; blog's post page draws it. Neither
 * imports the other, so a site without `comments` draws nothing here, and a
 * part that fails leaves the page.
 */
import { Suspense, useCallback, useState } from "react";

import { lazyPart } from "../app/lazy";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { useSlot } from "./slots";

export type CommentProps = {
  /** The content type, `<module>.<entity>`: `blog.post`. */
  type: string;
  id: string;
};

export function CommentParts({ type, id }: CommentProps) {
  const entries = useSlot("content.comments");
  // Bumped by Try again, so the parts are made again, as SlotOutlet's are.
  const [, setTries] = useState(0);
  const again = useCallback(() => {
    setTries((tries) => tries + 1);
  }, []);
  if (entries.length === 0) return null;
  return (
    <>
      {entries.map((entry) => {
        const Part = lazyPart(entry.lazy);
        return (
          // Keyed by the thing too, so a part is made afresh for another thing.
          <ErrorBoundary key={`${entry.key}:${type}:${id}`} where={`${entry.module}'s part of content.comments`} onRetry={again}>
            <Suspense fallback={null}>
              <Part type={type} id={id} />
            </Suspense>
          </ErrorBoundary>
        );
      })}
    </>
  );
}
