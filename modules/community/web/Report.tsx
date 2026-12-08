// A message's Report (`dev plans/contracts/community.md` §2, Reports): signed out, it
// goes to sign-in and back; signed in, a dialog asks why, with the kernel's reasons and
// an optional note, and sends it to the kernel's moderation queue. A first report and a
// repeat are answered alike. The button is a message's action (its flag, its name only for
// screen readers on a phone); the dialog is the kit's, drawn in the page's look by
// community.css, as the Community board draws it.
import { useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { ApiProblem, Button, Dialog, Field, TextArea, signInFor, useSession, useToast } from "@/kernel";

import { MESSAGE, REPORT, kernelApi } from "./api";
import { Mark } from "./icons";

/** The kernel's reasons (`kernel.moderation.REASONS`), in words. */
const REASONS = [
  ["spam", "Spam"],
  ["harassment", "Harassment"],
  ["hate", "Hate"],
  ["sexual", "Sexual content"],
  ["violence", "Violence"],
  ["self_harm", "Self-harm"],
  ["illegal", "Something illegal"],
  ["other", "Something else"],
] as const;

type Reason = (typeof REASONS)[number][0];

export function ReportButton({ id, name, type = MESSAGE }: { id: string; name: string; type?: string }) {
  const session = useSession();
  const navigate = useNavigate();
  const toast = useToast();
  const { pathname, search } = useLocation();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<Reason | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const opener = useRef<HTMLButtonElement>(null);

  const press = () => {
    if (session.status === "signed-out") {
      void navigate(signInFor(`${pathname}${search}`));
      return;
    }
    if (session.status !== "signed-in") return;
    setReason(null);
    setNote("");
    setFailed(null);
    setOpen(true);
  };

  const send = async () => {
    if (!reason) {
      setFailed("Choose why you're reporting it.");
      return;
    }
    setBusy(true);
    setFailed(null);
    try {
      await kernelApi.POST(REPORT, { body: { target: { type, id }, reason, note: note.trim() || null } });
      setOpen(false);
      toast({ tone: "success", text: "Thanks. A moderator will look at it." });
    } catch (error) {
      setFailed(
        error instanceof ApiProblem && error.code === "auth.email_unverified"
          ? "Verify your email address first."
          : error instanceof ApiProblem && error.status === 429
            ? "Too many reports in a short time. Try again later."
            : "That report didn't send. Try again in a moment.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" className="mf-community-act" onClick={press} ref={opener} aria-label={`Report ${name}'s message`}>
        <Mark name="flag" />
        <span className="mf-community-act-label">Report</span>
      </button>
      {open ? (
        <Dialog
          title="Report this message"
          returnTo={opener}
          onClose={() => {
            setOpen(false);
          }}
        >
          <fieldset className="mf-community-report">
            <legend>Why are you reporting it?</legend>
            <div className="mf-community-report-reasons">
              {REASONS.map(([key, words]) => (
                <label key={key} className="mf-community-report-reason">
                  <input
                    type="radio"
                    name="reason"
                    value={key}
                    checked={reason === key}
                    onChange={() => {
                      setReason(key);
                    }}
                  />
                  {words}
                </label>
              ))}
            </div>
          </fieldset>
          <Field
            label={
              <>
                Anything else a moderator should know <span className="mf-community-optional">(optional)</span>
              </>
            }
            size="large"
          >
            <TextArea
              className="mf-community-report-note"
              rows={3}
              maxLength={1000}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
              }}
            />
          </Field>
          {failed ? (
            <p className="mf-community-error" role="alert">
              {failed}
            </p>
          ) : null}
          <div className="mf-community-dialog-end">
            <Button variant="primary" className="mf-community-dialog-go" disabled={busy} onClick={() => void send()}>
              {busy ? "Sending…" : "Report"}
            </Button>
            <Button
              className="mf-community-dialog-stop"
              onClick={() => {
                setOpen(false);
              }}
            >
              Cancel
            </Button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}
