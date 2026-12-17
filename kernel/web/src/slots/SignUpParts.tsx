/**
 * `SignUpParts` (decision 0104): where Create an account offers the site's news,
 * the parts of `auth.sign_up`, under the password. campaigns fills it with "Send
 * me news and releases" while its sign-ups are open, so the kernel names no
 * module, a site without campaigns draws nothing here, and a part that fails
 * leaves the form.
 */
import { Suspense } from "react";

import { lazyPart } from "../app/lazy";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { useSlot } from "./slots";
import type { SignUpPartProps } from "./types";

export function SignUpParts({ news, onNews }: SignUpPartProps) {
  return useSlot("auth.sign_up").map((entry) => {
    const Part = lazyPart(entry.lazy);
    return (
      // Left out if it fails: an account needs nothing from it.
      <ErrorBoundary key={entry.key} where={`${entry.module}'s part of auth.sign_up`} fallback={() => null}>
        <Suspense fallback={null}>
          <Part news={news} onNews={onNews} />
        </Suspense>
      </ErrorBoundary>
    );
  });
}
