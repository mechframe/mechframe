// review-requests' typed client (decision 0042): its paths from
// modules/review-requests/openapi.json, made into schema.ts by `npm run api:types`,
// and the words its answers are said in. No fetch() in components.
import { ApiProblem, createApiClient } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type Overview = components["schemas"]["ReviewOverview"];
export type Request = components["schemas"]["ReviewRequestItem"];
export type RequestPage = components["schemas"]["ReviewRequestList"];
export type Stopped = components["schemas"]["StoppedAddress"];
export type StoppedPage = components["schemas"]["StoppedList"];
export type StopLink = components["schemas"]["StopLink"];
export type Missing = Overview["missing"][number];

export const PAGE = "/admin/review-requests";
export const OVERVIEW = "/api/review-requests/admin/overview";
export const REQUESTS = "/api/review-requests/admin/requests";
export const STOPPED = "/api/review-requests/admin/stopped";
export const STOP = "/api/review-requests/stop";
export const MANAGE = "review-requests.request.manage";
export const SWITCH = "review-requests.sending.switch";

export const MAX_NAME = 100;
export const MAX_EMAIL = 254;
export const MAX_ABOUT = 120;

/** A day the server wrote, 2027-03-04, as people read it: "March 4, 2027". */
export function dayWords(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}

/** The day of a moment, where the reader is. */
export function dayOf(at: string): string {
  return new Date(at).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}

/** Today where the person is, as a day field holds it. */
export function today(now: Date = new Date()): string {
  const two = (value: number) => String(value).padStart(2, "0");
  return `${String(now.getFullYear())}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

export function customers(count: number): string {
  return count === 1 ? "1 customer" : `${count.toLocaleString("en-US")} customers`;
}

export function days(count: number): string {
  return count === 1 ? "1 day" : `${String(count)} days`;
}

/** When the email goes, and whether a reminder follows. */
export function planWords({ wait_days, remind, remind_days }: Pick<Overview, "wait_days" | "remind" | "remind_days">): string {
  const first = wait_days === 0 ? "Each customer gets one email the day after you add them" : `Each customer gets one email ${days(wait_days)} after the work was done`;
  return remind ? `${first}, and one reminder ${days(remind_days)} later.` : `${first}. No reminder.`;
}

export const WHY_WORDS: Record<Stopped["why"], string> = {
  asked: "They asked",
  staff: "Added by staff",
  bounced: "Mail to them bounces",
  complained: "Marked one as spam",
};

/** A module's id as words: "gift-cards" is "Gift cards". */
export function moduleWords(id: string): string {
  return id.replaceAll("-", " ").replace(/^./, (first) => first.toUpperCase());
}

/** What the server said of one field, from its own check or from the body's. */
export function fieldError(problem: unknown, field: string): string | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  return (problem.errors[field] ?? problem.errors[`body.${field}`])?.[0];
}

/** The 24 hours a day's emails can start at, kept in UTC and said, and put in order, where the reader is. */
export function hours(now: Date = new Date()): { utc: number; label: string }[] {
  return Array.from({ length: 24 }, (_, utc) => {
    const at = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), utc));
    return { utc, local: at.getHours() * 60 + at.getMinutes(), label: at.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) };
  })
    .sort((a, b) => a.local - b.local)
    .map(({ utc, label }) => ({ utc, label }));
}
