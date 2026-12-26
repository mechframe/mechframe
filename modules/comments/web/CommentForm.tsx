// The form for a comment or a reply, as the Post board draws it: Your comment, then a
// guest's Name and Email "(never shown)", Email me replies, Post comment and the note on
// approval. Signed in, Name and Email go: the account's are used, and the note shows
// only until a first comment of theirs has shown. Closed, "Comments are closed." in a
// box where the form was. The fields and buttons are the site's (the kit's large field).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";
import { Link, useLocation } from "react-router";

import { ApiProblem, BotFields, Button, Field, Input, TextArea, signInFor, useBotProof, useSession } from "@/kernel";

import { THREAD, api, type Thread } from "./api";
import { CommentIcon } from "./icons";

type Props = {
  type: string;
  id: string;
  thread: Thread;
  /** The top-level comment a reply goes under. */
  parentId?: string;
  onDone?: () => void;
};

type Values = { body: string; name: string; email: string; email_replies: boolean };
type Errors = Partial<Record<"body" | "name" | "email" | "form", string>>;

const EMPTY: Values = { body: "", name: "", email: "", email_replies: false };
const FIELDS = ["body", "name", "email"] as const;

/** The kernel client's own two problems: the site didn't answer, or something else answered for it. */
const NOT_THE_SITE = new Set(["kernel.unreachable", "kernel.unexpected_answer"]);

/**
 * The site's own words for a refusal, or "" when it gave none. The kernel's client words the two
 * above itself, but not that the comment, still in its box, didn't post (VM Website's KS17, the
 * owner, 2026-12-25).
 */
function siteWords(error: unknown): string {
  return error instanceof ApiProblem && !NOT_THE_SITE.has(error.code) ? error.detail : "";
}

const GUEST_NOTE = "Comments from guests, and anyone's first comment, show once a moderator approves them.";
const FIRST_NOTE = "Your first comment shows once a moderator approves it.";
export const WAITING = "Thanks. Your comment shows once a moderator approves it.";

function checked(values: Values, guest: boolean): Errors {
  const found: Errors = {};
  if (!values.body.trim()) found.body = "Write your comment.";
  if (guest && !values.name.trim()) found.name = "Enter your name.";
  if (guest && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim())) found.email = "Enter one email address, like name@example.com.";
  return found;
}

export function CommentForm({ type, id, thread, parentId, onDone }: Props) {
  const session = useSession();
  const queryClient = useQueryClient();
  const bot = useBotProof();
  const { pathname, search, hash } = useLocation();
  const ids = useId();
  const [values, setValues] = useState<Values>(EMPTY);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [unverified, setUnverified] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const said = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (waiting) said.current?.focus();
  }, [waiting]);

  const signIn = signInFor(`${pathname}${search}${hash}`);
  if (!thread.open) return parentId ? null : <p className="mf-comments-closed">Comments are closed.</p>;
  // Guests off isn't on the board: a line in the form's note's look, not the closed box.
  // Only a reader known to be signed out is a guest: one whose session couldn't be read
  // isn't offered the guest's form (cubic on #175).
  if (session.status === "loading" || session.status === "unreachable") return null;
  const guest = session.status === "signed-out";
  if (guest && !thread.guests) {
    return parentId ? null : (
      <p className="mf-comment-form-note">
        <Link to={signIn}>Sign in</Link> to comment.
      </p>
    );
  }

  const set = <K extends keyof Values>(name: K, value: Values[K]) => {
    setValues((now) => ({ ...now, [name]: value }));
  };

  const submit = async (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = checked(values, guest);
    setErrors(found);
    setWaiting(false);
    setUnverified(false);
    const first = FIELDS.find((name) => found[name]);
    if (first) {
      formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.POST(THREAD, {
        body: {
          type,
          id,
          parent_id: parentId ?? null,
          body: values.body,
          email_replies: values.email_replies,
          ...(guest ? { name: values.name, email: values.email, bot: bot.proof() } : {}),
        },
      });
      setValues(EMPTY);
      if (data?.shown) {
        await queryClient.invalidateQueries({ queryKey: ["get", THREAD] });
        onDone?.();
      } else {
        setWaiting(true);
      }
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "comments.email_unverified") setUnverified(true);
      else if (error instanceof ApiProblem && error.status === 422 && Object.keys(error.errors).length) {
        const next: Errors = {};
        for (const [path, words] of Object.entries(error.errors)) {
          const name = path.replace(/^body\./, "");
          if ((FIELDS as readonly string[]).includes(name)) next[name as (typeof FIELDS)[number]] = words.join(" ");
        }
        setErrors(Object.keys(next).length ? next : { form: error.detail });
      } else if (error instanceof ApiProblem && error.status === 429) {
        setErrors({ form: "Too many comments in a short time. Please wait a few minutes and try again." });
      } else {
        setErrors({ form: siteWords(error) || "Your comment didn't post. Try again in a moment." });
      }
    } finally {
      setBusy(false);
    }
  };

  const note = guest ? GUEST_NOTE : thread.waits ? FIRST_NOTE : null;
  return (
    <form className="mf-comment-form" aria-label={parentId ? "Reply to this comment" : "Add a comment"} noValidate onSubmit={(event) => void submit(event)} ref={formRef}>
      <Field label={parentId ? "Your reply" : "Your comment"} error={errors.body} size="large">
        <TextArea name="body" rows={4} maxLength={2000} value={values.body} onChange={(event) => { set("body", event.target.value); }} />
      </Field>
      {guest ? (
        <div className="mf-comment-form-who">
          <Field label="Name" error={errors.name} size="large">
            <Input name="name" autoComplete="name" maxLength={80} value={values.name} onChange={(event) => { set("name", event.target.value); }} />
          </Field>
          <Field
            label={
              <>
                Email <span className="mf-comment-form-quiet">(never shown)</span>
              </>
            }
            error={errors.email}
            size="large"
          >
            <Input name="email" type="email" autoComplete="email" maxLength={254} value={values.email} onChange={(event) => { set("email", event.target.value); }} />
          </Field>
        </div>
      ) : null}
      <label className="mf-comment-form-check" htmlFor={`${ids}-replies`}>
        <input id={`${ids}-replies`} type="checkbox" checked={values.email_replies} onChange={(event) => { set("email_replies", event.target.checked); }} />
        Email me replies
      </label>
      {guest ? <BotFields {...bot.fields} /> : null}
      <div className="mf-comment-form-end">
        <Button type="submit" variant="primary" className="mf-comment-send" disabled={busy}>
          {busy ? "Posting…" : parentId ? "Post reply" : "Post comment"}
        </Button>
        {note ? (
          <p className="mf-comment-form-note">
            {note}
            {guest ? (
              <>
                {" "}
                <Link to={signIn}>Sign in</Link>
              </>
            ) : null}
          </p>
        ) : null}
      </div>
      {errors.form ? <p className="mf-comment-form-error" role="alert">{errors.form}</p> : null}
      {unverified ? (
        <p className="mf-comment-form-error" role="alert">
          Verify your email address first. <Link to="/account">Go to your account</Link>
        </p>
      ) : null}
      {waiting ? (
        <p className="mf-comment-form-waiting" role="status" tabIndex={-1} ref={said}>
          <span className="mf-comment-form-waiting-check" aria-hidden="true">
            <CommentIcon name="check" size={18} weight={2.4} />
          </span>
          {WAITING}
        </p>
      ) : null}
    </form>
  );
}
