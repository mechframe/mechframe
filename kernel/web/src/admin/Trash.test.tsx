// The Trash page and its place in the sidebar (decision 0134; `dev plans/contracts/revisions.md`).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import { problem, routedFetch, type Answer } from "../test-fetch";

beforeAll(async () => {
  await import("./Trash");
});

const TRASH = "/api/kernel/admin/trash";
const id = (n: number) => `00000000-0000-4000-8000-0000000000${String(n).padStart(2, "0")}`;
const staff = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["blog.post.publish"] });

const row = (n: number, title: string, more: Record<string, unknown> = {}) => ({
  id: id(n),
  type: "blog.post",
  label: "Post",
  thing_id: id(n + 50),
  title,
  at: "2026-12-30T15:00:00Z",
  until: "2027-01-29T15:00:00Z",
  by: "Ann Example",
  ...more,
});
const TOUR = row(1, "Spring tour");
const LAMP = row(2, "The lamp", { type: "shop.product", label: "Product", by: null });

function answers(items: unknown[], more: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({
    "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
    [`GET ${TRASH}/kinds`]: { status: 200, body: { kinds: [{ type: "blog.post", label: "Post" }] } },
    [`GET ${TRASH}`]: () => ({ status: 200, body: { items, next_cursor: null } }),
    ...more,
  });
}

async function opened() {
  renderApp({ path: "/admin/trash", session: staff });
  await screen.findByRole("heading", { level: 1, name: "Trash" });
  return userEvent.setup();
}

describe("the Trash page", () => {
  it("says what's in it, who deleted it, and the day it goes for good", async () => {
    answers([TOUR, LAMP]);
    await opened();
    const table = within(await screen.findByRole("table", { name: "In the trash, the last deleted first" }));
    const tour = table.getByRole("row", { name: /Spring tour/ });
    expect(tour).toHaveTextContent("Post");
    expect(tour).toHaveTextContent("By Ann Example");
    expect(tour).toHaveTextContent("Jan 29, 2027");
    expect(table.getByRole("row", { name: /The lamp/ })).toHaveTextContent("By someone whose account is gone");
  });

  it("keeps what's shown and says so when the rest can't be read, and reads it again", async () => {
    // Nothing was said at all: Show more came back as it was.
    let up = false;
    answers([], {
      [`GET ${TRASH}`]: (request) =>
        !new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { items: [TOUR], next_cursor: "next" } }
          : up
            ? { status: 200, body: { items: [LAMP], next_cursor: null } }
            : problem(500, "kernel.internal_error"),
    });
    const user = await opened();
    await user.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The rest of the trash couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Spring tour/ })).toBeInTheDocument();
    up = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("row", { name: /The lamp/ })).toBeInTheDocument();
    expect(screen.queryByText("The rest of the trash couldn't be loaded.")).toBeNull();
  });

  it("puts one back as a draft, names what couldn't come, and gives the focus to the list", async () => {
    const items = [TOUR, LAMP];
    const { sent } = answers(items, {
      [`POST ${TRASH}/${TOUR.id}/restore`]: () => {
        items.shift();
        return { status: 200, body: { type: "blog.post", label: "Post", thing_id: id(51), title: "Spring tour", link: `/admin/blog/${id(51)}`, version: 2, live: false, left_out: ["the topic News"] } };
      },
    });
    const user = await opened();
    await user.click(await screen.findByRole("button", { name: "Restore “Spring tour”" }));
    expect(await screen.findByText("“Spring tour” is back, as a draft. It came back without the topic News.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Restore “Spring tour”" })).toBeNull();
    });
    expect(screen.getByRole("group", { name: "In the trash" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "Open" })).toBeInTheDocument();
    expect(sent.filter((request) => request.method === "POST")).toHaveLength(1);
  });

  it("asks before one goes for good, and keeps it when told to", async () => {
    const items = [TOUR];
    const { sent } = answers(items, {
      [`DELETE ${TRASH}/${TOUR.id}`]: () => {
        items.shift();
        return { status: 204 };
      },
    });
    const user = await opened();
    await user.click(await screen.findByRole("button", { name: "Delete forever “Spring tour”" }));
    const dialog = within(screen.getByRole("dialog", { name: "Delete “Spring tour” forever?" }));
    await user.click(dialog.getByRole("button", { name: "Keep it in Trash" }));
    expect(sent.some((request) => request.method === "DELETE")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Delete forever “Spring tour”" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete forever" }));
    expect(await screen.findByText("“Spring tour” is gone for good.")).toBeInTheDocument();
    expect(await screen.findByText("Trash is empty")).toBeInTheDocument();
  });

  it("says when someone else got there first, and reads the list again", async () => {
    const items = [TOUR];
    answers(items, {
      [`POST ${TRASH}/${TOUR.id}/restore`]: () => {
        items.shift();
        return problem(404, "kernel.trash_not_found");
      },
    });
    const user = await opened();
    await user.click(await screen.findByRole("button", { name: "Restore “Spring tour”" }));
    expect(await screen.findByText(/isn't in the trash any more/)).toBeInTheDocument();
    expect(await screen.findByText("Trash is empty")).toBeInTheDocument();
  });

  it("keeps the row when the module refuses, in its words", async () => {
    answers([TOUR], { [`POST ${TRASH}/${TOUR.id}/restore`]: problem(409, "blog.not_now") });
    const user = await opened();
    await user.click(await screen.findByRole("button", { name: "Restore “Spring tour”" }));
    expect(await screen.findByText("Refused.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restore “Spring tour”" })).toBeEnabled();
  });

  it("names something with no title by its kind", async () => {
    answers([row(3, "")]);
    await opened();
    expect(await screen.findByRole("button", { name: "Restore this post" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: /Untitled/ })).toBeInTheDocument();
  });

  it("is in the sidebar for someone it's for, and the no-access page for anyone else", async () => {
    answers([TOUR]);
    await opened();
    const nav = within(screen.getByRole("navigation", { name: "Admin" }));
    expect(await nav.findByRole("link", { name: "Trash" })).toHaveAttribute("href", "/admin/trash");
  });

  it("isn't named to someone who may delete nothing it holds", async () => {
    answers([], { [`GET ${TRASH}/kinds`]: { status: 200, body: { kinds: [] } }, [`GET ${TRASH}`]: problem(403, "kernel.forbidden") });
    renderApp({ path: "/admin/trash", session: staff });
    expect(await screen.findByRole("heading", { level: 1, name: "You can't open this page" })).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Admin" })).queryByRole("link", { name: "Trash" })).toBeNull();
  });
});
