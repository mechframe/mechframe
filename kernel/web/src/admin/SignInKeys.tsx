/**
 * `/admin/settings/sign-in`, Settings → Sign-in (SPEC 14.2; decisions 0095 and
 * 0111; drawn as Settings → AI's key is): the client id and secret that switch
 * an outside provider on, a card each. The owner's alone
 * (`kernel.oauth.manage`). A pair saved here wins over the host's
 * `OAUTH_<PROVIDER>_*`; removing it brings the host's back, if it has one.
 *
 * The secret is write-only: the page says where the keys in use come from and
 * shows the client id, which is no secret, so the owner can tell which app it
 * is: a saved pair's in its field, to keep, and the host's in the words, since
 * the field is for a pair saved here. Saving and removing need a recent sign-in, which the step-up dialog asks
 * for. The redirect address is there to copy: a provider refuses a sign-in that
 * comes back to any other.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, useApiQuery } from "../api/client";
import { ApiProblem } from "../api/problem";
import type { components } from "../api/schema";
import { refusedQuietly } from "../auth/StepUp";
import { said } from "../auth/words";
import { Attention } from "../ui/Attention";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Dialog } from "../ui/Dialog";
import { Field, Input } from "../ui/Field";
import { LoadError } from "../ui/LoadError";
import { useToast } from "../ui/Toast";
import { SettingsPage } from "./SettingsPage";

type ProviderKeys = components["schemas"]["ProviderKeys"];
type KeysPage = components["schemas"]["KeysPage"];

const LIST = ["get", "/api/kernel/admin/oauth"] as const;

/** Where the keys in use come from, as the page says it. */
export function sourceWords({ id, name, source, client_id }: Pick<ProviderKeys, "id" | "name" | "source" | "client_id">): string {
  const host = `OAUTH_${id.toUpperCase()}_CLIENT_ID and OAUTH_${id.toUpperCase()}_CLIENT_SECRET`;
  if (source === "settings") return `${name} is on, with the keys saved here.`;
  if (source === "environment") return `${name} is on, with the host's keys: client id ${client_id}, from ${host}. Keys saved here would be used instead.`;
  return `${name} is off. Save its keys here, or set ${host} on the host.`;
}

function Keys({ provider, onChanged }: { provider: ProviderKeys; onChanged: (page?: KeysPage) => void }) {
  const { id, name, source, unreadable } = provider;
  const toast = useToast();
  const saved = source === "settings";
  const held = saved ? provider.client_id : "";
  const [clientId, setClientId] = useState(held);
  // A new read of the saved id fills the field again, whoever saved it; the same read again leaves a
  // draft alone (CodeRabbit on #275).
  const [seen, setSeen] = useState(held);
  if (held !== seen) {
    setSeen(held);
    setClientId(held);
  }
  const [secret, setSecret] = useState("");
  const [errors, setErrors] = useState<Readonly<Record<string, string[]>>>({});
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);

  const change = async (work: () => Promise<KeysPage | undefined>, done: string): Promise<boolean> => {
    setBusy(true);
    setErrors({});
    try {
      onChanged(await work());
      toast({ tone: "success", text: done });
      return true;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "kernel.invalid_request") setErrors(error.errors);
      else if (!refusedQuietly(error)) toast({ tone: "danger", text: error instanceof ApiProblem ? said(error) : "That didn't work. Try again." });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    const body = { client_id: clientId.trim(), client_secret: secret.trim() };
    const put = async () => (await api.PUT("/api/kernel/admin/oauth/{provider}", { params: { path: { provider: id } }, body })).data;
    const kept = await change(put, `${name}'s keys are saved.`);
    if (kept) setSecret("");
  };

  const remove = async () => {
    const del = async () => {
      await api.DELETE("/api/kernel/admin/oauth/{provider}", { params: { path: { provider: id } } });
      return undefined;
    };
    const gone = await change(del, `${name}'s saved keys are removed.`);
    if (gone) setClientId("");
    setRemoving(false);
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(provider.redirect_uri);
      toast({ tone: "success", text: "The address is copied." });
    } catch {
      toast({ tone: "danger", text: "Your browser didn't copy it. Select the address and copy it." });
    }
  };

  return (
    <Card
      className="mf-settings-card mf-settings-card--form"
      title={name}
      description={`Continue with ${name} on Sign in and Create an account, and ${name} under Connected accounts.`}
    >
      {unreadable ? (
        <Attention tone="danger" what="The saved keys can't be read" why="This happens when the server's ENCRYPTION_KEYS change. Save both again." />
      ) : null}
      <p className="mf-settings-quiet" role="status">
        {sourceWords(provider)}
      </p>
      <Field
        label="Redirect address"
        hint={`Add it to your ${name} app's redirect addresses, exactly as it is.`}
        className="mf-settings-copy"
        aside={
          <Button size="small" onClick={() => void copy()}>
            Copy the address
          </Button>
        }
      >
        <Input value={provider.redirect_uri} readOnly />
      </Field>
      <form
        className="mf-settings-keys"
        aria-label={`${name}'s keys`}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (clientId.trim() && secret.trim()) void save();
        }}
      >
        <Field label="Client id" hint={`From your ${name} app's page. It isn't a secret.`} error={errors.client_id?.join(" ")}>
          <Input
            value={clientId}
            readOnly={busy}
            autoComplete="off"
            spellCheck={false}
            onChange={(event) => {
              setClientId(event.target.value);
            }}
          />
        </Field>
        <Field
          label={saved ? "Replace the client secret" : "Client secret"}
          hint="It's kept sealed and never shown again."
          error={errors.client_secret?.join(" ")}
        >
          <Input
            type="password"
            value={secret}
            readOnly={busy}
            autoComplete="off"
            spellCheck={false}
            onChange={(event) => {
              setSecret(event.target.value);
            }}
          />
        </Field>
        <div className="mf-dialog-actions">
          {saved || unreadable ? (
            <Button
              disabled={busy}
              onClick={() => {
                setRemoving(true);
              }}
            >
              Remove the saved keys
            </Button>
          ) : null}
          <Button type="submit" variant="primary" disabled={busy || !clientId.trim() || !secret.trim()}>
            {busy ? "Saving…" : "Save the keys"}
          </Button>
        </div>
      </form>
      {removing ? (
        <Dialog
          title={`Remove ${name}'s keys?`}
          onClose={() => {
            if (!busy) setRemoving(false);
          }}
        >
          <p className="mf-dialog-lead">
            {`Unless the host has keys of its own, nobody can sign in with ${name} until you save new ones. Their accounts stay connected, and they can still get in with a password, a passkey or a code by email.`}
          </p>
          <div className="mf-dialog-actions">
            <Button
              disabled={busy}
              onClick={() => {
                setRemoving(false);
              }}
            >
              Cancel
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void remove()}>
              Remove the keys
            </Button>
          </div>
        </Dialog>
      ) : null}
    </Card>
  );
}

export default function SignInKeys() {
  const queries = useQueryClient();
  const page = useApiQuery("get", "/api/kernel/admin/oauth");
  // A save answers with the page as it now is; a removal answers nothing, so the page is read again.
  // Read again or not, a failure says so over the cards, apart from the change's own toast.
  const changed = (now?: KeysPage) => {
    if (now) queries.setQueryData(LIST, now);
    else void page.refetch();
    // The buttons the site's own pages draw, read before the change.
    void queries.invalidateQueries({ queryKey: ["get", "/api/auth/oauth/providers"] });
  };
  return (
    <SettingsPage page="Sign-in">
      {page.data && page.error ? (
        <LoadError what="The keys as they are now" error={page.error} onRetry={() => void page.refetch()} />
      ) : null}
      {page.data ? (
        page.data.providers.map((provider) => <Keys key={provider.id} provider={provider} onChanged={changed} />)
      ) : page.error ? (
        <LoadError what="The sign-in keys" error={page.error} onRetry={() => void page.refetch()} />
      ) : (
        <p className="mf-settings-quiet">Loading the keys…</p>
      )}
    </SettingsPage>
  );
}
