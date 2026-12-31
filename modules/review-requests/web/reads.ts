// What the Review requests page reads, page after page, and the one way it says
// how a press went.
import { useInfiniteQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { useState } from "react";

import { failureWords, useToast } from "@/kernel";

import { OVERVIEW, REQUESTS, STOPPED, api, type RequestPage, type StoppedPage } from "./api";

const LISTS = ["review-requests", "lists"] as const;

function usePages<P extends { next_cursor: string | null }>(name: string, read: (cursor: string | null) => Promise<P>) {
  return useInfiniteQuery<P, Error, InfiniteData<P>, readonly unknown[], string | null>({
    queryKey: [...LISTS, name],
    queryFn: ({ pageParam }) => read(pageParam),
    initialPageParam: null,
    getNextPageParam: (last) => last.next_cursor,
  });
}

export function useRequests(tab: "to-ask" | "asked") {
  return usePages<RequestPage>(tab, async (cursor) => {
    const { data } = await api.GET(REQUESTS, { params: { query: { tab, ...(cursor === null ? {} : { cursor }) } } });
    if (!data) throw new Error("The site answered without the customers.");
    return data;
  });
}

export function useStopped() {
  return usePages<StoppedPage>("stopped", async (cursor) => {
    const { data } = await api.GET(STOPPED, { params: { query: cursor === null ? {} : { cursor } } });
    if (!data) throw new Error("The site answered without the addresses.");
    return data;
  });
}

/** Reads the counts, the switch and every list again. */
export function useReadAgain(): () => Promise<void> {
  const queryClient = useQueryClient();
  return async () => {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", OVERVIEW] }), queryClient.invalidateQueries({ queryKey: LISTS })]);
  };
}

export type Act = {
  busy: boolean;
  /** Does it, reads the page again and says what `work` answers. False when it didn't go through. */
  act: (work: () => Promise<string>) => Promise<boolean>;
};

/** One press at a time, said in a note either way. */
export function useAct(): Act {
  const toast = useToast();
  const readAgain = useReadAgain();
  const [busy, setBusy] = useState(false);
  const act = async (work: () => Promise<string>) => {
    setBusy(true);
    try {
      const said = await work();
      await readAgain();
      toast({ tone: "success", text: said });
      return true;
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) || "That didn't go through. Try again." });
      // It may have changed under us: what's shown is what the site has.
      void readAgain();
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, act };
}
