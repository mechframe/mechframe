/**
 * "Connected accounts" on Sign-in and security (K2 step 9, decision 0111; VM
 * Website design/site/Account.dc.html): each outside provider that's on, with
 * the account of theirs that signs this one in, to connect or disconnect. No
 * card while no provider is on and none is connected.
 *
 * **Connecting leaves the site:** the page asks first whether the sign-in is
 * recent (the step-up dialog, if not), then goes to the provider's start, which
 * comes back to `/account?connected=<provider>`. Once the new account is on the
 * list a note says so (KS4) and the mark leaves the address; a refusal comes back
 * as `?oauth=` and is said over the cards (`ConnectedNotice`).
 */
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { api, useApiQuery } from "../api/client";
import type { components } from "../api/schema";
import { providerStart, useProviders, type Provider } from "../auth/providers";
import type { SessionUser } from "../session/session";
import { Attention } from "../ui/Attention";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { LoadError } from "../ui/LoadError";
import { useToast } from "../ui/Toast";
import { Row, Rows, dayWords, useAction } from "./AccountPage";
import { Confirm } from "./Factors";

type Identity = components["schemas"]["IdentityView"];

const IDENTITIES = ["get", "/api/auth/identities"] as const;
/** The mark this page puts on its own way back, so only its own return says "connected". */
const CONNECTED = "connected";

/** Leaves for the provider. Its own function, so a test can stand in for the browser's leaving. */
export const leaving = {
  to: (address: string) => {
    window.location.assign(address);
  },
};

function words(identity: Identity): string {
  const used = identity.last_used_at ? `last used ${dayWords(identity.last_used_at)}` : "never used";
  return [identity.email, `connected ${dayWords(identity.created_at)}`, used].filter(Boolean).join(", ");
}

/** A provider's name: its own while it's on, else its id as a name, for one switched off since. */
function nameOf(id: string, providers: readonly Provider[]): string {
  return providers.find((each) => each.id === id)?.name ?? id.charAt(0).toUpperCase() + id.slice(1);
}

/** Why connecting a provider didn't work, over the page's cards. */
export function ConnectedNotice() {
  const [params] = useSearchParams();
  const { ready, providers } = useProviders();
  if (!ready) return null; // its words name the provider, which the list knows
  const asked = params.get(CONNECTED) ?? (providers.length === 1 ? providers[0]?.id : undefined);
  const name = asked ? nameOf(asked, providers) : "";
  switch (params.get("oauth")) {
    case "taken":
      return (
        <Attention
          tone="warning"
          what={`That ${name ? `${name} ` : ""}account is connected to another account here`}
          why={`Sign in to that account and disconnect it first, or connect a different ${name ? `${name} ` : ""}account.`}
        />
      );
    case "failed":
      return (
        <Attention
          tone="warning"
          what={`${name || "That account"} wasn't connected`}
          why="Nothing on your account changed. Try again under Connected accounts."
        />
      );
    default:
      return null;
  }
}

export function Connected({ user }: { user: SessionUser }) {
  const { ready, providers } = useProviders();
  const list = useApiQuery("get", "/api/auth/identities");
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const { busy, run } = useAction();
  const [removing, setRemoving] = useState<Identity | null>(null);
  const [error, setError] = useState("");
  const items = list.data?.items;

  const back = params.get(CONNECTED);
  // Only once the list is in too, or the note would name the provider by its id (CI on #272).
  const arrived = ready && back !== null && !params.has("oauth") && items?.some((each) => each.provider === back) === true;
  const name = back === null ? "" : nameOf(back, providers);
  useEffect(() => {
    if (!arrived) return;
    toast({ tone: "success", text: `${name} is connected.` });
    setParams(
      (now) => {
        now.delete(CONNECTED);
        return now;
      },
      { replace: true },
    );
  }, [arrived, name, setParams, toast]);

  // A read that failed is said, with its Try again: there may be one to disconnect.
  if (!ready || (providers.length === 0 && !list.error && !items?.length)) return null;

  const connect = (provider: Provider) => {
    void run(() => api.POST("/api/auth/step-up/recent"), {}, true).then((result) => {
      if (result.ok) leaving.to(providerStart(provider.id, `/account?${CONNECTED}=${provider.id}`, true));
    });
  };
  const disconnect = (identity: Identity) => {
    setError("");
    void run(() => api.DELETE("/api/auth/identities/{id}", { params: { path: { id: identity.id } } }), {
      done: `${nameOf(identity.provider, providers)} is disconnected.`,
      reads: [IDENTITIES],
      refused: { "auth.last_sign_in_method": "This is the only way into your account. Set a password or add a passkey first." },
    }).then((result) => {
      if (result.ok) setRemoving(null);
      else setError(result.error);
    });
  };

  const waiting = providers.filter((provider) => !items?.some((each) => each.provider === provider.id));
  return (
    <Card title="Connected accounts" description="Sign in with an account you already have somewhere else.">
      {list.error ? <LoadError what="Your connected accounts" error={list.error} onRetry={() => void list.refetch()} inline /> : null}
      {items ? (
        <Rows label="Connected accounts">
          {items.map((identity) => {
            const named = nameOf(identity.provider, providers);
            return (
              <Row
                key={identity.id}
                name={named}
                meta={words(identity)}
                actions={
                  <Button
                    aria-label={`Disconnect ${named}`}
                    onClick={() => {
                      setError("");
                      setRemoving(identity);
                    }}
                  >
                    Disconnect
                  </Button>
                }
              />
            );
          })}
          {waiting.map((provider) => (
            <Row
              key={provider.id}
              name={provider.name}
              meta={user.verified ? "Not connected" : "Confirm your email first: open the link we sent you."}
              actions={
                // KS5: the start refuses an address nobody confirmed, so there's nothing to press.
                user.verified ? (
                  <Button
                    aria-label={`Connect ${provider.name}`}
                    disabled={busy}
                    onClick={() => {
                      connect(provider);
                    }}
                  >
                    Connect
                  </Button>
                ) : undefined
              }
            />
          ))}
        </Rows>
      ) : null}
      {removing ? (
        <Confirm
          title={`Disconnect ${nameOf(removing.provider, providers)}?`}
          lead={`You won't be able to sign in with ${nameOf(removing.provider, providers)} any more. You can connect it again at any time.`}
          action={`Disconnect ${nameOf(removing.provider, providers)}`}
          busy={busy}
          error={error}
          onConfirm={() => {
            disconnect(removing);
          }}
          onClose={() => {
            setRemoving(null);
          }}
        />
      ) : null}
    </Card>
  );
}
