// licensing's public reads, its checkout and its licenses as hooks
// (`dev plans/contracts/licensing.md` §2): the store's own pages draw from these,
// and so does a site that draws its store itself, or a module that lists
// licensing in `requires` (`public.ts`, decision 0057).
import { keepPreviousData, useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import type { ApiProblem } from "@/kernel";

import { api, browser, useApiMutation, useApiQuery } from "./api";
import {
  AGREEMENT,
  ASK,
  CHECK,
  CHECKOUT,
  CHECKOUT_END,
  FILE_LINK,
  KEY,
  KEY_LINK,
  MINE,
  NOTHING,
  PUBLIC_FILTERS,
  PUBLIC_WORK,
  PUBLIC_WORKS,
  TEMPOS,
  type Finding,
} from "./store";

/** The beats for sale, newest first, 24 a page, by what they're found by. */
export function useBeats(finding: Finding = NOTHING) {
  const tempo = TEMPOS.find((each) => each.value === finding.tempo);
  const query = {
    ...(finding.genre ? { genre: finding.genre } : {}),
    ...(finding.mood ? { mood: finding.mood } : {}),
    ...(finding.key ? { key: finding.key } : {}),
    ...(tempo?.min ? { bpm_min: tempo.min } : {}),
    ...(tempo?.max ? { bpm_max: tempo.max } : {}),
  };
  return useInfiniteQuery({
    queryKey: ["get", PUBLIC_WORKS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PUBLIC_WORKS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the beats.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
    // Another filter keeps the list drawn until its own beats answer.
    placeholderData: keepPreviousData,
  });
}

/** The genres, moods, keys and tempos some beat for sale has. */
export function useBeatFilters() {
  return useApiQuery("get", PUBLIC_FILTERS);
}

/** The beat for sale at `slug`; any other slug is an ApiProblem, 404 `licensing.work_not_found`. */
export function useBeat(slug: string) {
  return useApiQuery("get", PUBLIC_WORK, { params: { path: { slug } } }, { enabled: slug !== "" });
}

/**
 * The agreement as this buyer would be sold it: `mutate({ params: { path: { slug } },
 * body: { tier, legal_name, artist_name } })` answers its words, the price they were
 * written with, and their hash, which the checkout sends back. 409 `licensing.unavailable` for a license that can't be
 * bought now; 422 names a field the agreement can't print.
 */
export function useAgreement() {
  return useApiMutation("post", AGREEMENT);
}

/**
 * Stripe's page for a license with its agreement accepted. `leaving` stays true from
 * its answer until the browser has left, so nobody pays twice; a page the browser
 * brings back as it was (Back) can be used again. 409 `licensing.terms_changed` when
 * the agreement isn't the one read, 409 `licensing.unavailable`, 503 `licensing.busy`
 * while someone else checks out, 503 `payments.closed` while nothing is sold.
 */
export function useBeatCheckout() {
  const [leaving, setLeaving] = useState(false);
  const queryClient = useQueryClient();
  useEffect(() => {
    const back = (event: PageTransitionEvent) => {
      if (event.persisted) setLeaving(false);
    };
    window.addEventListener("pageshow", back);
    return () => {
      window.removeEventListener("pageshow", back);
    };
  }, []);
  const checkout = useApiMutation("post", CHECKOUT, {
    onSuccess: ({ url }) => {
      setLeaving(true);
      browser.go(url);
    },
    onError: () => {
      void queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_WORK] });
    },
  });
  return { ...checkout, leaving };
}

/**
 * For a beat's page. Back from Stripe's page by its Back link (`?back=<key>`): that
 * checkout ended, so an exclusive it held is free again, `back` taken out of the
 * address and the beat read again. True once they're back. The site answers the same
 * whether the checkout ended or not (paid in another tab, Stripe out of reach), so a
 * page says no more than that nothing was charged if they didn't pay.
 */
export function useBackFromBeatCheckout(): boolean {
  const [params, setParams] = useSearchParams();
  const back = params.get("back");
  const [came, setCame] = useState(false);
  const queryClient = useQueryClient();
  const ending = useRef<string | null>(null);
  // The address as it is now, for when the end comes back.
  const latestRef = useRef({ params, setParams });
  useEffect(() => {
    latestRef.current = { params, setParams };
  });
  // Whether the page is still drawn, kept apart from the address that changes each render.
  const hereRef = useRef(false);
  useEffect(() => {
    hereRef.current = true;
    return () => {
      hereRef.current = false;
    };
  }, []);
  useEffect(() => {
    if (back === null || ending.current === back) return;
    ending.current = back;
    void (async () => {
      try {
        await api.POST(CHECKOUT_END, { body: { key: back } });
      } catch {
        // Not a key, or the site couldn't be reached: the hold runs out by itself.
      }
      await queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_WORK] });
      if (!hereRef.current) return;
      setCame(true);
      const now = latestRef.current;
      if (now.params.get("back") !== back) return; // the buyer has moved on
      const next = new URLSearchParams(now.params);
      next.delete("back");
      now.setParams(next, { replace: true, preventScrollReset: true });
    })();
  }, [back, queryClient]);
  return came;
}

/** Asks for a license for a film, a show, an ad or a game. 202 whether it's passed or held as spam, so a bot learns nothing. */
export function useAskForLicense() {
  return useApiMutation("post", ASK);
}

/** What anyone may know of a license, by its number; 404 `licensing.license_not_found` for one that isn't real. */
export function useLicenseCheck(number: string) {
  return useApiQuery("get", CHECK, { params: { path: { number: number.trim().toUpperCase() } } }, { enabled: number.trim() !== "", retry: false });
}

/** The signed-in account's licenses, newest first, a page at a time. */
export function useMyLicenses() {
  return useInfiniteQuery({
    queryKey: ["get", MINE, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(MINE, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw new Error("The site answered without your licenses.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
}

/** A link of 5 minutes to one of a license's files: `mutate({ params: { path: { license_id, format } } })`. */
export function useLicenseLink() {
  return useApiMutation("post", FILE_LINK);
}

/** The license a mailed key opens; 404 `licensing.key_not_found` for any other. */
export function useLicenseKey(key: string) {
  return useApiQuery("get", KEY, { params: { path: { key } } }, { enabled: key !== "", retry: false });
}

/** The same link for whoever holds the mailed key; 410 `licensing.revoked` once it's refunded or ended. */
export function useLicenseKeyLink() {
  return useApiMutation("post", KEY_LINK);
}

/** A 422's field errors (`body.legal_name`) by the form's names; one that isn't a field here is left out. */
export function fieldErrors<Name extends string>(problem: ApiProblem, names: readonly Name[]): Partial<Record<Name, string[]>> {
  const found: Partial<Record<Name, string[]>> = {};
  for (const [path, said] of Object.entries(problem.errors)) {
    const name = path.replace(/^body\./, "");
    if ((names as readonly string[]).includes(name)) found[name as Name] = said;
  }
  return found;
}
