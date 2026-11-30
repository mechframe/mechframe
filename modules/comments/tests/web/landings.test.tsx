/**
 * The two pages a guest's mail links open (`dev plans/contracts/comments.md` §8, 4):
 * opening one sends nothing; only its button does, with the link's token, then the
 * done state. A token the site doesn't know is said so, and no token asks for the link.
 */
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import ConfirmPage from "../../web/pages/ConfirmPage";
import UnsubscribePage from "../../web/pages/UnsubscribePage";

function answering(status: number) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      sent.push(request.clone());
      const body = status === 204 ? null : JSON.stringify({ type: "urn:mechframe:problem:comments.bad_token", title: "Not found", status, detail: "That link doesn't work any more.", code: "comments.bad_token" });
      return Promise.resolve(new Response(body, { status, headers: { "content-type": status === 204 ? "application/json" : "application/problem+json" } }));
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("a guest's links", () => {
  it("confirms only when the button is pressed, with the link's token", async () => {
    const user = userEvent.setup();
    const sent = answering(204);
    renderWithKernel(<ConfirmPage />, { path: "/comments/confirm?token=abc123abc123abc123abc123" });
    expect(screen.getByRole("heading", { name: "Get replies by email" })).toBeInTheDocument();
    expect(sent).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("heading", { name: "You're confirmed" })).toBeInTheDocument();
    expect(new URL(sent[0]?.url ?? "https://mechframe.test/").pathname).toBe("/api/comments/guests/confirm");
    expect(await sent[0]?.json()).toEqual({ token: "abc123abc123abc123abc123" });
  });

  it("says when a link isn't one the site knows", async () => {
    const user = userEvent.setup();
    const sent = answering(404);
    renderWithKernel(<UnsubscribePage />, { path: "/comments/unsubscribe?token=abc123abc123abc123abc123" });
    await user.click(screen.getByRole("button", { name: "Unsubscribe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This link isn't one the site knows.");
    // It asked the unsubscribe route with the link's token (cubic on #175).
    expect(sent[0]?.method).toBe("POST");
    expect(new URL(sent[0]?.url ?? "https://mechframe.test/").pathname).toBe("/api/comments/unsubscribe");
    expect(await sent[0]?.json()).toEqual({ token: "abc123abc123abc123abc123" });
  });

  it("asks for the email's link when there's no token", () => {
    renderWithKernel(<UnsubscribePage />, { path: "/comments/unsubscribe" });
    expect(screen.getByText("This page needs the link from the email. Open the link in the newest email to unsubscribe.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Unsubscribe" })).toBeNull();
  });

  it("says what the link is for when Confirm's has no token (L2)", () => {
    renderWithKernel(<ConfirmPage />, { path: "/comments/confirm" });
    expect(screen.getByText("This page needs the link from the email. Open the link in the newest email to confirm.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull();
  });
});
