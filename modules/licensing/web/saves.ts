// What the module's forms with a Save share, now a save and a leave can overlap: one
// save at a time, and a save's own move (a new beat to its address, a dialog closing)
// kept from taking the place of where the person is going (CodeRabbit on #327).
import { useCallback, useEffect, useLayoutEffect, useRef } from "react";

import type { UnsavedGuard } from "@/kernel";

/**
 * Runs one save at a time: the next starts once the one before is answered, so it sends
 * only what that one didn't. One that waited on a save that failed fails the same way, so
 * a refusal ("someone saved this since") is read before anything is sent over it.
 */
export function useTurns(): <T>(save: () => Promise<T>) => Promise<T> {
  const last = useRef<Promise<unknown> | null>(null);
  return useCallback((save) => {
    const mine = last.current ? last.current.then(save) : save();
    last.current = mine;
    const done = () => {
      if (last.current === mine) last.current = null;
    };
    mine.then(done, done);
    return mine;
  }, []);
}

/**
 * `guard`, knowing whether a save may still move the person: `free` says no once they've
 * left, and while they're asked about leaving.
 */
export function useOwnMove(guard: UnsavedGuard): { guard: UnsavedGuard; free: () => boolean } {
  const gone = useRef(false);
  const asking = useRef(guard.asking);
  useLayoutEffect(() => {
    asking.current = guard.asking;
  }, [guard.asking]);
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
    };
  }, []);
  return {
    guard: {
      ...guard,
      leave: () => {
        // The page may stand a moment longer, while the next one loads.
        gone.current = true;
        guard.leave();
      },
      stay: () => {
        asking.current = false;
        guard.stay();
      },
    },
    free: () => !gone.current && !asking.current,
  };
}
