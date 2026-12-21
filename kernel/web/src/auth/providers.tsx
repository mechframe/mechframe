/**
 * Signing in with an outside provider, on the pages (K2 step 9; decisions 0095
 * and 0111; VM Website design/site/Auth.dc.html): the buttons, which are links,
 * since the browser leaves for the provider and comes back signed in; and what
 * a sign-in that didn't work says when it lands on `/sign-in`.
 *
 * A page waits for the list before it draws its ways in, as it waits for its
 * own code, so no button moves the form once it's there. A list that can't be
 * read is no buttons, at once: every other way in still works.
 */
import type { components } from "../api/schema";
import { useApiQuery } from "../api/client";
import { Attention } from "../ui/Attention";
import { buttonClass } from "../ui/Button";
import discordSymbol from "./discord-symbol-white.svg";
import googleG from "./google-g.png";

export type Provider = components["schemas"]["ProviderView"];

/** The mark a provider asks for on its button, from its own files, never redrawn. One without is words alone. */
const MARKS: Readonly<Record<string, string>> = { google: googleG, discord: discordSymbol };

const NONE: readonly Provider[] = [];

/** The providers switched on, and whether the answer is in. */
export function useProviders(): { ready: boolean; providers: readonly Provider[] } {
  const list = useApiQuery("get", "/api/auth/oauth/providers", undefined, { retry: false });
  return { ready: !list.isPending, providers: list.data?.providers ?? NONE };
}

/** Where a provider's sign-in starts; `link` connects it to the account signed in here instead. */
export function providerStart(provider: string, next: string, link = false): string {
  const query = new URLSearchParams({ ...(link ? { link: "1" } : {}), ...(next === "/" ? {} : { next }) }).toString();
  return `/api/auth/oauth/${encodeURIComponent(provider)}/start${query ? `?${query}` : ""}`;
}

/** "Continue with Google", for each provider on: the words Google allows on both pages. */
export function ProviderButtons({ providers, next }: { providers: readonly Provider[]; next: string }) {
  return providers.map((provider) => {
    const mark = MARKS[provider.id];
    return (
      <a
        key={provider.id}
        href={providerStart(provider.id, next)}
        className={buttonClass({ size: "large" }, `mf-auth-provider mf-auth-provider--${provider.id}`)}
      >
        {mark ? <img src={mark} alt="" width={20} height={20} /> : null}
        Continue with {provider.name}
      </a>
    );
  });
}

/**
 * Why a provider's sign-in ended here (`?link=` and `?oauth=`, auth-api.md). The
 * address names the provider only in `?link=`, so the rest name it when one alone
 * is on.
 */
export function ProviderNotice({ params, providers }: { params: URLSearchParams; providers: readonly Provider[] }) {
  const link = params.get("link");
  if (link) {
    // Said without its name when the list couldn't be read: it's why they're here.
    const asked = providers.find((each) => each.id === link)?.name;
    return (
      <Attention
        tone="info"
        what={asked ? `${asked} isn't connected to your account yet` : "That account isn't connected here yet"}
        why="Sign in the way you usually do, then connect it under Sign-in and security."
      />
    );
  }
  const name = providers.length === 1 ? providers[0]?.name : undefined;
  switch (params.get("oauth")) {
    case "closed":
      return (
        <Attention
          tone="warning"
          what={name ? `No account here uses that ${name} address` : "No account here uses that address"}
          why="This site isn't open to new accounts right now. If you have one under another address, sign in to it below."
        />
      );
    case "unverified":
      return (
        <Attention
          tone="warning"
          what={name ? `${name} hasn't confirmed your email address` : "Your email address isn't confirmed there"}
          why={`Confirm it ${name ? `with ${name}` : "there"} and try again, or create an account here with your email.`}
        />
      );
    case "failed":
      return (
        <Attention
          tone="warning"
          what={name ? `Signing in with ${name} didn't finish` : "That sign-in didn't finish"}
          why="Try again, or use another way in."
        />
      );
    default:
      return null;
  }
}
