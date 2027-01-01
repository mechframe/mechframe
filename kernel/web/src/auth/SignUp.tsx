/**
 * `/sign-up` (VM Website design/site/Auth.dc.html, "Sign up" and "Check your
 * email"): a name if they like, an email and a password, then a link mailed to
 * confirm the address. The answer is the same whether the address has an
 * account or not (auth-api.md), so the next step always says a link is on its
 * way.
 *
 * An outside provider's button is over the form (KS1, decision 0111): its sign-in
 * makes the account itself, with the provider's name for the person.
 *
 * While the site takes no new accounts, or only invited people's, the page says
 * so and draws no form and no provider's button, since each would be refused
 * (decision 0164). When it can't read which, it draws the form: the server still
 * decides.
 *
 * Decision 0104: under the password, the news box of the module that keeps the
 * site's list (`auth.sign_up`), never ticked for them. "Send it again" posts the
 * same form again, which the server answers with a new link while the account
 * waits on its address, so the form, its password too, stays in this page's
 * memory until they leave it.
 */
import { useState, type SubmitEvent } from "react";
import { Link, Navigate, useSearchParams } from "react-router";

import { NAME_MAX, NAME_REFUSED } from "../account/name";
import { ApiProblem, api, useApiQuery } from "../api/client";
import { useKernelSetup } from "../app/context";
import { useTitle } from "../app/pages/KernelPages";
import { Seo } from "../seo/Seo";
import { useSession } from "../session/session";
import { SignUpParts } from "../slots/SignUpParts";
import { Button, LinkButton } from "../ui/Button";
import { Field, Input } from "../ui/Field";
import { useToast } from "../ui/Toast";
import { AuthPanel, FormError, Or } from "./AuthFrame";
import { ProviderButtons, useProviders } from "./providers";
import { useNextPath } from "./SignIn";
import { said } from "./words";

export const PASSWORD_HINT = "At least 12 characters. A few random words work well; no rules about symbols.";
/** The form's heading and lead, unless the site gives its own (`defineSite`'s `signIn.signUp`, decision 0103). */
const WORDS = { title: "Create an account", lead: "It's free, and one account works everywhere on this site." };
const CLOSED = "This site isn't taking new accounts right now.";
const INVITE = "This site is invite-only. If you were invited, open the link in that email.";
/** What the page says in the form's place, by the site's sign-up mode. */
const NO_FORM = {
  closed: { title: "Sign-ups are closed", lead: `${CLOSED} If you have an account, you can still sign in.` },
  invite: { title: "Sign-ups are by invitation", lead: INVITE },
} as const;
const EMAIL = /^[^\s@]+@[^\s@]+$/;

type Form = { email: string; password: string; news: boolean; name?: string };

export default function SignUp() {
  const session = useSession();
  const next = useNextPath();
  const [params] = useSearchParams();
  const toast = useToast();
  const { ready, providers } = useProviders();
  const site = useApiQuery("get", "/api/auth/sign-up", undefined, { retry: false });
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [news, setNews] = useState(false);
  const [nameError, setNameError] = useState("");
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<Form | null>(null);
  const title = useTitle("Sign up");
  const words = useKernelSetup().signIn?.signUp ?? WORDS;
  const back = params.get("next") ? `/sign-in?next=${encodeURIComponent(params.get("next") ?? "")}` : "/sign-in";

  if (session.status === "signed-in" && !sent) return <Navigate to={next} replace />;
  if (!ready || site.isPending) return <Seo title={title} noindex />;
  const mode = site.data?.mode ?? "open";
  if (mode !== "open" && !sent) {
    return (
      <>
        <Seo title={title} noindex />
        <AuthPanel title={NO_FORM[mode].title} lead={NO_FORM[mode].lead}>
          <LinkButton variant="primary" size="large" to={back}>
            Sign in
          </LinkButton>
        </AuthPanel>
      </>
    );
  }

  /** Posts the form; null once it's taken, else what was refused. */
  const post = async (form: Form): Promise<ApiProblem | null> => {
    setBusy(true);
    setError("");
    try {
      await api.POST("/api/auth/sign-up", { body: form });
      return null;
    } catch (caught) {
      if (!(caught instanceof ApiProblem)) throw caught;
      return caught;
    } finally {
      setBusy(false);
    }
  };
  const refused = (problem: ApiProblem) => {
    setError(
      said(problem, {
        "auth.sign_up_closed": CLOSED,
        "auth.invite_required": INVITE,
      }),
    );
  };

  const create = (event: SubmitEvent) => {
    event.preventDefault();
    const address = email.trim();
    const emailOk = EMAIL.test(address);
    setNameError("");
    setEmailError(emailOk ? "" : "Enter your email address.");
    setPasswordError(password.length >= 12 ? "" : "Use at least 12 characters.");
    if (!emailOk || password.length < 12) return;
    const form: Form = { email: address, password, news, ...(name.trim() ? { name } : {}) };
    void post(form).then((problem) => {
      if (!problem) setSent(form);
      else if (problem.code === "auth.password_rejected") setPasswordError(problem.detail || "Choose another password.");
      else if (problem.code === "kernel.invalid_request") {
        if (problem.errors["body.name"]) setNameError(NAME_REFUSED);
        else setEmailError("Enter one email address.");
      } else refused(problem);
    });
  };

  return (
    <>
      <Seo title={title} noindex />
      {sent ? (
        <AuthPanel
          title="Check your email"
          lead={`We sent a link to ${sent.email} to confirm it's yours. Open it to finish setting up your account.`}
          step="sent"
          focus
        >
          <FormError>{error}</FormError>
          <Button
            size="large"
            disabled={busy}
            onClick={() => {
              void post(sent).then((problem) => {
                if (problem) refused(problem);
                else toast({ tone: "success", text: "Another link is on its way." });
              });
            }}
          >
            Send it again
          </Button>
          <p className="mf-auth-note">
            Nothing after a few minutes? Check spam.{" "}
            <Link className="mf-text-link" to={back}>
              Back to sign in
            </Link>
          </p>
        </AuthPanel>
      ) : (
        <AuthPanel title={words.title} lead={words.lead} step="form">
          {providers.length > 0 ? (
            <>
              <div className="mf-auth-ways">
                <ProviderButtons providers={providers} next={next} />
              </div>
              <Or />
            </>
          ) : null}
          <form className="mf-auth-form" noValidate onSubmit={create}>
            <Field label="Name" size="large" hint="The name people see on what you post. You can leave it out." error={nameError}>
              <Input
                name="name"
                autoComplete="name"
                maxLength={NAME_MAX * 2}
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setNameError("");
                }}
              />
            </Field>
            <Field label="Email" size="large" error={emailError}>
              <Input
                type="email"
                name="email"
                autoComplete="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                }}
              />
            </Field>
            <Field label="Password" size="large" hint={PASSWORD_HINT} error={passwordError}>
              <Input
                type="password"
                name="new-password"
                autoComplete="new-password"
                value={password}
                onChange={(event) => {
                  setPassword(event.target.value);
                }}
              />
            </Field>
            <SignUpParts news={news} onNews={setNews} />
            <FormError>{error}</FormError>
            <Button type="submit" variant="primary" size="large" disabled={busy}>
              Create account
            </Button>
          </form>
          <p className="mf-auth-note">
            You can add a passkey once your email is confirmed. Have an account?{" "}
            <Link className="mf-text-link" to={back}>
              Sign in
            </Link>
          </p>
        </AuthPanel>
      )}
    </>
  );
}
