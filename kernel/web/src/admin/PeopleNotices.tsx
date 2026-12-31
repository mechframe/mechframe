/**
 * The two notices at the top of People and of Invites
 * (`GET /api/auth/admin/unfinished`, `auth.user.manage`), each there only while
 * it's about someone:
 *
 * - the staff without a second factor, whom the admin turns away. "Send a
 *   reminder" opens a dialog that names who'd be emailed, and only the button
 *   in it sends (`POST /api/auth/admin/unfinished/remind`). A person gets one a
 *   day, so those reminded in the last day are left out, and with no one left
 *   to remind the notice says so and has no button.
 * - the people who never confirmed their email. "See who" lists them alone
 *   (`/admin/people?show=unconfirmed`, `./People`).
 *
 * The words hold on any site: which staff roles there are, and what's open to
 * a member, is the site's own. Staff accounts are never removed for not being
 * confirmed, so the second notice says it of a member's.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type RefObject } from "react";

import { ApiProblem, api, useApiQuery } from "../api/client";
import type { components } from "../api/schema";
import { refusedQuietly } from "../auth/StepUp";
import { said } from "../auth/words";
import { Attention } from "../ui/Attention";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Dialog";
import { LoadError } from "../ui/LoadError";
import { useToast } from "../ui/Toast";
import { and } from "../ui/words";

type Needs = components["schemas"]["NeedsFactor"];

/** Where the people who haven't confirmed their email are listed, and the place on it to land on. */
export const UNCONFIRMED = { search: "unconfirmed", place: "unconfirmed" } as const;
/** What the notices are read by, for whatever changes whom they're about. */
export const UNFINISHED = ["get", "/api/auth/admin/unfinished"] as const;
const SEE_WHO = `/admin/people?show=${UNCONFIRMED.search}#${UNCONFIRMED.place}`;

const REFUSED: Readonly<Record<string, string>> = {
  "kernel.mail_off": "This site can't send mail yet, so the reminder would never arrive. Set up mail first.",
};

const counted = (many: number) => many.toLocaleString("en-US");
const called = (person: Needs) => person.name ?? person.email;

/** "Ann", "Ann and Bo", "Ann, Bo and Cy", then "Ann, Bo and 4 others". */
function names(people: readonly Needs[], count: number): string {
  if (count <= 3) return and(people.map(called));
  return `${people.slice(0, 2).map(called).join(", ")} and ${counted(count - 2)} others`;
}

/** Who'd be emailed, by name, and the press that sends it. */
function ReminderDialog({
  due,
  rested,
  more,
  returnTo,
  onClose,
}: {
  due: readonly Needs[];
  rested: readonly Needs[];
  more: boolean;
  returnTo: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Not while it's sending: its ending closes this dialog.
  const close = () => {
    if (!busy) onClose();
  };

  const send = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.POST("/api/auth/admin/unfinished/remind", { body: { people: due.map((person) => person.id) } });
      const sent = data?.reminded ?? 0;
      await queryClient.invalidateQueries({ queryKey: UNFINISHED });
      if (sent === 0) toast({ tone: "neutral", text: "No one needed a reminder any more." });
      else toast({ tone: "success", text: sent === 1 ? "Sent 1 reminder." : `Sent ${counted(sent)} reminders.` });
      onClose();
    } catch (caught) {
      if (refusedQuietly(caught)) return;
      setError(caught instanceof ApiProblem ? said(caught, REFUSED) : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title="Send a reminder" onClose={close} returnTo={returnTo}>
      <p className="mf-people-dialog-lead">
        {due.length === 1 ? "This person gets" : "Each of these people gets"} an email with a link to set up a passkey or an authenticator app:
      </p>
      <ul className="mf-reminder-list">
        {due.map((person) => (
          <li key={person.id} className="mf-people-who">
            <span className="mf-people-name">{called(person)}</span>
            {person.name ? <span className="mf-people-email">{person.email}</span> : null}
          </li>
        ))}
      </ul>
      {rested.length > 0 ? (
        <p className="mf-people-dialog-lead">
          {rested.length === 1
            ? `${names(rested, 1)} was reminded in the last day, so isn't sent another yet.`
            : `${names(rested, rested.length)} were reminded in the last day, so aren't sent another yet.`}
        </p>
      ) : null}
      {more ? <p className="mf-people-dialog-lead">The others come up here once these are sent.</p> : null}
      {error ? (
        <p className="mf-dialog-error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="mf-dialog-actions">
        <Button disabled={busy} onClick={close}>
          Cancel
        </Button>
        <Button variant="primary" disabled={busy} onClick={() => void send()}>
          {due.length === 1 ? "Send 1 email" : `Send ${counted(due.length)} emails`}
        </Button>
      </div>
    </Dialog>
  );
}

export function PeopleNotices() {
  const read = useApiQuery("get", "/api/auth/admin/unfinished");
  const [reminding, setReminding] = useState(false);
  // Once everyone's been reminded the button that opened the dialog is gone: the notices take the focus.
  const notices = useRef<HTMLDivElement>(null);
  if (!read.data) {
    return read.error ? (
      <div className="mf-people-notices">
        <LoadError what="Who still has something to finish" error={read.error} onRetry={() => void read.refetch()} inline />
      </div>
    ) : null;
  }
  const { second_factor: factor, unconfirmed } = read.data;
  if (factor.count === 0 && unconfirmed.count === 0) return null;
  const due = factor.people.filter((person) => person.due);
  const why = `Staff can't open the admin until they do, so ${names(factor.people, factor.count)} can't get in yet.`;
  return (
    <div ref={notices} className="mf-people-notices" role="group" aria-label="Still to finish" tabIndex={-1}>
      {factor.count > 0 ? (
        <Attention
          tone="warning"
          what={`${counted(factor.count)} of your staff ${factor.count === 1 ? "hasn't" : "haven't"} set up a second factor`}
          why={due.length > 0 ? why : `${why} They were reminded in the last day.`}
          {...(due.length > 0
            ? {
                action: {
                  label: "Send a reminder",
                  onPress: () => {
                    setReminding(true);
                  },
                },
              }
            : {})}
        />
      ) : null}
      {unconfirmed.count > 0 ? (
        <Attention
          tone="info"
          what={unconfirmed.count === 1 ? "1 person hasn't confirmed their email" : `${counted(unconfirmed.count)} people haven't confirmed their email`}
          why={`They can't post on the site yet. A member's account that stays unconfirmed is removed after ${counted(unconfirmed.removed_after_days)} days.`}
          action={{ label: "See who", to: SEE_WHO }}
        />
      ) : null}
      {reminding && due.length > 0 ? (
        <ReminderDialog
          due={due}
          rested={factor.people.filter((person) => !person.due)}
          more={factor.count > factor.people.length}
          returnTo={notices}
          onClose={() => {
            setReminding(false);
          }}
        />
      ) : null}
    </div>
  );
}
