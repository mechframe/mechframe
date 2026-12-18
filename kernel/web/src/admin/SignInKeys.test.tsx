// Settings → Sign-in (SPEC 14.2, decision 0111): where the keys in use come from, a pair saved
// write-only and refused beside its field, removed after asking, the redirect address to copy, and
// the tab for the owner alone.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "../../testing";
import { problem, routedFetch, type Answer } from "../test-fetch";

const PAGE = "/admin/settings/sign-in";
const PUT = "PUT /api/kernel/admin/oauth/google";
const owner = testUser({ roles: ["member", "owner"], second_factor: true, permissions: ["kernel.settings.manage", "kernel.oauth.manage"] });
const admin = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["kernel.settings.manage"] });
const REDIRECT = "https://site.test/api/auth/oauth/google/callback";
const google = { id: "google", name: "Google", source: "none", client_id: "", unreadable: false, redirect_uri: REDIRECT };
const keys = (over: object = {}) => ({ status: 200, body: { providers: [{ ...google, ...over }] } });

function answers(more: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({
    "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
    "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
    "GET /api/kernel/admin/oauth": keys(),
    ...more,
  });
}

const sentTo = (sent: Request[], method: string) => sent.filter((request) => request.method === method && request.url.includes("/api/kernel/admin/oauth/google"));

describe("Settings → Sign-in", () => {
  it.each([
    ["none", "Google is off. Save its keys here, or set OAUTH_GOOGLE_CLIENT_ID and OAUTH_GOOGLE_CLIENT_SECRET on the host."],
    [
      "environment",
      "Google is on, with the host's keys: client id 123.apps, from OAUTH_GOOGLE_CLIENT_ID and OAUTH_GOOGLE_CLIENT_SECRET. Keys saved here would be used instead.",
    ],
    ["settings", "Google is on, with the keys saved here."],
  ] as const)("says where the keys in use come from: %s", async (source, words) => {
    answers({ "GET /api/kernel/admin/oauth": keys({ source, client_id: source === "none" ? "" : "123.apps" }) });
    renderApp({ path: PAGE, session: owner });
    expect(await screen.findByText(words)).toHaveAttribute("role", "status");
    expect(screen.getByRole("link", { name: "Sign-in" })).toHaveAttribute("aria-current", "page");
    // A saved pair's id is there to keep; the host's is the host's.
    expect(screen.getByLabelText("Client id")).toHaveValue(source === "settings" ? "123.apps" : "");
    expect(screen.queryByRole("button", { name: "Remove the saved keys" }) !== null).toBe(source === "settings");
  });

  it("saves the pair trimmed, then forgets the secret typed", async () => {
    let saved = false;
    const { sent } = answers({
      "GET /api/kernel/admin/oauth": () => (saved ? keys({ source: "settings", client_id: "123.apps" }) : keys()),
      [PUT]: () => {
        saved = true;
        return keys({ source: "settings", client_id: "123.apps" });
      },
    });
    renderApp({ path: PAGE, session: owner });
    const save = await screen.findByRole("button", { name: "Save the keys" });
    await userEvent.type(screen.getByLabelText("Client id"), " 123.apps ");
    expect(save).toBeDisabled();
    const secret = screen.getByLabelText("Client secret");
    expect(secret).toHaveAttribute("type", "password");
    await userEvent.type(secret, "a-secret-typed");
    await userEvent.click(save);
    expect(await screen.findByText("Google's keys are saved.")).toBeInTheDocument();
    expect(await sentTo(sent, "PUT")[0]?.clone().json()).toEqual({ client_id: "123.apps", client_secret: "a-secret-typed" });
    expect(await screen.findByLabelText("Replace the client secret")).toHaveValue("");
    expect(screen.getByText("Google is on, with the keys saved here.")).toBeInTheDocument();
  });

  it("says what's wrong with a paste beside its field, and keeps both as typed", async () => {
    const refused = problem(422, "kernel.invalid_request");
    (refused.body as Record<string, unknown>).errors = { client_secret: ["A client secret has no spaces or line breaks in it. Copy it again from the provider."] };
    answers({ [PUT]: refused });
    renderApp({ path: PAGE, session: owner });
    await userEvent.type(await screen.findByLabelText("Client id"), "123.apps");
    await userEvent.type(screen.getByLabelText("Client secret"), "two words");
    await userEvent.click(screen.getByRole("button", { name: "Save the keys" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Client secret")).toHaveAccessibleDescription(/no spaces or line breaks/);
    });
    expect(screen.getByLabelText("Client id")).toHaveValue("123.apps");
    expect(screen.getByLabelText("Client secret")).toHaveValue("two words");
  });

  it("says nothing when the step-up is closed, and saves nothing", async () => {
    answers({ [PUT]: problem(403, "auth.step_up_required") });
    renderApp({ path: PAGE, session: owner });
    await userEvent.type(await screen.findByLabelText("Client id"), "123.apps");
    await userEvent.type(screen.getByLabelText("Client secret"), "a-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save the keys" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Save the keys" })).toBeEnabled();
    });
    expect(screen.getByLabelText("Client secret")).toHaveValue("a-secret");
    expect(screen.queryByText("Google's keys are saved.")).toBeNull();
  });

  it("removes a saved pair only after asking, and one that can't be read too", async () => {
    const { sent } = answers({
      "GET /api/kernel/admin/oauth": keys({ unreadable: true }),
      "DELETE /api/kernel/admin/oauth/google": { status: 204 },
    });
    renderApp({ path: PAGE, session: owner });
    expect(await screen.findByText("The saved keys can't be read")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove the saved keys" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Remove Google's keys?" }));
    expect(sentTo(sent, "DELETE")).toHaveLength(0);
    await userEvent.click(dialog.getByRole("button", { name: "Remove the keys" }));
    expect(await screen.findByText("Google's saved keys are removed.")).toBeInTheDocument();
    expect(sentTo(sent, "DELETE")).toHaveLength(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("brings the host's keys back once the saved pair is removed", async () => {
    let removed = false;
    answers({
      "GET /api/kernel/admin/oauth": () => (removed ? keys({ source: "environment", client_id: "host.apps" }) : keys({ source: "settings", client_id: "saved.apps" })),
      "DELETE /api/kernel/admin/oauth/google": () => {
        removed = true;
        return { status: 204 };
      },
    });
    renderApp({ path: PAGE, session: owner });
    expect(await screen.findByLabelText("Client id")).toHaveValue("saved.apps");
    await userEvent.click(screen.getByRole("button", { name: "Remove the saved keys" }));
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Remove Google's keys?" })).getByRole("button", { name: "Remove the keys" }));
    expect(await screen.findByText(/^Google is on, with the host's keys: client id host\.apps,/)).toHaveAttribute("role", "status");
    expect(screen.getByLabelText("Client id")).toHaveValue("");
    expect(screen.getByLabelText("Client secret")).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Remove the saved keys" })).toBeNull();
  });

  it("keeps the id as saved, keeps a draft through the same read, and takes a pair saved since from elsewhere", async () => {
    let id = "";
    answers({
      "GET /api/kernel/admin/oauth": () => (id ? keys({ source: "settings", client_id: id }) : keys()),
      [PUT]: () => {
        id = "123.apps";
        return keys({ source: "settings", client_id: id });
      },
    });
    const { queryClient } = renderApp({ path: PAGE, session: owner });
    const field = await screen.findByLabelText("Client id");
    await userEvent.type(field, " 123.apps ");
    await userEvent.type(screen.getByLabelText("Client secret"), "a-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save the keys" }));
    // The server's trimmed id, not the spaces typed round it.
    await waitFor(() => {
      expect(screen.getByLabelText("Client id")).toHaveValue("123.apps");
    });
    // A draft stays through a read of the same saved id…
    await userEvent.type(screen.getByLabelText("Client id"), "-draft");
    await queryClient.invalidateQueries({ queryKey: ["get", "/api/kernel/admin/oauth"] });
    expect(screen.getByLabelText("Client id")).toHaveValue("123.apps-draft");
    // …and gives way to a pair saved since from elsewhere, the id now in use.
    id = "other.apps";
    await queryClient.invalidateQueries({ queryKey: ["get", "/api/kernel/admin/oauth"] });
    await waitFor(() => {
      expect(screen.getByLabelText("Client id")).toHaveValue("other.apps");
    });
  });

  it("holds both fields still while a save is on its way", async () => {
    let answer: () => void = () => undefined;
    const held = new Promise<void>((resolve) => (answer = resolve));
    const { fetch } = answers({ [PUT]: keys({ source: "settings", client_id: "123.apps" }) });
    const real = fetch.getMockImplementation();
    // The save's answer waits until the test lets it go.
    fetch.mockImplementation((request: Request) => (request.method === "PUT" ? held.then(() => real?.(request)) : real?.(request)) as Promise<Response>);
    renderApp({ path: PAGE, session: owner });
    await userEvent.type(await screen.findByLabelText("Client id"), "123.apps");
    await userEvent.type(screen.getByLabelText("Client secret"), "first");
    await userEvent.click(screen.getByRole("button", { name: "Save the keys" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Client secret")).toHaveAttribute("readonly");
    });
    await userEvent.type(screen.getByLabelText("Client secret"), "-later");
    await userEvent.type(screen.getByLabelText("Client id"), "-later");
    expect(screen.getByLabelText("Client secret")).toHaveValue("first");
    expect(screen.getByLabelText("Client id")).toHaveValue("123.apps");
    answer();
    expect(await screen.findByText("Google's keys are saved.")).toBeInTheDocument();
    expect(screen.getByLabelText("Replace the client secret")).not.toHaveAttribute("readonly");
  });

  it("draws the saved pair from the save's own answer, and doesn't read the page again", async () => {
    let saved = false;
    // A read after the save would fail, so one made would show.
    const { sent } = answers({
      "GET /api/kernel/admin/oauth": () => (saved ? problem(503, "kernel.unavailable") : keys()),
      [PUT]: () => {
        saved = true;
        return keys({ source: "settings", client_id: "123.apps" });
      },
    });
    renderApp({ path: PAGE, session: owner });
    await userEvent.type(await screen.findByLabelText("Client id"), "123.apps");
    await userEvent.type(screen.getByLabelText("Client secret"), "a-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save the keys" }));
    expect(await screen.findByText("Google's keys are saved.")).toBeInTheDocument();
    expect(await screen.findByText("Google is on, with the keys saved here.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove the saved keys" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(sent.filter((request) => request.method === "GET" && new URL(request.url).pathname === "/api/kernel/admin/oauth")).toHaveLength(1);
  });

  it("says when the page can't be read again after a removal, apart from the removal", async () => {
    let removed = false;
    let readable = false;
    answers({
      "GET /api/kernel/admin/oauth": () => (!removed ? keys({ source: "settings", client_id: "123.apps" }) : readable ? keys() : problem(503, "kernel.unavailable")),
      "DELETE /api/kernel/admin/oauth/google": () => {
        removed = true;
        return { status: 204 };
      },
    });
    renderApp({ path: PAGE, session: owner });
    await userEvent.click(await screen.findByRole("button", { name: "Remove the saved keys" }));
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Remove Google's keys?" })).getByRole("button", { name: "Remove the keys" }));
    expect(await screen.findByText("Google's saved keys are removed.")).toBeInTheDocument();
    const failed = within(await screen.findByRole("alert"));
    expect(failed.getByText("The keys as they are now couldn't be loaded.")).toBeInTheDocument();
    readable = true;
    await userEvent.click(failed.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/^Google is off\./)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("copies the redirect address, or says to select it", async () => {
    answers();
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("no"));
    renderApp({ path: PAGE, session: owner });
    expect(await screen.findByLabelText("Redirect address")).toHaveValue(REDIRECT);
    await user.click(screen.getByRole("button", { name: "Copy the address" }));
    expect(await screen.findByText("The address is copied.")).toBeInTheDocument();
    expect(write).toHaveBeenCalledWith(REDIRECT);
    await user.click(screen.getByRole("button", { name: "Copy the address" }));
    expect(await screen.findByText("Your browser didn't copy it. Select the address and copy it.")).toBeInTheDocument();
  });

  it("is the owner's: an admin has no tab for it and can't open it", async () => {
    const { sent } = answers();
    renderApp({ path: PAGE, session: admin });
    await waitFor(() => {
      expect(document.body).not.toBeEmptyDOMElement();
    });
    expect(await screen.findByRole("heading", { level: 1 })).not.toHaveTextContent("Settings");
    expect(screen.queryByRole("link", { name: "Sign-in" })).toBeNull();
    expect(sent.filter((request) => request.url.includes("/admin/oauth"))).toHaveLength(0);
  });
});
