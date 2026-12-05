/**
 * downloads' web (`dev plans/contracts/marketplace.md` §2 C): the account's
 * Downloads, the page an emailed key opens, and "Resend download links" on a
 * paid order. Download asks the site for a fresh link (spending a use) and sends
 * the browser there; a refusal says why, in the board's words.
 */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel, testUser } from "@/kernel/testing";

import AccountDownloads from "../../web/AccountDownloads";
import { browser, described, size, usesLeft } from "../../web/api";
import KeyPage from "../../web/pages/KeyPage";
import ResendLinks from "../../web/ResendLinks";

const FILE = "11111111-1111-4111-8111-111111111111";
const KEY = "k".repeat(32);
const BOUGHT = "2026-03-03T15:00:00+00:00";

type Answer = { status: number; body: unknown };

function serve(routes: Record<string, Answer | Answer[]>) {
  const asked: { method: string; path: string; body: unknown }[] = [];
  const fetch = vi.fn(async (request: Request) => {
    const path = new URL(request.url).pathname;
    const text = request.method === "GET" ? "" : await request.text();
    asked.push({ method: request.method, path, body: text ? (JSON.parse(text) as unknown) : null });
    const found = routes[`${request.method} ${path}`];
    const answer = Array.isArray(found) ? (found.length > 1 ? found.shift() : found[0]) : found;
    if (!answer) return new Response(JSON.stringify({ code: "kernel.not_found", title: "Not found", status: 404, detail: "" }), { status: 404 });
    return new Response(JSON.stringify(answer.body), {
      status: answer.status,
      headers: { "content-type": answer.status >= 400 ? "application/problem+json" : "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetch);
  return asked;
}

function problem(status: number, code: string, detail = "") {
  return { status, body: { type: "about:blank", title: "Refused", status, detail, code } };
}

const went: string[] = [];
const go = browser.go;

beforeEach(() => {
  went.length = 0;
  browser.go = (url) => {
    went.push(url);
  };
});

afterEach(() => {
  browser.go = go;
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("says a size, what a file is and how many downloads are left, as the boards do", () => {
    expect(size(900)).toBe("900 bytes");
    expect(size(48 * 1024 ** 2)).toBe("48 MB");
    expect(size(1.25 * 1024 ** 3)).toBe("1.3 GB");
    expect(described({ kind: "video", bytes: 1.25 * 1024 ** 3, bought_at: BOUGHT, order_number: 1001 })).toBe(
      "Video, 1.3 GB. Bought March 3, 2026, order 1001.",
    );
    expect(usesLeft({ uses: 2, uses_left: 3 })).toBe("3 of 5 downloads left");
    expect(usesLeft({ uses: 5, uses_left: 0 })).toBe("No downloads left");
  });
});

describe("the account's Downloads", () => {
  const item = { file_id: FILE, title: "Night Drive (video)", kind: "video", bytes: 2048, bought_at: BOUGHT, order_number: 1001, uses: 1, uses_left: 4 };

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
      "GET /api/downloads/mine": { status: 200, body: { in_account: true, items: [item] } },
      [`POST /api/downloads/files/${FILE}/link`]: problem(409, "downloads.used_up"),
    });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    await userEvent.click(await screen.findByRole("button", { name: "Download" }));
    expect(await screen.findByText("Download limit reached")).toBeInTheDocument();
    expect(went).toEqual([]);
  });

  it("sends people to their email while the site keeps downloads out of accounts", async () => {
    serve({ "GET /api/downloads/mine": { status: 200, body: { in_account: false, items: [] } } });
    renderWithKernel(<AccountDownloads />, { session: testUser() });
    expect(await screen.findByText("Download what you bought from the links in your email.")).toBeInTheDocument();
  });
});

describe("an emailed key's page", () => {
  const view = { title: "Night Drive (video)", kind: "video", bytes: 2048, bought_at: BOUGHT, order_number: 1001, uses: 0, uses_left: 5, revoked: false };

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

  it("says a refunded purchase no longer downloads, and offers no Download", async () => {
    serve({ [`GET /api/downloads/keys/${KEY}`]: { status: 200, body: { ...view, revoked: true } } });
    page();
    expect(await screen.findByText("This purchase was refunded, so it no longer downloads.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download" })).toBeNull();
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
});
