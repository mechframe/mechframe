import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "../../testing";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { leaving } from "./Connected";

// The screen loads lazily; import it once before the tests, so none waits on a first import.
beforeAll(async () => {
  await import("./Account");
});

const DAY = "2026-11-01T12:00:00Z";
const me = testUser({ email: "ann@mechframe.test" });
const google = { id: "google", name: "Google" };
const identity = { id: "i-1", provider: "google", email: "ann@gmail.test", created_at: DAY, last_used_at: null };
const listed = (...items: object[]) => ({ status: 200, body: { items } });

function page(answers: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({
    "GET /api/auth/security": { status: 200, body: { password: true, totp: null, recovery_codes_left: 0 } },
    "GET /api/auth/passkeys": listed(),
    "GET /api/auth/sessions": listed(),
    "GET /api/auth/oauth/providers": { status: 200, body: { providers: [google] } },
    "GET /api/auth/identities": listed(),
    ...answers,
  });
}

const card = async () => within(await screen.findByRole("region", { name: "Connected accounts" }));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Connected accounts", () => {
  it("isn't there while no provider is on and none is connected", async () => {
    page({ "GET /api/auth/oauth/providers": { status: 200, body: { providers: [] } } });
    renderApp({ path: "/account", session: me });
    expect(await screen.findByRole("region", { name: "Email" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: "Connected accounts" })).toBeNull();
    });
  });

  it("connects after a recent sign-in, leaving with its own way back marked", async () => {
    page({ "POST /api/auth/step-up/recent": { status: 204 } });
    const left = vi.spyOn(leaving, "to").mockImplementation(() => undefined);
    renderApp({ path: "/account", session: me });
    const shown = await card();
    expect(await shown.findByText("Not connected")).toBeInTheDocument();
    await userEvent.click(shown.getByRole("button", { name: "Connect Google" }));
    await waitFor(() => {
      expect(left).toHaveBeenCalledWith("/api/auth/oauth/google/start?link=1&next=%2Faccount%3Fconnected%3Dgoogle");
    });
  });

  it("asks for a fresh sign-in first, and stays when that's closed", async () => {
    page({ "POST /api/auth/step-up/recent": problem(403, "auth.step_up_required") });
    const left = vi.spyOn(leaving, "to").mockImplementation(() => undefined);
    renderApp({ path: "/account", session: me });
    await userEvent.click(await (await card()).findByRole("button", { name: "Connect Google" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(left).not.toHaveBeenCalled();
  });

  it("has nothing to press while the email isn't confirmed (KS5)", async () => {
    page();
    renderApp({ path: "/account", session: testUser({ email: "ann@mechframe.test", verified: false }) });
    const shown = await card();
    expect(await shown.findByText("Confirm your email first: open the link we sent you.")).toBeInTheDocument();
    expect(shown.queryByRole("button")).toBeNull();
  });

  it("says it's connected on its own way back, once, and takes the mark out of the address (KS4)", async () => {
    page({ "GET /api/auth/identities": listed(identity) });
    const { router } = renderApp({ path: "/account?connected=google", session: me });
    expect(await screen.findByText("Google is connected.")).toBeInTheDocument();
    expect(await (await card()).findByText("ann@gmail.test, connected Nov 1, 2026, never used")).toBeInTheDocument();
    await waitFor(() => {
      expect(router.state.location.search).toBe("");
    });
  });

  // CI on #272: the accounts came before the list of providers, and the note named one by its id.
  it("names the provider as it names itself, however late its list comes", async () => {
    const { fetch } = page({
      "GET /api/auth/oauth/providers": { status: 200, body: { providers: [{ id: "github", name: "GitHub" }] } },
      "GET /api/auth/identities": listed({ ...identity, provider: "github" }),
    });
    const answer = fetch.getMockImplementation();
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    fetch.mockImplementation(async (request) => {
      if (!answer) throw new Error("No answers were given.");
      if (request.url.endsWith("/api/auth/oauth/providers")) await held;
      return answer(request);
    });
    renderApp({ path: "/account?connected=github", session: me });
    await screen.findByRole("region", { name: "Email" });
    await waitFor(() => {
      expect(fetch.mock.calls.some(([request]) => request.url.endsWith("/api/auth/identities"))).toBe(true);
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByText(/is connected\.$/)).toBeNull();
    release();
    expect(await screen.findByText("GitHub is connected.")).toBeInTheDocument();
    expect(screen.queryByText("Github is connected.")).toBeNull();
  });

  it.each([
    ["taken", "That Google account is connected to another account here"],
    ["failed", "Google wasn't connected"],
  ])("says why it wasn't connected, for ?oauth=%s, and never that it was", async (why, words) => {
    page();
    renderApp({ path: `/account?connected=google&oauth=${why}`, session: me });
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.queryByText("Google is connected.")).toBeNull();
  });

  it("disconnects after asking, and says when it's the only way in", async () => {
    let tries = 0;
    let gone = false;
    page({
      "GET /api/auth/identities": () => (gone ? listed() : listed(identity)),
      "DELETE /api/auth/identities/i-1": () => {
        tries += 1;
        if (tries === 1) return problem(409, "auth.last_sign_in_method");
        gone = true;
        return { status: 204 };
      },
    });
    renderApp({ path: "/account", session: me });
    const shown = await card();
    await userEvent.click(await shown.findByRole("button", { name: "Disconnect Google" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Disconnect Google?" }));
    await userEvent.click(dialog.getByRole("button", { name: "Disconnect Google" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("This is the only way into your account. Set a password or add a passkey first.");
    await userEvent.click(dialog.getByRole("button", { name: "Disconnect Google" }));
    expect(await screen.findByText("Google is disconnected.")).toBeInTheDocument();
    expect(await shown.findByText("Not connected")).toBeInTheDocument();
  });

  it("says the accounts couldn't be read even while no provider is on, with Try again (CodeRabbit on #272)", async () => {
    let up = false;
    page({
      "GET /api/auth/oauth/providers": { status: 200, body: { providers: [] } },
      "GET /api/auth/identities": () => (up ? listed(identity) : problem(403, "kernel.no")),
    });
    renderApp({ path: "/account", session: me });
    const again = await (await card()).findByRole("button", { name: /try again/i });
    up = true;
    await userEvent.click(again);
    expect(await (await card()).findByRole("button", { name: "Disconnect Google" })).toBeInTheDocument();
  });

  it("still lets go of one whose provider was switched off", async () => {
    page({ "GET /api/auth/oauth/providers": { status: 200, body: { providers: [] } }, "GET /api/auth/identities": listed(identity) });
    renderApp({ path: "/account", session: me });
    expect(await (await card()).findByRole("button", { name: "Disconnect Google" })).toBeInTheDocument();
  });
});
