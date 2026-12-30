// mail-log's typed client (decision 0042): its paths from modules/mail-log/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components. And how the page
// says where an email stands, its steps and the week.
import { createApiClient, when, type Tone } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

export type Mail = components["schemas"]["MailView"];
export type Summary = components["schemas"]["MailSummary"];
export type Month = components["schemas"]["MailMonth"];
export type State = Mail["state"];

export const READ = "mail-log.mail.read";
export const RETRY = "mail-log.mail.retry";
export const LIST = "/api/mail-log/admin/mail";
export const SUMMARY = "/api/mail-log/admin/summary";

/** Each standing, in the filter's order: its pill, and what it means. */
export const STANDINGS: Readonly<Record<State, { tone: Tone; label: string; means: string }>> = {
  waiting: { tone: "info", label: "Waiting", means: "In the queue, or between two tries." },
  sent: { tone: "success", label: "Sent", means: "The mail server took it. That's all the site can know, unless it comes back." },
  delivered: { tone: "success", label: "Delivered", means: "The person's own mail server took it. Only some mail providers say so." },
  bounced: { tone: "danger", label: "Bounced", means: "It was taken, then came back: nobody read it." },
  complained: { tone: "warning", label: "Marked as spam", means: "The person got it and reported it." },
  failed: { tone: "danger", label: "Failed", means: "The mail server refused it, or every try ran out." },
  skipped: { tone: "neutral", label: "Not sent on purpose", means: "The site chose to send nothing, and says why." },
  unset: { tone: "warning", label: "Mail isn't set up", means: "It went nowhere: this site has no mail variables." },
};
export const STATES = Object.keys(STANDINGS) as State[];

export const isState = (value: string | null): value is State => value !== null && Object.hasOwn(STANDINGS, value);

const time = (at: Date): string => at.toLocaleTimeString("en-US", { timeStyle: "short" });

/** A step's moment, after the one before it: "at 8:47 PM", or with its date on another day. */
export function moment(iso: string, before: string): string {
  const [at, then] = [new Date(iso), new Date(before)];
  return at.toDateString() === then.toDateString() ? `at ${time(at)}` : `on ${when(iso)}`;
}

const onTry = (tries: number): string => (tries > 1 ? `, on try ${String(tries)}` : "");

/** What became of an email, a sentence a step, in the order it happened. */
export function steps(mail: Mail): string[] {
  const { asked_at: asked, ended_at: ended, outcome_at: outcome, tries, why } = mail;
  const said = [`Asked for on ${when(asked)}.`];
  const at = ended === null ? "" : ` ${moment(ended, asked)}`;
  const later = outcome === null ? "" : ` ${moment(outcome, ended ?? asked)}`;
  const reason = why === null ? "" : ` ${why}`;
  switch (mail.state) {
    case "waiting":
      if (tries === 0) return [...said, "It's in the queue, and goes in a moment."];
      return [
        ...said,
        `Tried ${tries === 1 ? "once" : `${String(tries)} times`}, and it didn't go.${mail.next_at === null ? "" : ` The next try is ${moment(mail.next_at, asked)}.`}`,
      ];
    case "skipped":
      return [...said, `The site chose not to send it.${reason}`];
    case "unset":
      return [...said, `It went nowhere${at}: the site had no mail set up.`];
    case "failed":
      if (outcome === null) said.push(`It failed${at}${onTry(tries)}.${reason}`);
      else said.push(`The mail server took it${at}${onTry(tries)}.`, `It failed${later}.${reason}`);
      if (mail.again === "run_out") said.push("The code or link in it has run out, so it can't be sent again. They can ask for a new one.");
      if (mail.again === "gone") said.push("What it said isn't kept any more, so it can't be sent again.");
      return said;
    case "sent":
    case "delivered":
    case "bounced":
    case "complained":
      said.push(`The mail server took it${at}${onTry(tries)}.`);
      if (mail.state === "delivered") said.push(`Their own mail server took it${later}.`);
      if (mail.state === "bounced") said.push(`It came back${later}.`);
      if (mail.state === "complained") said.push(`They marked it as spam${later}.`);
      return said;
  }
}

/** How often the list is read again while an email on it is about to go, and at the longest. */
const SOON_MS = 5_000;
const LATER_MS = 60_000;

/** In how long to read the list again, so a page left open doesn't say Waiting for ever:
 *  in seconds while one is about to go, just after the soonest next try, or not at all. */
export function readAgainIn(mails: readonly Mail[], now: number): number | false {
  const tries = mails.filter((mail) => mail.state === "waiting").map((mail) => (mail.next_at === null ? 0 : Date.parse(mail.next_at)));
  if (tries.length === 0) return false;
  return Math.min(Math.max(Math.min(...tries) - now + 2_000, SOON_MS), LATER_MS);
}

export const count = (n: number): string => n.toLocaleString("en-US");
const emails = (n: number): string => (n === 1 ? "1 email" : `${count(n)} emails`);

/** "212 sent, 3 not delivered, 5 not sent on purpose": the week in one line. */
export function weekWords({ week }: Summary): string {
  const parts = [`${count(week.sent)} sent`, `${count(week.not_delivered)} not delivered`, `${count(week.skipped)} not sent on purpose`];
  if (week.stopped > 0) parts.push(`${count(week.stopped)} stopped with no mail set up`);
  return parts.join(", ");
}

/** What's beside the week's line: what's still to go, and the newsletters it leaves out. */
export function asideWords({ waiting, week }: Summary): string {
  const said = [];
  if (waiting > 0) said.push(`${waiting === 1 ? "1 is" : `${count(waiting)} are`} waiting to go now.`);
  if (week.newsletters > 0) said.push(`Newsletters aren't counted here: ${emails(week.newsletters)} of theirs.`);
  return said.join(" ");
}

/** What a site with no mail set up has lost this week. */
export function stoppedWords({ week }: Summary): string {
  const lost = week.stopped === 0 ? "Nothing it's asked to send will go." : `${emails(week.stopped)} went nowhere in the last 7 days, with any code or link in them.`;
  return `${lost} Set the mail variables on the host, then deploy.`;
}

/** "December 2026", from "2026-12". */
export function monthWords(month: string): string {
  return new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
}
