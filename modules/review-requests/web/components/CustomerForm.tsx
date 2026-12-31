// Add a customer, and Edit one who hasn't been asked: who they are, what was done and
// the day it was finished. The day decides when they're asked.
import { useId, useState, type SubmitEvent } from "react";

import { Button, DatePicker, Dialog, Field, Input, failureWords, useToast } from "@/kernel";

import { MAX_ABOUT, MAX_EMAIL, MAX_NAME, REQUESTS, api, dayWords, fieldError, today, type Request } from "../api";
import { useReadAgain } from "../reads";

const FIELDS = ["name", "email", "about", "done_on"] as const;
type Values = Record<(typeof FIELDS)[number], string>;

function check(values: Values): Partial<Values> {
  return {
    ...(values.name.trim() ? {} : { name: "Enter their name." }),
    ...(values.email.trim() ? {} : { email: "Enter their email address." }),
    ...(values.done_on ? {} : { done_on: "Pick the day it was finished." }),
  };
}

async function save(values: Values, request: Request | null): Promise<Request> {
  const body = { name: values.name.trim(), email: values.email.trim(), about: values.about.trim(), done_on: values.done_on };
  const { data } = request
    ? await api.PATCH("/api/review-requests/admin/requests/{request_id}", { params: { path: { request_id: request.id } }, body: { version: request.version, ...body } })
    : await api.POST(REQUESTS, { body });
  if (!data) throw new Error("The site answered without the customer.");
  return data;
}

/** What just happened, by what the site answered: one held is still for staff to ask. */
function savedWords(saved: Request, on: boolean): string {
  if (saved.state === "held") return `${saved.name} is saved. Their day has passed, so they're still yours to ask by hand.`;
  if (!on) return `${saved.name} is in the list. Nobody is asked until review requests are on.`;
  return `${saved.name} will be asked on ${dayWords(saved.due_on)}.`;
}

export function CustomerForm({ request, on, onClose }: { request: Request | null; on: boolean; onClose: () => void }) {
  const toast = useToast();
  const readAgain = useReadAgain();
  const form = useId();
  const [values, setValues] = useState<Values>(() =>
    request ? { name: request.name, email: request.email, about: request.about, done_on: request.done_on } : { name: "", email: "", about: "", done_on: today() },
  );
  const [wrong, setWrong] = useState<Partial<Values>>({});
  const [problem, setProblem] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const input = (field: keyof Values) => ({
    value: values[field],
    onChange: (event: { target: { value: string } }) => {
      setValues((before) => ({ ...before, [field]: event.target.value }));
    },
  });
  const error = (field: keyof Values) => wrong[field] ?? fieldError(problem, field);
  // Open until the site answers: closing it wouldn't stop the save.
  const close = () => {
    if (!busy) onClose();
  };

  function send(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = check(values);
    setWrong(found);
    setProblem(null);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    void (async () => {
      try {
        const saved = await save(values, request);
        await readAgain();
        toast({ tone: "success", text: savedWords(saved, on) });
        onClose();
      } catch (failed) {
        setProblem(failed);
        setBusy(false);
      }
    })();
  }

  return (
    <Dialog title={request ? `Edit ${request.name}` : "Add a customer"} onClose={close}>
      <form id={form} className="mf-reviews-form" noValidate onSubmit={send}>
        <p className="mf-dialog-lead">Someone whose work is done. Add everyone, not only the ones you think were happy.</p>
        <fieldset className="mf-reviews-fields" disabled={busy}>
          <legend className="mf-visually-hidden">The customer</legend>
          <Field label="Name" hint="The email starts with “Hi” and this, so a first name will do." error={error("name")}>
            <Input required maxLength={MAX_NAME} autoComplete="off" {...input("name")} />
          </Field>
          <Field label="Email" error={error("email")}>
            <Input required type="email" maxLength={MAX_EMAIL} autoComplete="off" {...input("email")} />
          </Field>
          <Field label="What you did" hint="Optional: “Kitchen repaint”. It reminds them what the email is about." error={error("about")}>
            <Input maxLength={MAX_ABOUT} autoComplete="off" {...input("about")} />
          </Field>
          <DatePicker
            required
            label="Day it was finished"
            error={error("done_on")}
            value={values.done_on}
            onChange={(done_on) => {
              setValues((before) => ({ ...before, done_on }));
            }}
          />
        </fieldset>
        {problem && !FIELDS.some((field) => fieldError(problem, field)) ? (
          <p role="alert" className="mf-dialog-error">
            {failureWords(problem) || "That didn't go through. Try again."}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {request ? "Save" : "Add them"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
