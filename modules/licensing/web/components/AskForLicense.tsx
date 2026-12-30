// "Request a license" (`dev plans/contracts/licensing.md` §8, 3): a film, a show, an
// ad or a game needs a license of its own, so it's asked for here and answered by
// email. It sells nothing and holds nothing. The kit's bot trap and its proof go with
// it (hook 5), and the sender is thanked the same whether it passed or was held.
import { useEffect, useRef, useState, type SubmitEvent } from "react";

import { ApiProblem, BotFields, Button, Field, Input, Select, TextArea, useBotProof, useSession } from "@/kernel";

import { fieldErrors, useAskForLicense } from "../reads";
import { USES, type LiveBeat, type RequestIn, type RequestUse } from "../store";

import "../store.css";

const NAMES = ["name", "email", "use", "company", "project", "budget", "message"] as const;
type Name = (typeof NAMES)[number];
type Values = Record<Name, string>;
type Errors = Partial<Record<Name | "form", string[]>>;

const EMPTY: Values = { name: "", email: "", use: "", company: "", project: "", budget: "", message: "" };

function checked(values: Values): Errors {
  const found: Errors = {};
  if (!values.name.trim()) found.name = ["Enter your name."];
  if (!/^\S+@\S+\.\S+$/.test(values.email.trim())) found.email = ["Enter your email address, so we can answer."];
  if (!values.use) found.use = ["Choose what it's for."];
  return found;
}

function refusal(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.status === 429) return "Too many requests in a short time. Wait an hour, then try again.";
    if (error.code === "licensing.work_not_found") return "This beat isn't for sale any more.";
  }
  return "Your request didn't send. Try again in a moment.";
}

export function AskForLicense({ beat }: { beat: Pick<LiveBeat, "slug" | "title"> }) {
  const session = useSession();
  const ask = useAskForLicense();
  const bot = useBotProof();
  const [typed, setTyped] = useState<Partial<Values>>({});
  const [errors, setErrors] = useState<Errors>({});
  const [sent, setSent] = useState(false);
  const thanks = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const values: Values = { ...EMPTY, ...(session.status === "signed-in" ? { email: session.user.email } : {}), ...typed };
  // The thanks take focus once they're drawn, as contact's do.
  useEffect(() => {
    if (sent) thanks.current?.focus();
  }, [sent]);

  const set = (name: Name) => (event: { target: { value: string } }) => {
    const { value } = event.target;
    setTyped((now) => ({ ...now, [name]: value }));
  };
  const focusFirst = (found: Errors) => {
    const first = NAMES.find((name) => found[name]);
    if (first) formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (ask.isPending) return;
    const found = checked(values);
    setErrors(found);
    if (Object.keys(found).length) {
      focusFirst(found);
      return;
    }
    const body: RequestIn = { ...values, name: values.name.trim(), email: values.email.trim(), use: values.use as RequestUse, work: beat.slug, bot: bot.proof() };
    ask.mutate(
      { body },
      {
        onSuccess: () => {
          setSent(true);
        },
        onError: (error) => {
          const said = error instanceof ApiProblem ? fieldErrors(error, NAMES) : {};
          setErrors(Object.keys(said).length ? said : { form: [refusal(error)] });
          focusFirst(said);
        },
      },
    );
  };

  if (sent) {
    return (
      <div className="mf-beats-sent" role="status" tabIndex={-1} ref={thanks}>
        <h3>Request sent</h3>
        <p>Thanks. We&rsquo;ll answer by email.</p>
        <Button
          onClick={() => {
            setTyped((now) => ({ ...now, use: "", project: "", budget: "", message: "" }));
            setErrors({});
            setSent(false);
          }}
        >
          Send another
        </Button>
      </div>
    );
  }
  return (
    <form className="mf-beats-form mf-beats-ask" aria-label="Request a license" noValidate ref={formRef} onSubmit={submit}>
      <Field label="Name" error={errors.name}>
        <Input name="name" autoComplete="name" maxLength={200} required value={values.name} onChange={set("name")} />
      </Field>
      <Field label="Email" error={errors.email}>
        <Input name="email" type="email" autoComplete="email" maxLength={320} required value={values.email} onChange={set("email")} />
      </Field>
      <Field label="What it's for" error={errors.use}>
        <Select name="use" required value={values.use} onChange={set("use")}>
          <option value="">Choose one</option>
          {USES.map((each) => (
            <option key={each.value} value={each.value}>
              {each.words}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Company (optional)" error={errors.company}>
        <Input name="company" autoComplete="organization" maxLength={200} value={values.company} onChange={set("company")} />
      </Field>
      <Field label="Project (optional)" error={errors.project}>
        <Input name="project" maxLength={200} value={values.project} onChange={set("project")} />
      </Field>
      <Field label="Budget (optional)" error={errors.budget}>
        <Input name="budget" maxLength={100} value={values.budget} onChange={set("budget")} />
      </Field>
      <Field label="How you'd use the beat (optional)" error={errors.message} className="mf-beats-wide">
        <TextArea name="message" rows={5} maxLength={5000} value={values.message} onChange={set("message")} />
      </Field>
      <BotFields {...bot.fields} />
      {errors.form ? (
        <p role="alert" className="mf-beats-problem mf-beats-wide">
          {errors.form.join(" ")}
        </p>
      ) : null}
      <div className="mf-beats-wide">
        {/* Never disabled while it sends: a button that is loses the focus. */}
        <Button type="submit">
          {ask.isPending ? "Sending…" : "Send request"}
        </Button>
      </div>
    </form>
  );
}
