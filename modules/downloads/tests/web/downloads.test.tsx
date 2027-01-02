/**
 * downloads' web (`dev plans/contracts/marketplace.md` §2 C): the account's
 * Downloads, the page an emailed key opens, and "Resend download links" on a
 * paid order. Download asks the site for a fresh link (spending a use) and sends
 * the browser there; a refusal says why, in the board's words.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { OrderActionParts, SESSION_KEY, useSlot } from "@/kernel";
import { renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import AccountDownloads from "../../web/AccountDownloads";
import { LOST, MANAGE_ACCESS, MANAGE_FILES, ON_HOLD, browser, described, size, usesLeft } from "../../web/api";
import downloads from "../../web/module.web";
import KeyPage from "../../web/pages/KeyPage";
import AdminDownloads from "../../web/pages/AdminDownloads";
import ResendLinks from "../../web/ResendLinks";

/** The bucket behind the browser's XMLHttpRequest: a PUT lands at once, or once `until` does, after `drops` that are cut off. */
class Bucket {
  static puts: string[] = [];
  static drops = 0;
  static until: Promise<void> | null = null;
  upload: { onprogress: (() => void) | null } = { onprogress: null };
  status = 0;
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  url = "";
  open(_method: string, url: string) {
    this.url = url;
  }
  setRequestHeader() {
    return undefined;
  }
  send() {
    Bucket.puts.push(this.url);
    void (Bucket.until ?? Promise.resolve()).then(() => {
      if (Bucket.drops > 0) {
        Bucket.drops -= 1;
        this.onerror?.();
      } else {
        this.status = 200;
        this.onload?.();
      }
    });
  }
  abort() {
    this.onabort?.();
  }
}

beforeEach(() => {
  Bucket.puts = [];
  Bucket.drops = 0;
  Bucket.until = null;
  vi.stubGlobal("XMLHttpRequest", Bucket);
});

const FILE = "11111111-1111-4111-8111-111111111111";
const KEY = "k".repeat(32);
// Noon on March 3 where the test runs: the date drawn is the viewer's own, in any time zone.
const BOUGHT = new Date(2026, 2, 3, 12).toISOString();

type Answer = { status: number; body: unknown };

/** A request no test answered: each test ends with none. */
const unexpected: string[] = [];

function serve(routes: Record<string, Answer | Answer[]>, held: Record<string, Promise<void>> = {}) {
  const asked: { method: string; path: string; query: string; body: unknown }[] = [];
  const fetch = vi.fn(async (request: Request) => {
    const { pathname: path, search: query } = new URL(request.url);
    const text = request.method === "GET" ? "" : await request.text();
    asked.push({ method: request.method, path, query, body: text ? (JSON.parse(text) as unknown) : null });
    const found = routes[`${request.method} ${path}`];
    const answer = Array.isArray(found) ? (found.length > 1 ? found.shift() : found[0]) : found;
    if (!answer) {
      unexpected.push(`${request.method} ${path}`);
      return new Response(JSON.stringify({ code: "kernel.not_found", title: "Not found", status: 404, detail: "" }), { status: 404 });
    }
    await held[`${request.method} ${path}`];
    return new Response(JSON.stringify(answer.body), {
      status: answer.status,
      headers: { "content-type": answer.status >= 400 ? "application/problem+json" : "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetch);
  return asked;
}

function problem(status: number, code: string, detail = "", extra: Record<string, unknown> = {}) {
  return { status, body: { type: "about:blank", title: "Refused", status, detail, code, ...extra } };
}

const went: string[] = [];
const go = browser.go;

beforeEach(() => {
  went.length = 0;
  unexpected.length = 0;
  browser.go = (url) => {
    went.push(url);
  };
});

afterEach(() => {
  browser.go = go;
  vi.unstubAllGlobals();
  expect(unexpected, "requests no fixture answered").toEqual([]);
});

describe("the words", () => {
  it("says a size, what a file is and how many downloads are left, as the boards do", () => {
    expect(size(900)).toBe("900 bytes");
    expect(size(48 * 1024 ** 2)).toBe("48 MB");
    expect(size(1.25 * 1024 ** 3)).toBe("1.3 GB");
    // Given by another module, such as a printed code: nobody bought it.
    expect(described({ kind: "audio", bytes: 2048, bought_at: BOUGHT, order_number: null })).toMatch(/^Audio, 2\.0 KB\. Yours since [A-Z][a-z]+ \d+, \d{4}\.$/);
    expect(described({ kind: "video", bytes: 1.25 * 1024 ** 3, bought_at: BOUGHT, order_number: 1001 })).toBe(
      "Video, 1.3 GB. Bought March 3, 2026, order 1001.",
    );
    expect(usesLeft({ uses: 2, uses_left: 3 })).toBe("3 of 5 downloads left");
    expect(usesLeft({ uses: 5, uses_left: 0 })).toBe("No downloads left");
  });
});

describe("the account's Downloads", () => {
  const item = { file_id: FILE, title: "Night Drive (video)", kind: "video", bytes: 2048, bought_at: BOUGHT, order_number: 1001, uses: 1, uses_left: 4, held: false, lost: false };

  it("lists what was bought, and Download spends a use and goes to the link", async () => {
    const asked = serve({
      "GET /api/downloads/mine": [
        { status: 200, body: { in_account: true, items: [item] } },
        { status: 200, body: { in_account: true, items: [{ ...item, uses: 2, uses_left: 3 }] } },
      ],
      [`POST /api/downloads/files/${FILE}/link`]: { status: 200, body: { url: "https://bucket.test/file?sig=1", expires_at: BOUGHT, uses_left: 3 } },
    });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(await screen.findByText("Night Drive (video)")).toBeInTheDocument();
    expect(screen.getByText("4 of 5 downloads left")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Download" }));
    await waitFor(() => {
      expect(went).toEqual(["https://bucket.test/file?sig=1"]);
    });
    expect(asked.filter((each) => each.method === "POST")).toHaveLength(1);
    expect(await screen.findByText("3 of 5 downloads left")).toBeInTheDocument();
  });

  it("says the limit is reached when the site refuses the last one", async () => {
    serve({
      // The list was read before the last use went elsewhere; read again, it says so.
      "GET /api/downloads/mine": [
        { status: 200, body: { in_account: true, items: [item] } },
        { status: 200, body: { in_account: true, items: [{ ...item, uses: 5, uses_left: 0 }] } },
      ],
      [`POST /api/downloads/files/${FILE}/link`]: problem(409, "downloads.used_up"),
    });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    await userEvent.click(await screen.findByRole("button", { name: "Download" }));
    expect(await screen.findByText("Download limit reached")).toBeInTheDocument();
    expect(went).toEqual([]);
  });

  // CodeRabbit on #221: the refusal is the last word only until the account's list says
  // otherwise; once staff allow more, Download is back.
  it("offers Download again once the site allows more after the limit", async () => {
    serve({
      "GET /api/downloads/mine": [
        { status: 200, body: { in_account: true, items: [{ ...item, uses: 4, uses_left: 1 }] } },
        { status: 200, body: { in_account: true, items: [{ ...item, uses: 5, uses_left: 0 }] } },
        { status: 200, body: { in_account: true, items: [{ ...item, uses: 5, uses_left: 3 }] } },
      ],
      [`POST /api/downloads/files/${FILE}/link`]: problem(409, "downloads.used_up"),
    });
    const { queryClient } = renderWithKernel(<AccountDownloads />, { session: testUser() });
    await userEvent.click(await screen.findByRole("button", { name: "Download" }));
    expect(await screen.findByText("Download limit reached")).toBeInTheDocument();
    expect(await screen.findByText("No downloads left")).toBeInTheDocument();

    await queryClient.invalidateQueries({ queryKey: ["get", "/api/downloads/mine"] });
    expect(await screen.findByText("3 of 8 downloads left")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download" })).toBeInTheDocument();
    expect(screen.queryByText("Download limit reached")).toBeNull();
  });

  // Decision 0153: the buyer's bank took the payment back while it looks into it.
  it("says a purchase is on hold, and offers no Download", async () => {
    serve({ "GET /api/downloads/mine": { status: 200, body: { in_account: true, items: [{ ...item, held: true }] } } });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(await screen.findByText(ON_HOLD)).toBeInTheDocument();
    expect(screen.getByText("On hold")).toBeInTheDocument();
    expect(screen.queryByText("4 of 5 downloads left")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download" })).not.toBeInTheDocument();
  });

  it("says so when the bank asked after the page was read", async () => {
    serve({
      "GET /api/downloads/mine": [
        { status: 200, body: { in_account: true, items: [item] } },
        { status: 200, body: { in_account: true, items: [{ ...item, held: true }] } },
      ],
      [`POST /api/downloads/files/${FILE}/link`]: problem(409, "downloads.held"),
    });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    await userEvent.click(await screen.findByRole("button", { name: "Download" }));
    expect(await screen.findByText(ON_HOLD)).toBeInTheDocument();
    expect(went).toEqual([]);
  });

  // Decision 0164: the bank has decided, so "is looking into" would be false.
  it("says a purchase the bank gave back to them is closed, not on hold", async () => {
    serve({ "GET /api/downloads/mine": { status: 200, body: { in_account: true, items: [{ ...item, held: true, lost: true }] } } });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(await screen.findByText(LOST)).toBeInTheDocument();
    expect(screen.getByText("Closed")).toBeInTheDocument();
    expect(screen.queryByText("On hold")).toBeNull();
    expect(screen.queryByText(/is looking into/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Download" })).not.toBeInTheDocument();
  });

  it("says so when the bank decided after the page was read", async () => {
    serve({
      "GET /api/downloads/mine": [
        { status: 200, body: { in_account: true, items: [item] } },
        { status: 200, body: { in_account: true, items: [{ ...item, held: true, lost: true }] } },
      ],
      [`POST /api/downloads/files/${FILE}/link`]: problem(409, "downloads.held", "", { lost: true }),
    });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    await userEvent.click(await screen.findByRole("button", { name: "Download" }));
    expect(await screen.findByText(LOST)).toBeInTheDocument();
    expect(screen.queryByText(ON_HOLD)).toBeNull();
    expect(went).toEqual([]);
  });

  it("says the downloads are loading, where it drew nothing under its heading", async () => {
    serve({ "GET /api/downloads/mine": { status: 200, body: { in_account: true, items: [] } } });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(screen.getByText("Loading your downloads…")).toBeInTheDocument();
    expect(await screen.findByText("Nothing to download yet")).toBeInTheDocument();
    expect(screen.queryByText("Loading your downloads…")).toBeNull();
  });

  it("sends people to their email while the site keeps downloads out of accounts", async () => {
    serve({ "GET /api/downloads/mine": { status: 200, body: { in_account: false, items: [] } } });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(await screen.findByText("Download what you bought from the links in your email.")).toBeInTheDocument();
  });
});

describe("an emailed key's page", () => {
  const view = { title: "Night Drive (video)", kind: "video", bytes: 2048, bought_at: BOUGHT, order_number: 1001, uses: 0, uses_left: 5, revoked: false, held: false, lost: false };

  function page() {
    return renderWithKernel(
      <Routes>
        <Route path="/downloads/:key" element={<KeyPage />} />
      </Routes>,
      { path: `/downloads/${KEY}` },
    );
  }

  it("downloads by the key, spending one of its uses", async () => {
    const asked = serve({
      [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: view },
      [`POST /api/downloads/keys/${KEY}/link`]: { status: 200, body: { url: "https://bucket.test/k?sig=2", expires_at: BOUGHT, uses_left: 4 } },
    });
    page();
    expect(await screen.findByText("5 of 5 downloads left")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Download" }));
    await waitFor(() => {
      expect(went).toEqual(["https://bucket.test/k?sig=2"]);
    });
    expect(asked.some((each) => each.method === "POST" && each.path === `/api/downloads/keys/${KEY}/link`)).toBe(true);
  });

  // CodeRabbit on #221: staff revoke too, so the page doesn't say every one was a refund.
  it("says a refunded or revoked purchase no longer downloads, and offers no Download", async () => {
    serve({ [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: { ...view, revoked: true } } });
    page();
    expect(await screen.findByText("This purchase was refunded or revoked, so it no longer downloads.")).toBeInTheDocument();
    expect(screen.getByText("Revoked")).toBeInTheDocument();
    expect(screen.queryByText("Refunded")).toBeNull();
    expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
  });

  it("says a purchase the bank is looking into is on hold, and offers no Download", async () => {
    serve({ [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: { ...view, held: true } } });
    page();
    expect(await screen.findByText(ON_HOLD)).toBeInTheDocument();
    expect(screen.getByText("On hold")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
  });

  it("says a purchase the bank gave back to them is closed", async () => {
    serve({ [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: { ...view, held: true, lost: true } } });
    page();
    expect(await screen.findByText(LOST)).toBeInTheDocument();
    expect(screen.getByText("Closed")).toBeInTheDocument();
    expect(screen.queryByText("On hold")).toBeNull();
    expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
  });

  it("is one part of the page's main area, which the site's frame draws", async () => {
    // It drew a second <main> inside the frame's: a screen reader's "go to main" found two.
    serve({ [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: view } });
    renderApp({ path: `/downloads/${KEY}`, modules: [downloads] });
    expect(await screen.findByText("5 of 5 downloads left")).toBeInTheDocument();
    expect(screen.getAllByRole("main")).toHaveLength(1);
  });

  it("says a key the site never gave out isn't one", async () => {
    serve({ [`GET /api/downloads/keys/${KEY}`]: problem(404, "downloads.key_not_found") });
    page();
    expect(await screen.findByText(/isn't one this site gave out/)).toBeInTheDocument();
  });
});

describe("Resend download links", () => {
  const ORDER = "22222222-2222-4222-8222-222222222222";

  it("draws nothing for an order that isn't paid or delivers no file of downloads'", () => {
    serve({});
    const pending = renderWithKernel(<ResendLinks orderId={ORDER} number={1001} status="pending" delivers={[{ type: "downloads.file", id: FILE }]} />);
    expect(pending.container.querySelector("button")).toBeNull();
    pending.unmount();
    const other = renderWithKernel(<ResendLinks orderId={ORDER} number={1001} status="paid" delivers={[{ type: "licensing.licence", id: FILE }]} />);
    expect(other.container.querySelector("button")).toBeNull();
  });

  it("sends the order's links again on a paid order that delivers a file", async () => {
    const asked = serve({ [`POST /api/downloads/admin/orders/${ORDER}/resend`]: { status: 200, body: { sent: 1 } } });
    renderWithKernel(<ResendLinks orderId={ORDER} number={1001} status="paid" delivers={[{ type: "downloads.file", id: FILE }]} />);
    await userEvent.click(screen.getByRole("button", { name: "Resend download links" }));
    expect(await screen.findByText("Download links sent again. The old ones stop working.")).toBeInTheDocument();
    expect(asked.map((each) => `${each.method} ${each.path}`)).toEqual([`POST /api/downloads/admin/orders/${ORDER}/resend`]);
  });

  it("says why nothing was sent while the buyer's bank has the payment", async () => {
    serve({ [`POST /api/downloads/admin/orders/${ORDER}/resend`]: problem(409, "downloads.held") });
    renderWithKernel(<ResendLinks orderId={ORDER} number={1001} status="paid" delivers={[{ type: "downloads.file", id: FILE }]} />);
    await userEvent.click(screen.getByRole("button", { name: "Resend download links" }));
    expect(await screen.findByText("The buyer's bank took this payment back, so its links aren't sent until that's settled.")).toBeInTheDocument();
  });

  it("says why nothing was sent once the bank gave the buyer their money", async () => {
    serve({ [`POST /api/downloads/admin/orders/${ORDER}/resend`]: problem(409, "downloads.held", "", { lost: true }) });
    renderWithKernel(<ResendLinks orderId={ORDER} number={1001} status="paid" delivers={[{ type: "downloads.file", id: FILE }]} />);
    await userEvent.click(screen.getByRole("button", { name: "Resend download links" }));
    expect(await screen.findByText("The buyer's bank gave them this payment back, so its links aren't sent.")).toBeInTheDocument();
  });

  // shop's order panel draws the slot `shop.order.actions` through the kernel's
  // `OrderActionParts` (decision 0089); downloads' binding fills it with this part.
  const paid = { orderId: ORDER, number: 1001, status: "paid", delivers: [{ type: "downloads.file", id: FILE }] } as const;

  it("fills shop's order actions: the panel offers it to staff who manage access", async () => {
    const asked = serve({ [`POST /api/downloads/admin/orders/${ORDER}/resend`]: { status: 200, body: { sent: 2 } } });
    renderWithKernel(<OrderActionParts {...paid} />, {
      modules: [downloads],
      session: testUser({ roles: ["member", "admin"], permissions: [MANAGE_ACCESS] }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Resend download links" }));
    expect(await screen.findByText("Download links sent again. The old ones stop working.")).toBeInTheDocument();
    expect(asked.map((each) => `${each.method} ${each.path}`)).toEqual([`POST /api/downloads/admin/orders/${ORDER}/resend`]);
  });

  it("isn't on the panel for staff who can't manage access, or while downloads is off", async () => {
    serve({});
    const shopOnly = renderWithKernel(<OrderActionParts {...paid} />, {
      modules: [downloads],
      session: testUser({ roles: ["member", "editor"], permissions: ["shop.order.manage"] }),
    });
    // The lazy part would have loaded by now had the slot offered it.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(shopOnly.container.querySelector("button")).toBeNull();
    shopOnly.unmount();
    const off = renderWithKernel(<OrderActionParts {...paid} />, {
      modules: [downloads],
      on: [],
      session: testUser({ roles: ["member", "admin"], permissions: [MANAGE_ACCESS] }),
    });
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(off.container.querySelector("button")).toBeNull();
  });

  it("says so when the order has nothing left to send", async () => {
    serve({ [`POST /api/downloads/admin/orders/${ORDER}/resend`]: problem(404, "downloads.nothing_to_send", "This order has no downloads to send.") });
    renderWithKernel(<OrderActionParts {...paid} />, {
      modules: [downloads],
      session: testUser({ roles: ["member", "admin"], permissions: [MANAGE_ACCESS] }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Resend download links" }));
    expect(await screen.findByText("This order has no downloads to send.")).toBeInTheDocument();
  });
});

describe("Marketplace › Downloads", () => {
  const staff = testUser({
    roles: ["member", "admin"],
    second_factor: true,
    permissions: ["downloads.file.manage", "downloads.access.manage"],
  });
  const rules = { version: 1, per_purchase: 5, link_minutes: 5, email_guests: true, in_account: true };

  function grant(at: number) {
    return {
      id: `33333333-3333-4333-8333-${String(at).padStart(12, "0")}`,
      file: { id: FILE, title: "Night Drive (video)" },
      customer: `Buyer ${String(at)}`,
      email: `buyer-${String(at)}@example.test`,
      member: false,
      order_number: 1000 + at,
      uses: 1,
      uses_left: 4,
      revoked: false,
      held: false,
      lost: false,
      bought_at: BOUGHT,
      used_at: null,
    };
  }

  function file(at: number) {
    return {
      id: `44444444-4444-4444-8444-${String(at).padStart(12, "0")}`,
      version: 1,
      title: `Track ${String(at)}`,
      filename: `track-${String(at)}.wav`,
      content_type: "audio/wav",
      bytes: 2048,
      created_at: BOUGHT,
      uses: [],
      grants: 0,
    };
  }

  // Codex on #221: past a page, the older purchases and files load on asking, by the
  // answer's cursor, so each stays in reach of Allow more, Resend links and Revoke.
  // Decision 0097 (downloads 0.1.4): the page opens for either of its permissions, and each
  // card draws for its own, so someone who only manages access reaches the purchases.
  it("opens, and is in the sidebar, for someone who manages files or access", () => {
    for (const entry of [downloads.routes.admin[0], downloads.slots?.["nav.admin"]?.[0]]) {
      expect(entry?.permission).toEqual({ anyOf: [MANAGE_FILES, MANAGE_ACCESS] });
    }
    function AdminLabels() {
      return <output>{useSlot("nav.admin").map((entry) => entry.label).join(",")}</output>;
    }
    const access = testUser({ roles: ["member", "admin"], second_factor: true, permissions: [MANAGE_ACCESS] });
    renderWithKernel(<AdminLabels />, { modules: [downloads], session: access });
    expect(screen.getByRole("status")).toHaveTextContent(/^Downloads$/);
  });

  it("shows someone who only manages access the purchases and the rules, and no files", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [grant(1)], next_cursor: null } },
    });
    const access = testUser({ roles: ["member", "admin"], second_factor: true, permissions: [MANAGE_ACCESS] });
    renderWithKernel(<AdminDownloads />, { session: access, path: "/admin/downloads" });
    expect(await screen.findByText("Buyer 1")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Rules" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Private files" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add a file" })).toBeNull();
  });

  it("shows someone who only manages files the files and Add a file, and no purchases or rules", async () => {
    serve({
      "GET /api/downloads/admin/files": { status: 200, body: { items: [file(1)], next_cursor: null } },
    });
    const files = testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE_FILES] });
    renderWithKernel(<AdminDownloads />, { session: files, path: "/admin/downloads" });
    expect(await screen.findByText("track-1.wav")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add a file" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Rules" })).toBeNull();
    expect(screen.queryByText("Buyer 1")).toBeNull();
  });

  // CodeRabbit on #242: the page stays open for someone who keeps access, so Add a file
  // closes when the session stops holding downloads.file.manage, and doesn't come back with it.
  it("closes Add a file when the session stops holding downloads.file.manage", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
    });
    const both = testUser({ roles: ["member", "admin"], second_factor: true, permissions: [MANAGE_FILES, MANAGE_ACCESS] });
    const { queryClient } = renderWithKernel(<AdminDownloads />, { session: both, path: "/admin/downloads" });
    await userEvent.click(await screen.findByRole("button", { name: "Add a file" }));
    expect(screen.getByRole("dialog", { name: "Add a file" })).toBeInTheDocument();
    act(() => {
      queryClient.setQueryData(SESSION_KEY, { ...both, permissions: [MANAGE_ACCESS] });
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Add a file" })).toBeNull();
    });
    act(() => {
      queryClient.setQueryData(SESSION_KEY, both);
    });
    expect(await screen.findByRole("button", { name: "Add a file" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Add a file" })).toBeNull();
  });

  it("shows older purchases and more files, a page at a time, by the cursor", async () => {
    const asked = serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": [
        { status: 200, body: { items: [grant(1)], next_cursor: "grants-2" } },
        { status: 200, body: { items: [grant(2)], next_cursor: null } },
      ],
      "GET /api/downloads/admin/files": [
        { status: 200, body: { items: [file(1)], next_cursor: "files-2" } },
        { status: 200, body: { items: [file(2)], next_cursor: null } },
      ],
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    expect(await screen.findByText("Buyer 1")).toBeInTheDocument();
    expect(await screen.findByText("track-1.wav")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show older purchases" }));
    expect(await screen.findByText("Buyer 2")).toBeInTheDocument();
    expect(screen.getByText("Buyer 1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show older purchases" })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Show more files" }));
    expect(await screen.findByText("track-2.wav")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more files" })).toBeNull();

    const paged = asked.filter((each) => each.method === "GET" && /admin\/(grants|files)$/.test(each.path));
    expect(paged.map((each) => `${each.path}${each.query}`)).toEqual(
      expect.arrayContaining([
        "/api/downloads/admin/grants?cursor=grants-2",
        "/api/downloads/admin/files?cursor=files-2",
      ]),
    );
  });

  it("keeps both lists and says so when a next page can't be read, and reads it again", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": [
        { status: 200, body: { items: [grant(1)], next_cursor: "grants-2" } },
        problem(500, "kernel.internal"),
        { status: 200, body: { items: [grant(2)], next_cursor: null } },
      ],
      "GET /api/downloads/admin/files": [
        { status: 200, body: { items: [file(1)], next_cursor: "files-2" } },
        problem(500, "kernel.internal"),
        { status: 200, body: { items: [file(2)], next_cursor: null } },
      ],
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    await userEvent.click(await screen.findByRole("button", { name: "Show older purchases" }));
    expect(await screen.findByText("The older purchases couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByText("Buyer 1")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Buyer 2")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show more files" }));
    expect(await screen.findByText("The next files couldn't be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("The files couldn't be loaded.")).toBeNull();
    expect(screen.getByText("track-1.wav")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("track-2.wav")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  // VM Website's DA1 (downloads 0.1.2): the alert is a warning, as the AdminDownloads board
  // draws it, with Allow more in it, which does what the used-up row's Allow more does.
  it("warns when someone used all their downloads, and Allow more in the alert allows more", async () => {
    const usedUp = { ...grant(1), customer: "Ama", uses: 5, uses_left: 0 };
    const asked = serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": [
        { status: 200, body: { items: [usedUp, grant(2)], next_cursor: null } },
        { status: 200, body: { items: [{ ...usedUp, uses_left: 5 }, grant(2)], next_cursor: null } },
      ],
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
      [`POST /api/downloads/admin/grants/${usedUp.id}/more`]: { status: 200, body: { ...usedUp, uses_left: 5 } },
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const alert = (await screen.findByText("Someone used all their downloads")).closest(".mf-attention");
    expect(alert).not.toBeNull();
    const note = alert as HTMLElement;
    expect(note).toHaveClass("mf-attention--warning");
    expect(within(note).getByRole("img", { name: "Warning" })).toBeInTheDocument();
    expect(within(note).getByText("Ama used all their downloads of Night Drive (video). Allow more, or reply from the Inbox.")).toBeInTheDocument();

    await userEvent.click(within(note).getByRole("button", { name: "Allow more" }));
    expect(await screen.findByText("5 more downloads allowed.")).toBeInTheDocument();
    expect(asked.filter((each) => each.method === "POST")).toEqual([
      { method: "POST", path: `/api/downloads/admin/grants/${usedUp.id}/more`, query: "", body: { uses: 5 } },
    ]);
    await waitFor(() => {
      expect(screen.queryByText("Someone used all their downloads")).toBeNull();
    });
  });

  // Codex on #231: the alert's Allow more and the row's are one purchase's, and Allow more
  // adds uses, so while either's request and the list's read again are under way, both wait.
  it("lets one Allow more at a time go for a purchase, from the alert or its row", async () => {
    let answer: () => void = () => undefined;
    const answered = new Promise<void>((resolve) => {
      answer = resolve;
    });
    const usedUp = { ...grant(1), customer: "Ama", uses: 5, uses_left: 0 };
    const asked = serve(
      {
        "GET /api/downloads/admin/rules": { status: 200, body: rules },
        "GET /api/downloads/admin/grants": [
          { status: 200, body: { items: [usedUp], next_cursor: null } },
          { status: 200, body: { items: [{ ...usedUp, uses_left: 5 }], next_cursor: null } },
        ],
        "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
        [`POST /api/downloads/admin/grants/${usedUp.id}/more`]: { status: 200, body: { ...usedUp, uses_left: 5 } },
      },
      { [`POST /api/downloads/admin/grants/${usedUp.id}/more`]: answered },
    );
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const note = (await screen.findByText("Someone used all their downloads")).closest(".mf-attention") as HTMLElement;
    const table = screen.getByRole("table", { name: "Who can download what" });
    await userEvent.click(within(note).getByRole("button", { name: "Allow more" }));
    await waitFor(() => {
      expect(within(table).getByRole("button", { name: "Allow more" })).toBeDisabled();
    });
    expect(within(note).getByRole("button", { name: "Allow more" })).toBeDisabled();
    expect(within(table).getByRole("button", { name: "Revoke" })).toBeDisabled();
    answer();
    expect(await screen.findByText("5 more downloads allowed.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText("Someone used all their downloads")).toBeNull();
    });
    expect(asked.filter((each) => each.method === "POST")).toHaveLength(1);
  });

  // DA3, DA5 and DA7: the rows' buttons the kit's default size, a used-up count marked out
  // (its words say it too), and each file Private in the info tone.
  it("draws the rows' buttons full size, a used-up count apart, and Private in the info tone", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [{ ...grant(1), uses: 5, uses_left: 0 }, grant(2)], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [file(1)], next_cursor: null } },
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const table = await screen.findByRole("table", { name: "Who can download what" });
    const buttons = within(table).getAllByRole("button");
    expect(buttons.map((each) => each.textContent)).toEqual(["Allow more", "Revoke", "Resend links", "Revoke"]);
    for (const each of buttons) expect(each).not.toHaveClass("mf-button--small");
    expect(within(table).getByText("5 of 5 used")).toHaveClass("mf-downloads-out");
    expect(within(table).getByText("1 of 5 used")).not.toHaveClass("mf-downloads-out");
    expect(await screen.findByText("Private")).toHaveClass("mf-pill--info");
  });

  it("says a purchase is on hold in place of its link and its count's buttons", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [{ ...grant(1), uses: 5, uses_left: 0, held: true }, grant(2)], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const table = await screen.findByRole("table", { name: "Who can download what" });
    expect(within(table).getByText("On hold")).toBeInTheDocument();
    expect(within(table).getAllByRole("button").map((each) => each.textContent)).toEqual(["Revoke", "Resend links", "Revoke"]);
    // Nobody is waiting for more of what's on hold.
    expect(screen.queryByText(/used all/)).not.toBeInTheDocument();
  });

  it("says a chargeback was lost in place of On hold, in Orders' words", async () => {
    serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [{ ...grant(1), held: true, lost: true }], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
    });
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const table = await screen.findByRole("table", { name: "Who can download what" });
    expect(within(table).getByText("Chargeback lost")).toHaveClass("mf-pill--neutral");
    expect(within(table).queryByText("On hold")).toBeNull();
    expect(within(table).getAllByRole("button").map((each) => each.textContent)).toEqual(["Revoke"]);
  });

  // CodeRabbit on #221: a save's new version reconciles the Rules into the card as it
  // stands, so a field being typed in while an earlier save finishes keeps its words.
  it("says a file nobody bought wasn't sold, with no links to send again and no warning when it runs out", async () => {
    const given = { ...grant(1), customer: "A code for the CD", email: null, order_number: null };
    const items = [given, { ...given, id: grant(2).id, uses: 5, uses_left: 0 }];
    serve({
      "GET /api/downloads/admin/grants": { status: 200, body: { items, next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
    });
    renderWithKernel(<AdminDownloads />, { session: staff });
    const [row, out] = await screen.findAllByRole("row", { name: /A code for the CD/ });
    expect(row).toHaveTextContent("Not sold, and no account");
    expect(within(row as HTMLElement).queryByRole("button", { name: "Resend links" })).not.toBeInTheDocument();
    expect(within(row as HTMLElement).getByRole("button", { name: "Revoke" })).toBeInTheDocument();
    expect(within(out as HTMLElement).getByRole("button", { name: "Allow more" })).toBeInTheDocument();
    expect(screen.queryByText("Someone used all their downloads")).not.toBeInTheDocument();
  });

  it("keeps a Rule being typed in when another one's save comes back", async () => {
    serve({
      "GET /api/downloads/admin/rules": [
        { status: 200, body: rules },
        { status: 200, body: { ...rules, version: 2, per_purchase: 7 } },
      ],
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
    });
    const { queryClient } = renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    const minutes = await screen.findByLabelText("Each link works for");
    await userEvent.clear(minutes);
    await userEvent.type(minutes, "30");

    await queryClient.invalidateQueries({ queryKey: ["get", "/api/downloads/admin/rules"] });
    await waitFor(() => {
      expect(screen.getByLabelText("Downloads per purchase")).toHaveValue(7);
    });
    expect(screen.getByLabelText("Each link works for")).toHaveValue(30);
  });

  // Decision 0115: a file over 16 MiB goes in parts, and one that's cut off is sent again.
  it("sends a big file in parts, and says so while one waits to be sent again", async () => {
    const id = "55555555-5555-4555-8555-555555555555";
    const asked = serve({
      "GET /api/downloads/admin/rules": { status: 200, body: rules },
      "GET /api/downloads/admin/grants": { status: 200, body: { items: [], next_cursor: null } },
      "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
      "POST /api/downloads/admin/files/uploads": { status: 201, body: { id, url: null, headers: {}, expires_at: BOUGHT, parts: { size: 3, count: 2 } } },
      [`POST /api/downloads/admin/files/uploads/${id}/parts`]: {
        status: 200,
        body: { links: [1, 2].map((number) => ({ number, url: `https://bucket.test/part${String(number)}` })) },
      },
      "POST /api/downloads/admin/files": { status: 201, body: file(1) },
    });
    Bucket.drops = 1;
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    await userEvent.click(await screen.findByRole("button", { name: "Add a file" }));
    const dialog = screen.getByRole("dialog", { name: "Add a file" });
    await userEvent.upload(within(dialog).getByLabelText("Choose a file"), new File(["bytes"], "track.wav", { type: "audio/wav" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Add the file" }));

    expect(await within(dialog).findByText("Connection dropped. Trying again.")).toBeInTheDocument();
    expect(await screen.findByText("track is in the private files.", undefined, { timeout: 4000 })).toBeInTheDocument();
    expect(Bucket.puts.sort()).toEqual(["https://bucket.test/part1", "https://bucket.test/part1", "https://bucket.test/part2"]);
    expect(asked.filter((each) => each.path.endsWith("/parts")).map((each) => each.body)).toEqual([{ numbers: [1] }, { numbers: [2] }, { numbers: [1] }]);
    expect(asked.filter((each) => each.method === "POST" && each.path === "/api/downloads/admin/files")).toHaveLength(1);
  });

  // CodeRabbit on #221: an upload dismissed while its file was being kept still lands
  // in the list, but its finish doesn't close the next Add a file opened meanwhile.
  it("doesn't let a dismissed upload's finish close the next Add a file", async () => {
    let keep: () => void = () => undefined;
    const kept = new Promise<void>((resolve) => {
      keep = resolve;
    });
    serve(
      {
        "GET /api/downloads/admin/rules": { status: 200, body: rules },
        "GET /api/downloads/admin/grants": { status: 200, body: { items: [], next_cursor: null } },
        "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
        "POST /api/downloads/admin/files/uploads": {
          status: 201,
          body: { id: "55555555-5555-4555-8555-555555555555", url: "https://bucket.test/put", headers: {}, expires_at: BOUGHT, parts: null },
        },
        "POST /api/downloads/admin/files": { status: 201, body: file(1) },
      },
      { "POST /api/downloads/admin/files": kept },
    );
    renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
    await userEvent.click(await screen.findByRole("button", { name: "Add a file" }));
    let dialog = screen.getByRole("dialog", { name: "Add a file" });
    await userEvent.upload(within(dialog).getByLabelText("Choose a file"), new File(["bytes"], "track.wav", { type: "audio/wav" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Add the file" }));
    await userEvent.click(within(dialog).getByLabelText("Title"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Add a file" })).toBeNull();
    });

    await userEvent.click(screen.getByRole("button", { name: "Add a file" }));
    dialog = screen.getByRole("dialog", { name: "Add a file" });
    keep();
    expect(await screen.findByText("track is in the private files.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Add a file" })).toBe(dialog);
  });

  // Closing or reloading the tab while a file goes up loses it, so the browser asks first, as it
  // does for Media's uploads and Music's (the owner, 2026-12-24 and 2026-12-25).
  describe("closing the tab while Add a file sends one", () => {
    const id = "55555555-5555-4555-8555-555555555555";
    const uploads = "POST /api/downloads/admin/files/uploads";
    const make = "POST /api/downloads/admin/files";
    const whole = { status: 201, body: { id, url: "https://bucket.test/put", headers: {}, expires_at: BOUGHT, parts: null } };
    const inParts = { status: 201, body: { id, url: null, headers: {}, expires_at: BOUGHT, parts: { size: 3, count: 2 } } };

    /** Whether a closed tab or a reload gets the browser's own question. */
    function asksBeforeClosing(): boolean {
      const closing = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(closing);
      return closing.defaultPrevented;
    }

    /** A wait the test ends. */
    function gate() {
      let open: () => void = () => undefined;
      const wait = new Promise<void>((resolve) => {
        open = resolve;
      });
      return { wait, open };
    }

    /** Marketplace › Downloads with a file picked in Add a file, not sent yet. */
    async function picked(routes: Record<string, Answer | Answer[]>, held: Record<string, Promise<void>> = {}) {
      const asked = serve(
        {
          "GET /api/downloads/admin/rules": { status: 200, body: rules },
          "GET /api/downloads/admin/grants": { status: 200, body: { items: [], next_cursor: null } },
          "GET /api/downloads/admin/files": { status: 200, body: { items: [], next_cursor: null } },
          [`DELETE /api/downloads/admin/files/uploads/${id}`]: { status: 200, body: {} },
          ...routes,
        },
        held,
      );
      const page = renderWithKernel(<AdminDownloads />, { session: staff, path: "/admin/downloads" });
      await userEvent.click(await screen.findByRole("button", { name: "Add a file" }));
      const dialog = screen.getByRole("dialog", { name: "Add a file" });
      await userEvent.upload(within(dialog).getByLabelText("Choose a file"), new File(["bytes"], "track.wav", { type: "audio/wav" }));
      const add = () => userEvent.click(within(dialog).getByRole("button", { name: "Add the file" }));
      /** Add a file dismissed, which cancels what it was sending. */
      const dismiss = async () => {
        await userEvent.click(within(dialog).getByLabelText("Title"));
        await userEvent.keyboard("{Escape}");
      };
      return { asked, page, dialog, add, dismiss };
    }

    it("asks until the bucket has the file, on another page too, and not while the site keeps it", async () => {
      const [landing, keeping] = [gate(), gate()];
      Bucket.until = landing.wait;
      const { asked, page, add } = await picked({ [uploads]: whole, [make]: { status: 201, body: file(1) } }, { [make]: keeping.wait });
      expect(asksBeforeClosing()).toBe(false);
      await add();
      await waitFor(() => {
        expect(Bucket.puts).toHaveLength(1);
      });
      expect(asksBeforeClosing()).toBe(true);

      page.unmount();
      expect(asksBeforeClosing()).toBe(true);

      landing.open();
      await waitFor(() => {
        expect(asked.filter((each) => each.method === "POST" && each.path === "/api/downloads/admin/files")).toHaveLength(1);
      });
      expect(asksBeforeClosing()).toBe(false);
      keeping.open();
    });

    // Escape was the only way out, and a phone has no Escape.
    it("has Cancel beside Add the file, which stops what's being sent and closes it", async () => {
      const landing = gate();
      Bucket.until = landing.wait;
      const { asked, dialog, add } = await picked({ [uploads]: whole, [make]: { status: 201, body: file(1) } });
      const cancel = within(dialog).getByRole("button", { name: "Cancel" });
      expect(cancel.nextElementSibling).toBe(within(dialog).getByRole("button", { name: "Add the file" }));
      await add();
      await waitFor(() => {
        expect(Bucket.puts).toHaveLength(1);
      });
      expect(asksBeforeClosing()).toBe(true);
      expect(cancel).toBeEnabled();
      await userEvent.click(cancel);
      expect(screen.queryByRole("dialog", { name: "Add a file" })).toBeNull();
      expect(asksBeforeClosing()).toBe(false);
      landing.open();
      await waitFor(() => {
        expect(asked.some((each) => each.method === "DELETE")).toBe(true);
      });
      expect(asked.some((each) => each.method === "POST" && each.path === "/api/downloads/admin/files")).toBe(false);
    });

    // Past there it's kept whether anyone stays or not, so the button promises nothing else (CodeRabbit on #381).
    it("has Close, not Cancel, once the bucket has the file", async () => {
      const keeping = gate();
      const { dialog, add } = await picked({ [uploads]: whole, [make]: { status: 201, body: file(1) } }, { [make]: keeping.wait });
      await add();
      expect(await within(dialog).findByText("Finishing…")).toBeInTheDocument();
      expect(within(dialog).queryByRole("button", { name: "Cancel" })).toBeNull();
      await userEvent.click(within(dialog).getByRole("button", { name: "Close" }));
      expect(screen.queryByRole("dialog", { name: "Add a file" })).toBeNull();
      keeping.open();
      expect(await screen.findByText(/is in the private files\./)).toBeInTheDocument();
    });

    it("asks again while parts that never came are sent again, and lets go at once when Add a file is dismissed", async () => {
      const missing = problem(409, "kernel.upload_missing", "Part of the file didn't arrive.");
      const links = { status: 200, body: { links: [1, 2].map((number) => ({ number, url: `https://bucket.test/part${String(number)}` })) } };
      const again = gate();
      const { add, dismiss } = await picked(
        { [uploads]: inParts, [`${uploads}/${id}/parts`]: links, [make]: { ...missing, body: { ...missing.body, missing: [2] } } },
        {
          // The finish that says so: what's sent after it waits.
          get [make]() {
            Bucket.until = again.wait;
            return Promise.resolve();
          },
        },
      );
      await add();
      await waitFor(() => {
        expect(Bucket.puts).toHaveLength(3);
      });
      expect(asksBeforeClosing()).toBe(true);
      await dismiss();
      expect(asksBeforeClosing()).toBe(false);
      again.open();
    });

    it("lets go when it's dismissed before its ticket comes, and doesn't ask again once it does", async () => {
      const ticket = gate();
      const { asked, add, dismiss } = await picked({ [uploads]: whole }, { [uploads]: ticket.wait });
      await add();
      await waitFor(() => {
        expect(asksBeforeClosing()).toBe(true);
      });
      await dismiss();
      expect(asksBeforeClosing()).toBe(false);
      ticket.open();
      await waitFor(() => {
        expect(asked.map((each) => each.method)).toContain("DELETE");
      });
      expect(asksBeforeClosing()).toBe(false);
      expect(Bucket.puts).toEqual([]);
    });

    it("lets go when the file is refused", async () => {
      const { dialog, add } = await picked({ [uploads]: problem(413, "downloads.too_large", "That file is too large.") });
      await add();
      expect(await within(dialog).findByRole("alert")).toHaveTextContent("That file is too large.");
      expect(asksBeforeClosing()).toBe(false);
    });
  });
});
