import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, afterEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "../../testing";
import { defineModule, defineSite } from "../modules";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { afterAPrompt } from "../test-passkey";

// The screens load lazily; import them once before the tests, so none waits on a first import.
beforeAll(async () => {
  await Promise.all([import("./Account")]);
});

const DAY = "2026-11-01T12:00:00Z";
const me = testUser({ email: "ann@mechframe.test" });
const security = (over: object = {}) => ({ status: 200, body: { password: true, totp: null, recovery_codes_left: 0, ...over } });
const passkeys = (...names: string[]) => ({
  status: 200,
  body: { items: names.map((name, at) => ({ id: `p-${String(at)}`, name, created_at: DAY, last_used_at: at === 0 ? null : DAY })) },
});
const devices = {
  status: 200,
  body: {
    items: [
      { id: "s-1", device_label: "Chrome on Windows", location: "Boston, US", started_at: DAY, last_seen_at: DAY, current: true },
      { id: "s-2", device_label: "Safari on iPhone", location: null, started_at: DAY, last_seen_at: DAY, current: false },
    ],
  },
};
const ok204: Answer = { status: 204 };

function page(answers: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({
    "GET /api/auth/security": security(),
    "GET /api/auth/passkeys": passkeys(),
    "GET /api/auth/sessions": devices,
    "GET /api/auth/oauth/providers": { status: 200, body: { providers: [] } },
    "GET /api/auth/identities": { status: 200, body: { items: [] } },
    ...answers,
  });
}

async function card(name: string): Promise<HTMLElement> {
  return screen.findByRole("region", { name });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the account page", () => {
  it("says who's signed in, links the account's pages and shows each card", async () => {
    page();
    renderApp({ path: "/account", session: me });
    expect(await screen.findByRole("heading", { level: 1, name: "Sign-in and security" })).toBeInTheDocument();
    expect(screen.getByText("Signed in as ann@mechframe.test")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Your account" });
    expect(within(nav).getByRole("link", { name: "Sign-in and security" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Activity" })).toHaveAttribute("href", "/account/activity");
    for (const name of ["Passkeys", "Authenticator app", "Password", "Email", "Signed-in devices"]) {
      expect(await card(name)).toBeInTheDocument();
    }
    expect(screen.queryByText("Add a second factor to open the admin")).toBeNull();
  });

  // VM Website's AC15: a line written in pieces is shaped in pieces, its glyphs a fraction of a
  // pixel off the board's. Each is one text.
  it("writes Signed in as, a passkey's days and the app's day as one text each", async () => {
    page({ "GET /api/auth/passkeys": passkeys("Laptop", "Phone"), "GET /api/auth/security": security({ totp: { since: DAY } }) });
    renderApp({ path: "/account", session: me });
    const whole = (element: HTMLElement) => {
      expect(element.childNodes).toHaveLength(1);
      expect(element.firstChild?.nodeType).toBe(Node.TEXT_NODE);
    };
    whole(await screen.findByText("Signed in as ann@mechframe.test"));
    const keys = within(await card("Passkeys"));
    whole(await keys.findByText(/^Added .+, never used$/));
    whole(keys.getByText(/^Added .+, last used .+$/));
    whole(await within(await card("Authenticator app")).findByText(/^Set up .+$/));
  });

  it("tells staff sent here from the admin why", async () => {
    page();
    renderApp({ path: "/account?needs=second-factor", session: { ...me, roles: ["member", "admin"] } });
    expect(await screen.findByText("Add a second factor to open the admin")).toBeInTheDocument();
  });

  it("shows each module's section in a card of its own", async () => {
    page();
    const shop = defineModule({
      id: "shop",
      routes: { public: [], member: [], admin: [] },
      slots: { "account.section": [{ id: "orders", title: "Your orders", lazy: () => Promise.resolve({ default: () => <p>No orders yet.</p> }) }] },
    });
    renderApp({ path: "/account", session: me, modules: [shop] });
    expect(await within(await card("Your orders")).findByText("No orders yet.")).toBeInTheDocument();
  });

  // Decision 0093 (VM Website's DA9): a site that draws a module's account page itself
  // leaves that module's card off here; the other modules' cards stay.
  it("leaves off the cards of the modules the site names", async () => {
    page();
    const section = (id: string, title: string) =>
      defineModule({
        id,
        routes: { public: [], member: [], admin: [] },
        slots: { "account.section": [{ id, title, lazy: () => Promise.resolve({ default: () => <p>{title} here.</p> }) }] },
      });
    const site = defineSite({ routes: { public: [], member: [] }, leaveOff: { "account.section": ["downloads"] } });
    renderApp({ path: "/account", session: me, modules: [section("downloads", "Downloads"), section("shop", "Your orders")], sitePages: site });
    expect(await within(await card("Your orders")).findByText("Your orders here.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Downloads" })).toBeNull();
    expect(screen.queryByText("Downloads here.")).toBeNull();
  });

  // Decision 0098 (VM Website's DA16): the site's own account pages join the pills, after
  // the kernel's four, in the site's order; the kernel's page stays the current one.
  it("links the site's own account pages after the kernel's four", async () => {
    page();
    const own = () => Promise.resolve({ default: () => <p>The site's page.</p> });
    const site = defineSite({
      routes: { public: [], member: [{ path: "/account/orders", lazy: own }, { path: "/account/downloads", lazy: own }] },
      accountPages: [
        { to: "/account/downloads", label: "Downloads" },
        { to: "/account/orders", label: "Orders" },
      ],
    });
    renderApp({ path: "/account", session: me, sitePages: site });
    expect(await screen.findByRole("heading", { level: 1, name: "Sign-in and security" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Your account" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual(["Profile", "Sign-in and security", "Notifications", "Activity", "Downloads", "Orders"]);
    expect(within(nav).getByRole("link", { name: "Downloads" })).toHaveAttribute("href", "/account/downloads");
    expect(within(nav).getByRole("link", { name: "Downloads" })).not.toHaveAttribute("aria-current");
    expect(within(nav).getByRole("link", { name: "Sign-in and security" })).toHaveAttribute("aria-current", "page");
  });

  // CodeRabbit on #246: the router matches case by case, so a pill must too, or the site's
  // /account/Profile would be marked current on the kernel's /account/profile.
  it("marks only the pill whose address matches, case by case", async () => {
    const own = () => Promise.resolve({ default: () => <p>The site's page.</p> });
    const site = defineSite({
      routes: { public: [], member: [{ path: "/account/Profile", lazy: own }] },
      accountPages: [{ to: "/account/Profile", label: "Public profile" }],
    });
    renderApp({ path: "/account/profile", session: me, sitePages: site });
    const nav = await screen.findByRole("navigation", { name: "Your account" });
    expect(within(nav).getByRole("link", { name: "Profile" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Public profile" })).not.toHaveAttribute("aria-current");
  });
});

describe("a card whose read failed", () => {
  it("says so with a way to try again, never an empty or switched-off state", async () => {
    page({
      "GET /api/auth/passkeys": problem(500, "kernel.unexpected"),
      "GET /api/auth/security": problem(500, "kernel.unexpected"),
      "GET /api/auth/sessions": problem(500, "kernel.unexpected"),
    });
    renderApp({ path: "/account", session: me });
    for (const [name, what] of [
      ["Passkeys", "Your passkeys couldn't be loaded."],
      ["Authenticator app", "Your authenticator app couldn't be loaded."],
      ["Signed-in devices", "Your signed-in devices couldn't be loaded."],
      ["Password", "Your password couldn't be loaded."],
    ] as const) {
      const shown = within(await card(name));
      expect(await shown.findByText(what)).toBeInTheDocument();
      expect(shown.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    }
    expect(screen.queryByText("No passkeys yet")).toBeNull();
    expect(screen.queryByRole("button", { name: "Set up" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Change password" })).toBeNull(); // nor a form for a password it may not have (CodeRabbit on #83)
  });
});

describe("passkeys", () => {
  it("lists them with when they were added and used", async () => {
    page({ "GET /api/auth/passkeys": passkeys("Laptop", "Phone") });
    renderApp({ path: "/account", session: me });
    const list = within(await card("Passkeys"));
    expect(await list.findByText("Laptop")).toBeInTheDocument();
    expect(list.getByText(/never used/)).toBeInTheDocument();
    expect(list.getByText(/last used/)).toBeInTheDocument();
    expect(list.getByRole("button", { name: "Rename Phone" })).toBeInTheDocument();
  });

  it("are renamed, and removed after asking", async () => {
    const { sent } = page({
      "GET /api/auth/passkeys": passkeys("Laptop"),
      "PATCH /api/auth/passkeys/p-0": { status: 200, body: { id: "p-0", name: "Work laptop", created_at: DAY, last_used_at: null } },
      "DELETE /api/auth/passkeys/p-0": ok204,
    });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await screen.findByRole("button", { name: "Rename Laptop" }));
    const naming = await screen.findByRole("dialog", { name: "Rename the passkey" });
    await userEvent.clear(within(naming).getByLabelText("Name"));
    await userEvent.click(within(naming).getByRole("button", { name: "Save" }));
    expect(within(naming).getByLabelText("Name")).toHaveAccessibleDescription(expect.stringContaining("1 to 80 characters") as string);
    await userEvent.type(within(naming).getByLabelText("Name"), "Work laptop");
    await userEvent.click(within(naming).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(await sent.find((request) => request.method === "PATCH")?.clone().json()).toEqual({ name: "Work laptop" });
    await userEvent.click(screen.getByRole("button", { name: "Remove Laptop" }));
    const asking = await screen.findByRole("dialog", { name: "Remove Laptop?" });
    expect(asking).toHaveTextContent("Every other device signed in to your account will be signed out.");
    await userEvent.click(within(asking).getByRole("button", { name: "Remove passkey" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "DELETE")).toBe(true);
    });
    expect(await screen.findByText("Passkey removed. Every other device is signed out.")).toBeInTheDocument();
  });

  it("are added through the browser, named after this device", async () => {
    class FakeCredential {
      constructor(
        readonly id: string,
        readonly rawId: ArrayBuffer,
        readonly response: object,
      ) {}
    }
    vi.stubGlobal("PublicKeyCredential", FakeCredential);
    vi.stubGlobal("navigator", {
      credentials: {
        create: () =>
          Promise.resolve(new FakeCredential("n", new Uint8Array([1]).buffer, { clientDataJSON: new Uint8Array([1]).buffer, attestationObject: new Uint8Array([2]).buffer })),
      },
    });
    const { sent } = page({
      "POST /api/auth/passkeys/register/start": {
        status: 200,
        body: { rp: { name: "S" }, user: { id: "AQ", name: "a", displayName: "a" }, challenge: "AQID", pubKeyCredParams: [{ type: "public-key", alg: -7 }] },
      },
      "POST /api/auth/passkeys/register/finish": { status: 201, body: { id: "p-9", name: "Chrome on Windows", created_at: DAY, last_used_at: null } },
    });
    renderApp({ path: "/account", session: me });
    await waitFor(() => {
      expect(sent.some((request) => request.url.endsWith("/api/auth/sessions"))).toBe(true);
    });
    await userEvent.click(await screen.findByRole("button", { name: "Add a passkey" }));
    const adding = await screen.findByRole("dialog", { name: "Add a passkey" });
    await waitFor(() => {
      expect(within(adding).getByLabelText("Name")).toHaveValue("Chrome on Windows");
    });
    await userEvent.click(within(adding).getByRole("button", { name: "Add passkey" }));
    expect(await screen.findByText(/Passkey added/)).toBeInTheDocument();
    expect(await sent.find((request) => request.url.endsWith("/register/start"))?.clone().json()).toEqual({ name: "Chrome on Windows" });
    expect(await sent.find((request) => request.url.endsWith("/register/finish"))?.clone().json()).toMatchObject({ id: "n", response: { attestationObject: "Ag" } });
  });

  it("say why one couldn't be added, in the dialog", async () => {
    vi.stubGlobal("PublicKeyCredential", vi.fn());
    vi.stubGlobal("navigator", { credentials: {} });
    page({ "POST /api/auth/passkeys/register/start": problem(403, "auth.email_unverified") });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await screen.findByRole("button", { name: "Add a passkey" }));
    const adding = await screen.findByRole("dialog", { name: "Add a passkey" });
    await userEvent.click(within(adding).getByRole("button", { name: "Add passkey" }));
    expect(await within(adding).findByRole("alert")).toHaveTextContent("Confirm your email first");
  });

  it("say so when the browser refuses to make one at once, and nothing when the person closes its prompt", async () => {
    const no = () => Promise.reject(new DOMException("No", "NotAllowedError"));
    vi.stubGlobal("PublicKeyCredential", vi.fn());
    vi.stubGlobal("navigator", { credentials: { create: no } });
    const { sent } = page({
      "POST /api/auth/passkeys/register/start": {
        status: 200,
        body: { rp: { name: "S" }, user: { id: "AQ", name: "a", displayName: "a" }, challenge: "AQID", pubKeyCredParams: [{ type: "public-key", alg: -7 }] },
      },
    });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await screen.findByRole("button", { name: "Add a passkey" }));
    const adding = await screen.findByRole("dialog", { name: "Add a passkey" });
    const add = within(adding).getByRole("button", { name: "Add passkey" });
    await userEvent.click(add);
    expect(await within(adding).findByRole("alert")).toHaveTextContent(
      "No passkey was made: your browser refused right away. This device may need a PIN, fingerprint or face set up first, or a password manager extension may be in the way. An authenticator app works too.",
    );
    vi.stubGlobal("navigator", { credentials: { create: afterAPrompt(no) } });
    await userEvent.click(add);
    await waitFor(() => {
      expect(within(adding).queryByRole("alert")).toBeNull();
    });
    expect(add).toBeEnabled();
    expect(adding).toBeInTheDocument();
    expect(sent.filter((request) => request.url.endsWith("/register/finish"))).toEqual([]);
  });

  it("can't be added in a browser without them", async () => {
    vi.stubGlobal("PublicKeyCredential", undefined);
    page();
    renderApp({ path: "/account", session: me });
    expect(await within(await card("Passkeys")).findByText("This browser can't make one.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a passkey" })).toBeNull();
  });
});

describe("the authenticator app", () => {
  it("is set up with its key and a code, then shows the recovery codes once", async () => {
    const { sent } = page({
      "POST /api/auth/totp/setup": { status: 200, body: { secret: "JBSWY3DPEHPK3PXP", otpauth_uri: "otpauth://totp/Site:ann?secret=JBSWY3DPEHPK3PXP" } },
      "POST /api/auth/totp/confirm": { status: 200, body: { recovery_codes: ["aaaa-bbbb", "cccc-dddd"] } },
    });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Set up" }));
    const setting = await screen.findByRole("dialog", { name: "Set up an authenticator app" });
    expect(await within(setting).findByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
    expect(within(setting).getByRole("link", { name: "Open in your authenticator app" })).toHaveAttribute("href", expect.stringMatching(/^otpauth:/) as string);
    await userEvent.type(within(setting).getByLabelText("Code from your app"), "12");
    await userEvent.click(within(setting).getByRole("button", { name: "Turn it on" }));
    expect(within(setting).getByRole("alert")).toHaveTextContent("Enter the 6 digits");
    await userEvent.clear(within(setting).getByLabelText("Code from your app"));
    await userEvent.type(within(setting).getByLabelText("Code from your app"), "123456");
    await userEvent.click(within(setting).getByRole("button", { name: "Turn it on" }));
    const saved = await screen.findByRole("dialog", { name: "Save your recovery codes" });
    expect(within(saved).getByRole("list", { name: "Your recovery codes" })).toHaveTextContent("aaaa-bbbb");
    await userEvent.click(within(saved).getByRole("button", { name: "I've saved them" }));
    expect(sent.filter((request) => request.url.endsWith("/totp/setup"))).toHaveLength(1);
    expect(await sent.find((request) => request.url.endsWith("/totp/confirm"))?.clone().json()).toEqual({ code: "123456" });
  });

  it("says a wrong code, and says why setup was refused", async () => {
    page({
      "POST /api/auth/totp/setup": { status: 200, body: { secret: "S", otpauth_uri: "otpauth://x" } },
      "POST /api/auth/totp/confirm": problem(401, "auth.invalid_second_factor"),
    });
    const { unmount } = renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Set up" }));
    const setting = await screen.findByRole("dialog", { name: "Set up an authenticator app" });
    await userEvent.type(await within(setting).findByLabelText("Code from your app"), "123456");
    await userEvent.click(within(setting).getByRole("button", { name: "Turn it on" }));
    expect(await within(setting).findByRole("alert")).toHaveTextContent("That code didn't match.");
    unmount();
    page({ "POST /api/auth/totp/setup": problem(403, "auth.email_unverified") });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Set up" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confirm your email first");
  });

  it("when on, shows since when and the codes left, makes new codes and is removed after asking", async () => {
    const { sent } = page({
      "GET /api/auth/security": security({ totp: { since: DAY }, recovery_codes_left: 7 }),
      "POST /api/auth/recovery-codes": { status: 200, body: { recovery_codes: ["eeee-ffff"] } },
      "DELETE /api/auth/totp": ok204,
    });
    renderApp({ path: "/account", session: me });
    const app = await card("Authenticator app");
    // VM Website's AC7: On's dot in the info tone (VOLT on Vibrant Mindz).
    expect(await within(app).findByText("On")).toHaveClass("mf-pill", "mf-pill--info");
    expect(within(app).getByText(/7 of 10 left/)).toBeInTheDocument();
    await userEvent.click(within(app).getByRole("button", { name: "Make new codes" }));
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Make new recovery codes?" })).getByRole("button", { name: "Make new codes" }));
    const shown = await screen.findByRole("dialog", { name: "Save your new recovery codes" });
    expect(shown).toHaveTextContent("eeee-ffff");
    await userEvent.click(within(shown).getByRole("button", { name: "I've saved them" }));
    await userEvent.click(within(app).getByRole("button", { name: "Remove the authenticator app" }));
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Remove your authenticator app?" })).getByRole("button", { name: "Remove app" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "DELETE" && request.url.endsWith("/api/auth/totp"))).toBe(true);
    });
  });
});

describe("a dialog issuing codes", () => {
  it("can't be closed while new recovery codes are on their way, so none is lost (CodeRabbit on #83)", async () => {
    let release: () => void = () => undefined;
    page({ "GET /api/auth/security": security({ totp: { since: DAY }, recovery_codes_left: 3 }) });
    const base = globalThis.fetch;
    vi.stubGlobal("fetch", (request: Request) =>
      new URL(request.url).pathname === "/api/auth/recovery-codes"
        ? new Promise<Response>((resolve) => {
            release = () => {
              resolve(new Response(JSON.stringify({ recovery_codes: ["gggg-hhhh"] }), { status: 200, headers: { "content-type": "application/json" } }));
            };
          })
        : base(request),
    );
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Make new codes" }));
    const asking = await screen.findByRole("dialog", { name: "Make new recovery codes?" });
    await userEvent.click(within(asking).getByRole("button", { name: "Make new codes" }));
    expect(within(asking).getByRole("button", { name: "Cancel" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Make new recovery codes?" })).toBeInTheDocument();
    release();
    expect(await screen.findByRole("dialog", { name: "Save your new recovery codes" })).toHaveTextContent("gggg-hhhh");
  });

  it("lets the app's setup be closed while its key is still coming, before any code is sent (CodeRabbit on #83)", async () => {
    page();
    const base = globalThis.fetch;
    vi.stubGlobal("fetch", (request: Request) =>
      new URL(request.url).pathname === "/api/auth/totp/setup" ? new Promise<Response>(() => undefined) : base(request),
    );
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Set up" }));
    const setting = await screen.findByRole("dialog", { name: "Set up an authenticator app" });
    expect(within(setting).getByRole("button", { name: "Cancel" })).toBeEnabled();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("holds the app's setup open while its code is checked", async () => {
    let release: () => void = () => undefined;
    page({ "POST /api/auth/totp/setup": { status: 200, body: { secret: "S", otpauth_uri: "otpauth://totp/x?secret=S" } } });
    const base = globalThis.fetch;
    vi.stubGlobal("fetch", (request: Request) =>
      new URL(request.url).pathname === "/api/auth/totp/confirm"
        ? new Promise<Response>((resolve) => {
            release = () => {
              resolve(new Response(JSON.stringify({ recovery_codes: ["iiii-jjjj"] }), { status: 200, headers: { "content-type": "application/json" } }));
            };
          })
        : base(request),
    );
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Authenticator app")).findByRole("button", { name: "Set up" }));
    const setting = await screen.findByRole("dialog", { name: "Set up an authenticator app" });
    await userEvent.type(await within(setting).findByLabelText("Code from your app"), "123456");
    await userEvent.click(within(setting).getByRole("button", { name: "Turn it on" }));
    expect(within(setting).getByRole("button", { name: "Cancel" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Set up an authenticator app" })).toBeInTheDocument();
    release();
    expect(await screen.findByRole("dialog", { name: "Save your recovery codes" })).toHaveTextContent("iiii-jjjj");
  });
});

describe("the password", () => {
  it("is changed with the current one, each refusal on its field", async () => {
    let tries = 0;
    const { sent } = page({
      "POST /api/auth/password/change": () => {
        tries += 1;
        if (tries === 1) return problem(401, "auth.invalid_credentials");
        if (tries === 2) return problem(422, "auth.password_rejected");
        return { status: 200, body: { status: "password_changed" } };
      },
    });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await within(await card("Password")).findByRole("button", { name: "Change password" }));
    const changing = await screen.findByRole("dialog", { name: "Change your password" });
    await userEvent.click(within(changing).getByRole("button", { name: "Change password" }));
    expect(within(changing).getByLabelText("Current password")).toHaveAccessibleDescription("Enter your current password.");
    await userEvent.type(within(changing).getByLabelText("Current password"), "old one");
    await userEvent.type(within(changing).getByLabelText("New password"), "copper heron valley");
    await userEvent.click(within(changing).getByRole("button", { name: "Change password" }));
    await waitFor(() => {
      expect(within(changing).getByLabelText("Current password")).toHaveAccessibleDescription("That isn't your current password.");
    });
    await userEvent.click(within(changing).getByRole("button", { name: "Change password" }));
    await waitFor(() => {
      expect(within(changing).getByLabelText("New password")).toHaveAccessibleDescription(expect.stringContaining("Refused.") as string);
    });
    await userEvent.click(within(changing).getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("Password changed. Every other device is signed out.")).toBeInTheDocument();
    expect(await sent.find((request) => request.url.endsWith("/password/change"))?.clone().json()).toEqual({
      current_password: "old one",
      new_password: "copper heron valley",
    });
  });

  it("is set by a reset link when the account has none", async () => {
    page({ "GET /api/auth/security": security({ password: false }) });
    renderApp({ path: "/account", session: me });
    expect(await within(await card("Password")).findByRole("link", { name: "Set a password" })).toHaveAttribute("href", "/forgot-password");
  });
});

describe("the email", () => {
  it("is changed by a link to the new address", async () => {
    const { sent } = page({ "POST /api/auth/email/change": { status: 202, body: { status: "check_email" } } });
    renderApp({ path: "/account", session: me });
    const email = await card("Email");
    expect(within(email).getByText("ann@mechframe.test")).toBeInTheDocument();
    expect(within(email).getByText("Confirmed")).toBeInTheDocument();
    await userEvent.click(within(email).getByRole("button", { name: "Change email" }));
    const changing = await screen.findByRole("dialog", { name: "Change your email" });
    await userEvent.type(within(changing).getByLabelText("New email"), "ANN@mechframe.test");
    await userEvent.click(within(changing).getByRole("button", { name: "Send link" }));
    expect(within(changing).getByRole("alert")).toHaveTextContent("other than the one you have");
    await userEvent.clear(within(changing).getByLabelText("New email"));
    await userEvent.type(within(changing).getByLabelText("New email"), "new@mechframe.test");
    await userEvent.click(within(changing).getByRole("button", { name: "Send link" }));
    expect(await screen.findByRole("dialog", { name: "Check your new address" })).toHaveTextContent("We sent a link to new@mechframe.test.");
    expect(await sent.find((request) => request.url.endsWith("/email/change"))?.clone().json()).toEqual({ email: "new@mechframe.test" });
  });

  it("not yet confirmed, can ask for a new link", async () => {
    const { sent } = page({ "POST /api/auth/verify-email/resend": { status: 202, body: { status: "check_email" } } });
    renderApp({ path: "/account", session: { ...me, verified: false } });
    const email = await card("Email");
    expect(within(email).getByText(/Not confirmed yet/)).toBeInTheDocument();
    await userEvent.click(within(email).getByRole("button", { name: "Send a new link" }));
    expect(await screen.findByText(/A new link is on its way/)).toBeInTheDocument();
    expect(sent.some((request) => request.url.endsWith("/verify-email/resend"))).toBe(true);
  });
});

describe("your data", () => {
  it("is asked for once and comes by email", async () => {
    const { sent } = page({ "POST /api/auth/account/export": { status: 202, body: { id: "e-1", status: "queued" } } });
    renderApp({ path: "/account", session: me });
    const data = await card("Your data");
    expect(within(data).getByText(/We email you a link once it's made/)).toBeInTheDocument();
    await userEvent.click(within(data).getByRole("button", { name: "Email me a copy" }));
    expect(await screen.findByText(/We're making your copy/)).toBeInTheDocument();
    expect(within(data).getByText(/On its way to your email/)).toBeInTheDocument();
    expect(within(data).getByRole("button", { name: "Email me a copy" })).toBeDisabled();
    expect(sent.filter((request) => request.url.endsWith("/account/export"))).toHaveLength(1);
  });

  it("says why when it was asked within the hour, or the site keeps no files", async () => {
    page({ "POST /api/auth/account/export": problem(429, "kernel.rate_limited") });
    const { unmount } = renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Your data")).getByRole("button", { name: "Email me a copy" }));
    expect(await screen.findByText(/You asked within the last hour/)).toBeInTheDocument();
    expect(within(await card("Your data")).getByRole("button", { name: "Email me a copy" })).toBeEnabled();
    unmount();
    page({ "POST /api/auth/account/export": problem(503, "kernel.storage_off") });
    renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Your data")).getByRole("button", { name: "Email me a copy" }));
    expect(await screen.findByText("This site can't make copies of your data yet.")).toBeInTheDocument();
  });
});

describe("the signed-in devices", () => {
  it("show this one first with its place, and each other with when it was last seen", async () => {
    page();
    renderApp({ path: "/account", session: me });
    const list = within(await card("Signed-in devices"));
    expect(await list.findByText("This device")).toBeInTheDocument();
    expect(list.getByText("Chrome on Windows, Boston, US")).toBeInTheDocument();
    // VM Website's AC7: Now's dot in the accent (FIRE on Vibrant Mindz).
    expect(list.getByText("Now")).toHaveClass("mf-pill", "mf-pill--accent");
    expect(list.getByText("Safari on iPhone")).toBeInTheDocument();
    expect(list.getByText(/Last active/)).toBeInTheDocument();
  });

  it("sign one out, or every other", async () => {
    const { sent } = page({ "DELETE /api/auth/sessions/s-2": ok204, "POST /api/auth/sessions/sign-out-others": ok204 });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await screen.findByRole("button", { name: "Sign out Safari on iPhone" }));
    expect(await screen.findByText("Safari on iPhone is signed out.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sign out everywhere else" }));
    expect(await screen.findByText("Every other device is signed out.")).toBeInTheDocument();
    expect(sent.filter((request) => request.method !== "GET").map((request) => new URL(request.url).pathname)).toEqual([
      "/api/auth/sessions/s-2",
      "/api/auth/sessions/sign-out-others",
    ]);
  });

  it("come in pages, the next shown on asking (SPEC 7; CodeRabbit on #83)", async () => {
    const { sent } = page({
      "GET /api/auth/sessions": (request) =>
        new URL(request.url).searchParams.get("cursor") === "c-1"
          ? {
              status: 200,
              body: {
                items: [{ id: "s-3", device_label: "Firefox on Linux", location: null, started_at: DAY, last_seen_at: DAY, current: false }],
                next_cursor: null,
              },
            }
          : { status: 200, body: { ...devices.body, next_cursor: "c-1" } },
    });
    renderApp({ path: "/account", session: me });
    const list = within(await card("Signed-in devices"));
    await userEvent.click(await list.findByRole("button", { name: "Show more devices" }));
    expect(await list.findByText("Firefox on Linux")).toBeInTheDocument();
    expect(list.getByText("Safari on iPhone")).toBeInTheDocument();
    expect(list.queryByRole("button", { name: "Show more devices" })).toBeNull();
    expect(sent.some((request) => new URL(request.url).searchParams.get("cursor") === "c-1")).toBe(true);
  });

  it("say a refusal as a note", async () => {
    page({ "DELETE /api/auth/sessions/s-2": problem(404, "auth.session_not_found") });
    renderApp({ path: "/account", session: me });
    await userEvent.click(await screen.findByRole("button", { name: "Sign out Safari on iPhone" }));
    expect(await screen.findByText("That device was signed out already.")).toBeInTheDocument();
  });
});

describe("deleting the account", () => {
  const scheduled = { status: 202, body: { status: "deletion_scheduled", at: "2026-12-24T15:00:00+00:00" } };

  it("says what happens, then goes home naming the date, signed out", async () => {
    const { sent } = page({ "POST /api/auth/account/delete": scheduled, "GET /api/auth/session": { status: 200, body: { user: null } } });
    const { router, queryClient } = renderApp({ path: "/account", session: me });
    const deleting = await card("Delete account");
    expect(within(deleting).getByText("Closes your account for good. We ask you to sign in again first.")).toBeInTheDocument();
    await userEvent.click(within(deleting).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    expect(within(dialog).getByText(/signed out now, this one too/)).toBeInTheDocument();
    expect(within(dialog).getByText(/go in 14 days/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Signing in before then keeps your account/)).toBeInTheDocument();
    expect(within(dialog).getByText(/ask for it first/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete my account" }));
    expect(await screen.findByText(/Your account will be deleted on December 24, 2026\. Sign in before then to keep it\./)).toBeInTheDocument();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    await waitFor(() => {
      expect(queryClient.getQueryData(["kernel", "session"])).toBeNull();
    });
    expect(sent.filter((request) => request.url.endsWith("/account/delete"))).toHaveLength(1);
  });

  it("tells the site's last owner why, and stays", async () => {
    page({ "POST /api/auth/account/delete": problem(409, "auth.last_owner") });
    const { router } = renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Delete account")).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete my account" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("You're the site's last owner. Make someone else an owner first, then ask again.");
    expect(router.state.location.pathname).toBe("/account");
  });

  it("sends the person to ask for a copy first", async () => {
    const { sent } = page();
    renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Delete account")).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Ask for a copy first" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(within(await card("Your data")).getByRole("button", { name: "Email me a copy" })).toHaveFocus();
    expect(sent.some((request) => request.url.endsWith("/account/delete"))).toBe(false);
  });

  // CodeRabbit on #241: a disabled button takes no focus.
  it("sends the person to Your data even once a copy is on its way", async () => {
    page({ "POST /api/auth/account/export": { status: 202, body: { id: "e-1", status: "queued" } } });
    renderApp({ path: "/account", session: me });
    const data = await card("Your data");
    await userEvent.click(within(data).getByRole("button", { name: "Email me a copy" }));
    await waitFor(() => {
      expect(within(data).getByRole("button", { name: "Email me a copy" })).toBeDisabled();
    });
    await userEvent.click(within(await card("Delete account")).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Ask for a copy first" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(within(await card("Your data")).getByRole("heading", { name: "Your data" })).toHaveFocus();
  });

  // CodeRabbit on #241: put away, the dialog would look cancelled while the request goes on.
  it("can't be put away while the request is on its way", async () => {
    page({ "GET /api/auth/session": { status: 200, body: { user: null } } });
    const routed = globalThis.fetch;
    let answer = () => {};
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
      const request = new Request(input, init);
      if (request.method === "POST" && request.url.endsWith("/account/delete")) {
        return new Promise<Response>((resolve) => {
          answer = () => {
            resolve(new Response(JSON.stringify(scheduled.body), { status: 202, headers: { "Content-Type": "application/json" } }));
          };
        });
      }
      return routed(input, init);
    });
    const { router } = renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Delete account")).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete my account" }));
    await waitFor(() => {
      expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeDisabled();
    });
    expect(within(dialog).getByRole("button", { name: "Ask for a copy first" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Delete your account?" })).toBeInTheDocument();
    answer();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
  });

  // CodeRabbit on #241: the answer itself says this session is over.
  it("forgets the session even when it can't be read again", async () => {
    page({ "POST /api/auth/account/delete": scheduled, "GET /api/auth/session": { status: 500, body: {} } });
    const { router, queryClient } = renderApp({ path: "/account", session: me });
    await userEvent.click(within(await card("Delete account")).getByRole("button", { name: "Delete account" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete your account?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete my account" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    await waitFor(() => {
      expect(queryClient.getQueryData(["kernel", "session"])).toBeNull();
    });
  });
});