import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { defineModule, type SignUpPartProps, type SiteDefinition } from "../../index";
import { renderApp, testUser } from "../../testing";
import { problem, routedFetch } from "../test-fetch";

// The screens load lazily; import them once before the tests, so none waits on a first import.
beforeAll(async () => {
  await Promise.all([import("./SignUp"), import("./ForgotPassword"), import("./SignIn")]);
});

const sentEmail = { status: 202, body: { status: "check_email" } };

/** What the page sent, apart from the lists it read. */
const writes = (sent: readonly Request[]) => sent.filter((request) => request.method !== "GET");

/** A module that keeps the site's news list, with its box on the form. */
const listKeeper = defineModule({
  id: "list",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "auth.sign_up": [
      {
        id: "news",
        lazy: () =>
          Promise.resolve({
            default: ({ news, onNews }: SignUpPartProps) => (
              <label>
                <input
                  type="checkbox"
                  checked={news}
                  onChange={(event) => {
                    onNews(event.target.checked);
                  }}
                />
                Send me news
              </label>
            ),
          }),
      },
    ],
  },
});

async function fill(email: string, password: string) {
  await userEvent.type(await screen.findByLabelText("Email"), email);
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Create account" }));
}

describe("signing up", () => {
  it("sends the email and password, then says a link is on its way", async () => {
    const { sent: all } = routedFetch({ "POST /api/auth/sign-up": sentEmail });
    renderApp({ path: "/sign-up" });
    expect(await screen.findByRole("heading", { level: 1, name: "Create an account" })).toBeInTheDocument();
    await fill("new@mechframe.test", "copper heron valley");
    expect(await screen.findByRole("heading", { level: 1, name: "Check your email" })).toHaveFocus();
    expect(screen.getByText(/We sent a link to new@mechframe.test/)).toBeInTheDocument();
    expect(await writes(all)[0]?.clone().json()).toEqual({ email: "new@mechframe.test", password: "copper heron valley", news: false });
  });

  it("sends the name if one is given, and the news only when it's asked for (decision 0104)", async () => {
    const { sent: all } = routedFetch({ "POST /api/auth/sign-up": sentEmail });
    renderApp({ path: "/sign-up", modules: [listKeeper] });
    const name = await screen.findByLabelText("Name");
    expect(name).toHaveAttribute("autocomplete", "name");
    expect(name).not.toBeRequired();
    const box = await screen.findByRole("checkbox", { name: "Send me news" });
    expect(box).not.toBeChecked();
    await userEvent.type(name, "Ann Lee");
    await userEvent.click(box);
    await fill("new@mechframe.test", "copper heron valley");
    await screen.findByRole("heading", { level: 1, name: "Check your email" });
    expect(await writes(all)[0]?.clone().json()).toEqual({ email: "new@mechframe.test", password: "copper heron valley", name: "Ann Lee", news: true });
  });

  it("says what's wrong with a name the server refuses, on the name", async () => {
    const refused = problem(422, "kernel.invalid_request");
    routedFetch({ "POST /api/auth/sign-up": { ...refused, body: { ...(refused.body as object), errors: { "body.name": ["Too long."] } } } });
    renderApp({ path: "/sign-up" });
    await userEvent.type(await screen.findByLabelText("Name"), "x".repeat(121));
    await fill("new@mechframe.test", "copper heron valley");
    await waitFor(() => {
      expect(screen.getByLabelText("Name")).toHaveAccessibleDescription(expect.stringContaining("up to 120 characters") as string);
    });
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("");
    // Gone once it's put right, not at the next try (CodeRabbit on #272).
    await userEvent.clear(screen.getByLabelText("Name"));
    expect(screen.getByLabelText("Name")).not.toHaveAccessibleDescription(expect.stringContaining("up to 120 characters") as string);
    expect(screen.getByLabelText("Name")).not.toBeInvalid();
  });

  it("sends the same form again when asked, and says so without saying whether one went", async () => {
    const { sent: all } = routedFetch({ "POST /api/auth/sign-up": sentEmail });
    renderApp({ path: "/sign-up" });
    await userEvent.type(await screen.findByLabelText("Name"), "Ann Lee");
    await fill("new@mechframe.test", "copper heron valley");
    await userEvent.click(await screen.findByRole("button", { name: "Send it again" }));
    expect(await screen.findByText("Another link is on its way.")).toBeInTheDocument();
    expect(writes(all)).toHaveLength(2);
    expect(await writes(all)[1]?.clone().json()).toEqual(await writes(all)[0]?.clone().json());
  });

  it("says when it couldn't send it again", async () => {
    let tries = 0;
    routedFetch({
      "POST /api/auth/sign-up": () => {
        tries += 1;
        return tries === 1 ? sentEmail : { ...problem(429, "kernel.rate_limited") };
      },
    });
    renderApp({ path: "/sign-up" });
    await fill("new@mechframe.test", "copper heron valley");
    await userEvent.click(await screen.findByRole("button", { name: "Send it again" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("Another link is on its way.")).toBeNull();
  });

  it("offers the providers that are on over the form, carrying next (KS1)", async () => {
    routedFetch({ "GET /api/auth/oauth/providers": { status: 200, body: { providers: [{ id: "google", name: "Google" }] } } });
    renderApp({ path: "/sign-up?next=%2Fblog" });
    const google = await screen.findByRole("link", { name: "Continue with Google" });
    expect(google).toHaveAttribute("href", "/api/auth/oauth/google/start?next=%2Fblog");
    expect(google.compareDocumentPosition(screen.getByLabelText("Name")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("or")).toBeInTheDocument();
  });

  it("asks for an address and 12 characters before sending", async () => {
    const { sent: all } = routedFetch({});
    renderApp({ path: "/sign-up" });
    await fill("not-an-address", "short");
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email address.");
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(expect.stringContaining("Use at least 12 characters.") as string);
    expect(writes(all)).toHaveLength(0);
  });

  it("puts the server's refusal on the field it's about", async () => {
    const rejected = problem(422, "auth.password_rejected");
    routedFetch({ "POST /api/auth/sign-up": { ...rejected, body: { ...(rejected.body as object), detail: "That password is on a list of breached ones." } } });
    renderApp({ path: "/sign-up" });
    await fill("new@mechframe.test", "copper heron valley");
    await waitFor(() => {
      expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(expect.stringContaining("breached") as string);
    });
  });

  it("draws no form while the site isn't taking accounts, or takes them by invite (decision 0164)", async () => {
    for (const [mode, title, words] of [
      ["closed", "Sign-ups are closed", "This site isn't taking new accounts right now. If you have an account, you can still sign in."],
      ["invite", "Sign-ups are by invitation", "This site is invite-only. If you were invited, open the link in that email."],
    ] as const) {
      const { sent: all } = routedFetch({
        "GET /api/auth/sign-up": { status: 200, body: { mode } },
        "GET /api/auth/oauth/providers": { status: 200, body: { providers: [{ id: "google", name: "Google" }] } },
      });
      const { unmount } = renderApp({ path: "/sign-up?next=%2Fblog", modules: [listKeeper] });
      expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
      expect(screen.getByText(words)).toBeInTheDocument();
      // Nothing to fill in and lose, and no provider's button: it makes an account too.
      expect(screen.queryByRole("textbox")).toBeNull();
      expect(screen.queryByLabelText("Password")).toBeNull();
      expect(screen.queryByRole("button", { name: "Create account" })).toBeNull();
      expect(screen.queryByRole("link", { name: "Continue with Google" })).toBeNull();
      expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in?next=%2Fblog");
      expect(writes(all)).toHaveLength(0);
      unmount();
    }
  });

  it("says so over the site's own words for the form, which are about making one", async () => {
    routedFetch({ "GET /api/auth/sign-up": { status: 200, body: { mode: "closed" } } });
    const sitePages = { routes: { public: [], member: [] }, signIn: { signUp: { title: "Join in", lead: "Free, and quick." } } };
    renderApp({ path: "/sign-up", sitePages });
    expect(await screen.findByRole("heading", { level: 1, name: "Sign-ups are closed" })).toBeInTheDocument();
    expect(screen.queryByText("Free, and quick.")).toBeNull();
  });

  it("draws the form when the site is open, and when it can't say", async () => {
    for (const answer of [{ status: 200, body: { mode: "open" } }, problem(503, "kernel.unavailable")]) {
      routedFetch({ "GET /api/auth/sign-up": answer });
      const { unmount } = renderApp({ path: "/sign-up" });
      expect(await screen.findByLabelText("Email")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Create account" })).toBeEnabled();
      unmount();
    }
  });

  it("keeps the next step for someone who just signed up, whatever the site says since", async () => {
    let reads = 0;
    routedFetch({
      "GET /api/auth/sign-up": () => {
        reads += 1;
        return { status: 200, body: { mode: reads === 1 ? "open" : "closed" } };
      },
      "POST /api/auth/sign-up": sentEmail,
    });
    const { queryClient } = renderApp({ path: "/sign-up" });
    await fill("new@mechframe.test", "copper heron valley");
    const next = { level: 1, name: "Check your email" };
    expect(await screen.findByRole("heading", next)).toBeInTheDocument();
    // Read again, as on coming back to the tab, and closed by now.
    await act(async () => {
      await queryClient.refetchQueries({ queryKey: ["get", "/api/auth/sign-up"] });
      await new Promise((told) => setTimeout(told, 0)); // the page is told a tick later
    });
    expect(queryClient.getQueriesData({ queryKey: ["get", "/api/auth/sign-up"] }).map(([, data]) => data)).toEqual([{ mode: "closed" }]);
    expect(screen.getByRole("heading", next)).toBeInTheDocument();
    expect(screen.queryByText("Sign-ups are closed")).toBeNull();
  });

  it("says when the site isn't taking accounts, or wants an invite, or the email is no address", async () => {
    for (const [code, words] of [
      ["auth.sign_up_closed", "This site isn't taking new accounts right now."],
      ["auth.invite_required", "This site is invite-only"],
    ] as const) {
      routedFetch({ "POST /api/auth/sign-up": problem(403, code) });
      const { unmount } = renderApp({ path: "/sign-up" });
      await fill("new@mechframe.test", "copper heron valley");
      expect(await screen.findByRole("alert")).toHaveTextContent(words);
      unmount();
    }
    routedFetch({ "POST /api/auth/sign-up": problem(422, "kernel.invalid_request") });
    renderApp({ path: "/sign-up" });
    await fill("a@b", "copper heron valley");
    await waitFor(() => {
      expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter one email address.");
    });
  });

  it("sends someone signed in on, and keeps next on the way back to sign in", async () => {
    const { router, unmount } = renderApp({ path: "/sign-up?next=%2Fblog", session: testUser() });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/blog");
    });
    unmount();
    renderApp({ path: "/sign-up?next=%2Fblog" });
    expect(await screen.findByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in?next=%2Fblog");
  });
});

describe("forgetting the password", () => {
  it("sends the email, says a link may be on its way, and sends again when asked", async () => {
    const { sent: all } = routedFetch({ "POST /api/auth/password/reset-request": sentEmail });
    renderApp({ path: "/forgot-password" });
    expect(await screen.findByRole("heading", { level: 1, name: "Reset password" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter the email address of your account.");
    await userEvent.type(screen.getByLabelText("Email"), "ann@mechframe.test");
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByText(/If ann@mechframe.test belongs to an account/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send it again" }));
    expect(await screen.findByText(/another link is on its way/)).toBeInTheDocument();
    expect(writes(all)).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "/sign-in");
  });

  it("says when it couldn't send", async () => {
    routedFetch({});
    renderApp({ path: "/forgot-password" });
    await userEvent.type(await screen.findByLabelText("Email"), "ann@mechframe.test");
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Check your connection");
    expect(screen.getByRole("heading", { level: 1, name: "Reset password" })).toBeInTheDocument();
  });
});

describe("the frame", () => {
  it("has the site's name, the way back, its mark when it has one, and no site menus", async () => {
    renderApp({ path: "/sign-in", site: { name: "Vibrant", logo: "/mark.svg" } });
    await screen.findByRole("heading", { level: 1, name: "Sign in" });
    expect(screen.getByRole("link", { name: "Vibrant" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Back to the site" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("contentinfo")).toHaveTextContent(`© ${String(new Date().getFullYear())} Vibrant`);
    expect(screen.queryByRole("navigation", { name: "Site" })).toBeNull();
    expect(document.querySelectorAll("img")).toHaveLength(2);
  });

  it("draws the site's own mark, art, words and footer (decision 0103)", async () => {
    const signIn = {
      mark: () => <svg data-testid="mark" />,
      art: { src: "/art.webp", words: "Feel it" },
      signUp: { title: "Join in", lead: "Free, and quick." },
      copyright: "Vibrant and Its Label LLC",
    };
    const sitePages = { routes: { public: [], member: [] }, signIn };
    renderApp({ path: "/sign-up", site: { name: "Vibrant", logo: "/logo.svg" }, sitePages });
    expect(await screen.findByRole("heading", { level: 1, name: "Join in" })).toBeInTheDocument();
    expect(screen.getByText("Free, and quick.")).toBeInTheDocument();
    // The mark in place of the logo, inside the way home, which still says only the site's name.
    const home = screen.getByRole("link", { name: "Vibrant" });
    expect(within(home).getByTestId("mark")).toBeInTheDocument();
    expect(home.querySelector("img")).toBeNull();
    // The art is decoration; its line is words on the page.
    const art = [...document.querySelectorAll("img")];
    expect(art.map((img) => [img.getAttribute("src"), img.alt])).toEqual([["/art.webp", ""]]);
    expect(screen.getByText("Feel it").closest("[aria-hidden]")).toBeNull();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(`© ${String(new Date().getFullYear())} Vibrant and Its Label LLC`);
  });

  it("draws the art with no logo, and the logo where the site gives no art", async () => {
    const pages = (signIn: NonNullable<SiteDefinition["signIn"]>) => ({ routes: { public: [], member: [] }, signIn });
    const first = renderApp({ path: "/sign-in", site: { name: "Vibrant" }, sitePages: pages({ art: { src: "/art.webp" } }) });
    await screen.findByRole("heading", { level: 1, name: "Sign in" });
    expect([...document.querySelectorAll("img")].map((img) => img.getAttribute("src"))).toEqual(["/art.webp"]);
    expect(document.querySelector(".mf-auth-main--alone")).toBeNull();
    first.unmount();
    renderApp({ path: "/sign-in", site: { name: "Vibrant", logo: "/logo.svg" }, sitePages: pages({ copyright: "Vibrant LLC" }) });
    await screen.findByRole("heading", { level: 1, name: "Sign in" });
    expect([...document.querySelectorAll("img")].map((img) => img.getAttribute("src"))).toEqual(["/logo.svg", "/logo.svg"]);
  });

  it("leaves out a mark that fails to draw, and keeps the page", async () => {
    const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const mark = () => {
      throw new Error("no mark");
    };
    renderApp({ path: "/sign-in", site: { name: "Vibrant" }, sitePages: { routes: { public: [], member: [] }, signIn: { mark } } });
    expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Vibrant" }).children).toHaveLength(0);
    expect(said).toHaveBeenCalledWith("The site's sign-in mark failed to show.", expect.any(Error), expect.any(String));
  });
});
