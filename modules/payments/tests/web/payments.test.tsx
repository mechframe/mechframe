/**
 * payments' web (`dev plans/contracts/marketplace.md` §2 A, §8 1 and 4): the page
 * not connected, Connect Stripe's dialog (the key's permissions, the webhook's
 * address, a key Stripe refuses, then one it takes), `?connect` opening it, the
 * steps' count, Open it waiting for steps 1 to 4, the notices' check, and the
 * money settings saved at the page's version. Every answer comes from a fetch
 * that answers by method and path.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel, testUser } from "@/kernel/testing";

import type { PaymentsPage, Step } from "../../web/api";
import payments from "../../web/module.web";
import AdminPayments from "../../web/pages/AdminPayments";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const PAGE = "/api/payments/admin/payments";
const STRIPE = "/api/payments/admin/payments/stripe";
const MONEY = "/api/payments/admin/payments/settings";
const KEY = "rk_test_" + "aKeyForTheWebTests0001";
const SECRET = "whsec_" + "aSigningSecretForTheWebTests";

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const found = answers[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "content-type": type },
      });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function problem(status: number, code: string, detail: string, errors?: Record<string, string[]>): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...(errors ? { errors } : {}) } };
}

const sentTo = (sent: Request[], method: string, path: string) =>
  sent.filter((request) => request.method === method && new URL(request.url).pathname === path);

function steps(done: number): Step[] {
  return (["connect", "test_order", "notices", "details", "open"] as const).map((key, index) => ({ key, done: index < done }));
}

function view(over: Partial<PaymentsPage> = {}): PaymentsPage {
  return {
    connected: false,
    unreadable: false,
    mode: null,
    key_hint: null,
    webhook_url: "https://site.test/api/payments/webhooks/stripe",
    events: ["checkout.session.completed", "checkout.session.expired", "charge.refunded", "refund.updated", "refund.failed"],
    open: false,
    currency: "usd",
    currency_fixed: false,
    collect_tax: false,
    seller_name: "",
    seller_address: "",
    policies_url: "",
    version: 4,
    steps: steps(0),
    last_event: null,
    ...over,
  };
}

const CONNECTED = view({ connected: true, mode: "test", key_hint: "0001", steps: steps(1) });
const owner = testUser({ roles: ["member", "owner"], second_factor: true, permissions: ["payments.settings.manage"] });

describe("the Payments page", () => {
  it("says the Marketplace can't take payments until Stripe is connected", async () => {
    routed({ [`GET ${PAGE}`]: { status: 200, body: view() } });
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    expect(await screen.findByText("The Marketplace can't take payments yet")).toBeInTheDocument();
    expect(screen.getByText("0 of 5 done")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Steps done" })).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByText("Not connected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open it" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Check" })).toBeDisabled();
  });

  it("connects Stripe once it takes the key, and shows a refusal by its field", async () => {
    let tries = 0;
    const sent = routed({
      [`GET ${PAGE}`]: { status: 200, body: view() },
      [`PUT ${STRIPE}`]: () => {
        tries += 1;
        return tries === 1
          ? problem(422, "payments.key_refused", "Stripe doesn't accept this key. Copy it again from Stripe's Developers page.")
          : { status: 200, body: CONNECTED };
      },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    const step = (await screen.findByText("Connect your Stripe account")).closest("li");
    if (!step) throw new Error("No step 1.");
    await user.click(within(step).getByRole("button", { name: "Connect Stripe" }));
    const dialog = await screen.findByRole("dialog", { name: "Connect Stripe" });
    const permissions = within(dialog).getByRole("list", { name: "The key's permissions" });
    expect(within(permissions).getByText("Checkout Sessions")).toBeInTheDocument();
    expect(within(permissions).getByText("Webhook Endpoints")).toBeInTheDocument();
    expect(within(dialog).getByText("https://site.test/api/payments/webhooks/stripe")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Restricted key"), KEY);
    await user.type(within(dialog).getByLabelText("Signing secret"), SECRET);
    await user.click(within(dialog).getByRole("button", { name: "Connect Stripe" }));
    expect(await within(dialog).findByText(/Stripe doesn't accept this key/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Connect Stripe" }));
    expect(await screen.findByText("Stripe is connected in test mode.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    const [first] = sentTo(sent, "PUT", STRIPE);
    expect(await first?.json()).toEqual({ secret_key: KEY, webhook_secret: SECRET });
  });

  it("says to choose Snapshot, and lists the one permission refunds need (PY14 and PY15)", async () => {
    routed({
      [`GET ${PAGE}`]: { status: 200, body: view() },
      [`PUT ${STRIPE}`]: problem(422, "payments.key_refused", "Stripe accepts this key, but it can't make refunds."),
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments?connect" });
    const dialog = await screen.findByRole("dialog", { name: "Connect Stripe" });
    expect(within(dialog).getByText("Snapshot")).toBeInTheDocument();
    expect(dialog).toHaveTextContent("Choose Snapshot, not Thin");
    const rows = within(within(dialog).getByRole("list", { name: "The key's permissions" }))
      .getAllByRole("listitem")
      .map((row) => Array.from(row.children, (part) => part.textContent));
    expect(rows).toEqual([
      ["Checkout Sessions", "Write"],
      ["Charges and refunds", "Write"],
      ["PaymentIntents", "Read"],
      ["Shipping Rates", "Read"],
      ["Webhook Endpoints", "Read"],
    ]);
    await user.type(within(dialog).getByLabelText("Restricted key"), KEY);
    await user.type(within(dialog).getByLabelText("Signing secret"), SECRET);
    await user.click(within(dialog).getByRole("button", { name: "Connect Stripe" }));
    expect(await within(dialog).findByText(/it can't make refunds/)).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Restricted key")).toHaveAttribute("aria-invalid", "true");
  });

  it("opens Connect Stripe from the banner's address", async () => {
    routed({ [`GET ${PAGE}`]: { status: 200, body: view() } });
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments?connect" });
    expect(await screen.findByRole("dialog", { name: "Connect Stripe" })).toBeInTheDocument();
  });

  it("shows the key's mode and ending, never the key, and opens once steps 1 to 4 are done", async () => {
    const ready = view({ ...CONNECTED, steps: steps(4), seller_name: "Vibrant Mindz", seller_address: "Boston" });
    const sent = routed({
      [`GET ${PAGE}`]: { status: 200, body: ready },
      [`PUT ${MONEY}`]: { status: 200, body: { ...ready, open: true, steps: steps(5) } },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    expect(await screen.findByText("Test mode")).toBeInTheDocument();
    expect(screen.getByText(/Key ending 0001/)).toBeInTheDocument();
    expect(screen.getByText("The Marketplace isn't open yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open it" }));
    expect(await screen.findByText("The Marketplace is open.")).toBeInTheDocument();
    const [put] = sentTo(sent, "PUT", MONEY);
    expect(await put?.json()).toEqual({ version: 4, changes: { open: true } });
  });

  it("says a live key's order charges a real card, in the banner, the step and its button", async () => {
    routed({ [`GET ${PAGE}`]: { status: 200, body: view({ ...CONNECTED, mode: "live" }) } });
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    expect(
      await screen.findByText(
        `It shows "Opening soon", and only you can check out. Your Stripe key is live, so an order charges a real card. Open it once every step is done.`,
      ),
    ).toBeInTheDocument();
    const step = screen.getByText("Check that real payments work").closest("li");
    if (!step) throw new Error("No step 2.");
    expect(step).toHaveTextContent(
      "Buy something with a real card, end to end, and see the order and the email arrive. Then refund it: Stripe keeps its processing fee. Until the Marketplace opens, only you can check out.",
    );
    expect(within(step).getByRole("link", { name: "Place a real order" })).toHaveAttribute("href", "/");
    expect(document.body).not.toHaveTextContent(/test order|test payments|test mode/i);
  });

  it.each([
    ["a test key", CONNECTED],
    ["no key yet", view()],
  ])("keeps the test order's words with %s", async (_with, body) => {
    routed({ [`GET ${PAGE}`]: { status: 200, body } });
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    const step = (await screen.findByText("Check that test payments work")).closest("li");
    if (!step) throw new Error("No step 2.");
    expect(step).toHaveTextContent("Buy something in test mode, end to end, and see the order and the email arrive.");
    expect(within(step).getByRole("link", { name: "Run a test order" })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/real card|real order|real payments/i);
  });

  it("says what the notices' check found, with this site's address", async () => {
    routed({
      [`GET ${PAGE}`]: { status: 200, body: CONNECTED },
      [`POST ${PAGE}/check`]: {
        status: 200,
        body: {
          ok: false,
          webhook_url: "https://site.test/api/payments/webhooks/stripe",
          problem: "The endpoint at this site's address doesn't send charge.refunded.",
          missing: ["charge.refunded"],
        },
      },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    await user.click(await screen.findByRole("button", { name: "Check" }));
    expect(await screen.findByText(/doesn't send charge\.refunded\. The address: https:\/\/site\.test/)).toBeInTheDocument();
  });

  it("saves a money setting at the page's version, and keeps a fixed currency", async () => {
    const sent = routed({
      [`GET ${PAGE}`]: { status: 200, body: { ...CONNECTED, currency_fixed: true } },
      [`PUT ${MONEY}`]: { status: 200, body: { ...CONNECTED, currency_fixed: true, collect_tax: true } },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    expect(await screen.findByLabelText("Currency")).toBeDisabled();
    expect(screen.getByText("Fixed once a checkout has been made in it.")).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Sales tax" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    const [put] = sentTo(sent, "PUT", MONEY);
    expect(await put?.json()).toEqual({ version: 4, changes: { collect_tax: true } });
  });

  it("keeps a dialog open while its request is out, Escape and Cancel included", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [`GET ${PAGE}`]: { status: 200, body: view() },
      [`PUT ${STRIPE}`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments?connect" });
    const dialog = await screen.findByRole("dialog", { name: "Connect Stripe" });
    await user.type(within(dialog).getByLabelText("Restricted key"), KEY);
    await user.type(within(dialog).getByLabelText("Signing secret"), SECRET);
    await user.click(within(dialog).getByRole("button", { name: "Connect Stripe" }));
    expect(await within(dialog).findByRole("button", { name: "Checking with Stripe…" })).toBeDisabled();
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeDisabled();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.getByRole("dialog", { name: "Connect Stripe" })).toBeInTheDocument();
    answer({ status: 200, body: CONNECTED });
    expect(await screen.findByText("Stripe is connected in test mode.")).toBeInTheDocument();
    // Opened by `?connect`, it closes as the address drops it: a navigation, a moment later.
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("reads the page again after a details conflict, keeping what was typed", async () => {
    let reads = 0;
    let saves = 0;
    const sent = routed({
      [`GET ${PAGE}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? CONNECTED : { ...CONNECTED, version: 5 } };
      },
      [`PUT ${MONEY}`]: () => {
        saves += 1;
        return saves === 1
          ? problem(409, "kernel.settings_conflict", "These settings changed since you opened them.")
          : { status: 200, body: { ...CONNECTED, version: 6, seller_name: "Vibrant Mindz", seller_address: "Boston", steps: steps(2) } };
      },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    await user.click(await screen.findByRole("button", { name: "Add details" }));
    const dialog = await screen.findByRole("dialog", { name: "Your business details" });
    await user.type(within(dialog).getByLabelText("Business name"), "Vibrant Mindz");
    await user.type(within(dialog).getByLabelText("Business address"), "Boston");
    await user.click(within(dialog).getByRole("button", { name: "Save the details" }));
    expect(await screen.findByText(/Someone else changed these settings meanwhile/)).toBeInTheDocument();
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    expect(within(dialog).getByLabelText("Business name")).toHaveValue("Vibrant Mindz");
    await user.click(within(dialog).getByRole("button", { name: "Save the details" }));
    expect(await screen.findByText("Your business details are saved.")).toBeInTheDocument();
    const [first, second] = sentTo(sent, "PUT", MONEY);
    expect(((await first?.json()) as { version: number }).version).toBe(4);
    expect(((await second?.json()) as { version: number }).version).toBe(5);
  });

  it("holds a details save until the page is read again, and offers the read again when it fails", async () => {
    let reads = 0;
    let saves = 0;
    let answer: (value: Answer) => void = () => undefined;
    const sent = routed({
      [`GET ${PAGE}`]: () => {
        reads += 1;
        if (reads === 1) return { status: 200, body: CONNECTED };
        if (reads === 2)
          return new Promise<Answer>((resolve) => {
            answer = resolve;
          });
        return { status: 200, body: { ...CONNECTED, version: 5 } };
      },
      [`PUT ${MONEY}`]: () => {
        saves += 1;
        return saves === 1
          ? problem(409, "kernel.settings_conflict", "These settings changed since you opened them.")
          : { status: 200, body: { ...CONNECTED, version: 6, seller_name: "Vibrant Mindz", seller_address: "Boston", steps: steps(2) } };
      },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    await user.click(await screen.findByRole("button", { name: "Add details" }));
    const dialog = await screen.findByRole("dialog", { name: "Your business details" });
    await user.type(within(dialog).getByLabelText("Business name"), "Vibrant Mindz");
    await user.type(within(dialog).getByLabelText("Business address"), "Boston");
    await user.click(within(dialog).getByRole("button", { name: "Save the details" }));
    expect(await within(dialog).findByRole("button", { name: "Reading the settings again…" })).toBeDisabled();
    answer(problem(503, "kernel.unavailable", "Down for a moment."));
    expect(await screen.findByText(/couldn't be read again/)).toBeInTheDocument();
    expect(screen.queryByText(/Save again to keep yours/)).toBeNull();
    // Reading again saves nothing, so an emptied required field doesn't hold it.
    await user.clear(within(dialog).getByLabelText("Business name"));
    await user.click(await within(dialog).findByRole("button", { name: "Read the settings again" }));
    await waitFor(() => {
      expect(reads).toBe(3);
    });
    await user.type(within(dialog).getByLabelText("Business name"), "Vibrant Mindz");
    await user.click(await within(dialog).findByRole("button", { name: "Save the details" }));
    expect(await screen.findByText("Your business details are saved.")).toBeInTheDocument();
    const puts = sentTo(sent, "PUT", MONEY);
    expect(puts).toHaveLength(2);
    expect(((await puts[1]?.json()) as { version: number }).version).toBe(5);
  });

  it("says a money conflict's page couldn't be read again, rather than that it shows theirs", async () => {
    let reads = 0;
    routed({
      [`GET ${PAGE}`]: () => {
        reads += 1;
        return reads === 1 ? { status: 200, body: CONNECTED } : problem(503, "kernel.unavailable", "Down for a moment.");
      },
      [`PUT ${MONEY}`]: problem(409, "kernel.settings_conflict", "These settings changed since you opened them."),
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    await user.click(await screen.findByRole("switch", { name: "Sales tax" }));
    expect(await screen.findByText(/couldn't read them/)).toBeInTheDocument();
    expect(screen.queryByText(/The page shows theirs now/)).toBeNull();
  });

  it("keeps showing a save when the page can't be read again after it", async () => {
    let reads = 0;
    routed({
      [`GET ${PAGE}`]: () => {
        reads += 1;
        return reads === 1 ? { status: 200, body: CONNECTED } : problem(503, "kernel.unavailable", "Down for a moment.");
      },
      [`PUT ${MONEY}`]: { status: 200, body: { ...CONNECTED, collect_tax: true, version: 5 } },
    });
    const user = userEvent.setup();
    renderWithKernel(<AdminPayments />, { session: owner, path: "/admin/payments" });
    const tax = await screen.findByRole("switch", { name: "Sales tax" });
    expect(tax).not.toBeChecked();
    await user.click(tax);
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(screen.getByRole("switch", { name: "Sales tax" })).toBeChecked();
  });

  it("is the owner's page under Marketplace", () => {
    expect(payments.slots?.["nav.admin"]).toEqual([
      { label: "Payments", to: "/admin/payments", section: "Marketplace", icon: "shop", permission: "payments.settings.manage" },
    ]);
    expect(payments.routes.admin.map((route) => [route.path, route.permission])).toEqual([["/admin/payments", "payments.settings.manage"]]);
  });
});
