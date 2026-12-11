/**
 * "Delete account" (SPEC 14.7; decision 0096; VM Website
 * design/site/Account.dc.html's last card). Its dialog, in the kit's style
 * until a board draws one (the owner's answer 5 (a)), says what happens
 * before it asks: every device signed out now, the account gone in 14 days,
 * signing in before then keeping it, and a copy of the data to be asked for
 * first, since signing in to fetch it cancels. "Delete my account" goes
 * through the step-up dialog, and while it's on its way the dialog can't be
 * put away; once it's taken the browser goes home with a note naming the
 * date, and the session, ended by the answer, is forgotten.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type RefObject } from "react";
import { useNavigate } from "react-router";

import { api } from "../api/client";
import { setSessionUser } from "../session/session";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Dialog } from "../ui/Dialog";
import { useToast } from "../ui/Toast";
import { useAction } from "./AccountPage";

/** How long the person has to change their mind (`kernel.auth.deletion.GRACE`). */
export const GRACE_DAYS = 14;

const REFUSED = {
  "auth.last_owner": "You're the site's last owner. Make someone else an owner first, then ask again.",
  "auth.email_unverified": "Confirm your email address first, with the link we sent you.",
} as const;

/** `24 December 2026`, in the person's own order. */
export function dayOf(at: string | Date): string {
  const day = typeof at === "string" ? new Date(at) : at;
  if (Number.isNaN(day.getTime())) return String(at);
  return day.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

export function DeleteAccount({ copyRef }: { copyRef?: RefObject<HTMLButtonElement | null> }) {
  const { busy, run } = useAction();
  const toast = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // The dialog is open while there's a date: the day the account would go, taken as it opens.
  const [due, setDue] = useState<Date | null>(null);
  const [error, setError] = useState("");
  // "Ask for a copy first": once the dialog has gone, and given focus back, the copy's button takes it.
  const toCopy = useRef(false);
  const open = due !== null;

  useEffect(() => {
    if (open || !toCopy.current) return;
    toCopy.current = false;
    const button = copyRef?.current;
    if (!button) return;
    // A copy already on its way leaves the button disabled, which takes no focus: its card's heading does.
    const heading = button.disabled ? button.closest("section")?.querySelector<HTMLElement>("h2, h3") : null;
    const target = heading ?? button;
    if (heading) heading.tabIndex = -1;
    target.scrollIntoView({ block: "center" });
    target.focus();
  }, [open, copyRef]);

  // Put away while the request is on its way, the dialog would look cancelled though the deletion goes on.
  const close = () => {
    if (busy) return;
    setDue(null);
    setError("");
  };

  const confirm = () => {
    void (async () => {
      let at = "";
      const result = await run(
        async () => {
          const { data } = await api.POST("/api/auth/account/delete");
          at = data?.at ?? "";
        },
        { refused: REFUSED },
      );
      if (!result.ok) {
        setError(result.error);
        return;
      }
      toast({ tone: "neutral", text: `Your account will be deleted on ${dayOf(at)}. Sign in before then to keep it.` });
      // Home drawn first: ended while this page is still drawn, the session would send its guard to sign-in.
      await navigate("/", { replace: true, flushSync: true });
      // The answer itself says this session is over, so nothing needs reading again to forget it.
      await setSessionUser(queryClient, null);
    })();
  };

  return (
    <Card
      title="Delete account"
      description="Closes your account for good. We ask you to sign in again first."
      actions={
        <Button
          onClick={() => {
            setDue(new Date(Date.now() + GRACE_DAYS * 24 * 60 * 60 * 1000));
          }}
        >
          Delete account
        </Button>
      }
    >
      {due ? (
        <Dialog title="Delete your account?" onClose={close}>
          <div className="mf-dialog-form">
            <ul className="mf-dialog-lead">
              <li>Every device signed in to your account is signed out now, this one too.</li>
              <li>
                Your account and what this site holds about you go in {GRACE_DAYS} days, on {dayOf(due)}.
              </li>
              <li>Signing in before then keeps your account, and you can ask again later.</li>
              <li>To keep a copy of your data, ask for it first: once you've asked to delete, signing in to fetch it cancels.</li>
            </ul>
            {error ? (
              <p className="mf-dialog-error" role="alert">
                {error}
              </p>
            ) : null}
            <div className="mf-dialog-actions">
              <Button
                disabled={busy}
                onClick={() => {
                  toCopy.current = true;
                  close();
                }}
              >
                Ask for a copy first
              </Button>
              <Button disabled={busy} onClick={close}>
                Cancel
              </Button>
              <Button variant="primary" disabled={busy} onClick={confirm}>
                Delete my account
              </Button>
            </div>
          </div>
        </Dialog>
      ) : null}
    </Card>
  );
}
