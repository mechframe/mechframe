// The People page's two notices: staff without a second factor, reminded by a
// press and a second one in the dialog that names them, and the people who
// never confirmed their email, whom "See who" lists.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import type { components } from "../api/schema";
import { problem, routedFetch, type Answer } from "../test-fetch";

type Unfinished = components["schemas"]["Unfinished"];
type Needs = components["schemas"]["NeedsFactor"];

beforeAll(async () => {
  await Promise.all([import("./People"), import("./Invites")]);
});

const admin = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["auth.user.manage", "auth.role.assign"] });

function needs(id: string, name: string | null, due = true): Needs {
  return { id: `00000000-0000-4000-8000-0000000000${id}`, email: `${id}@site.test`, name, due, reminded_at: due ? null : "2026-12-30T10:00:00Z" };
}

const ANN = needs("a1", "Ann Example");
const BO = needs("b2", null);
const CY = needs("c3", "Cy Sample");
const DI = needs("d4", "Di Sample");
const EL = needs("e5", "El Sample");

function unfinished(people: Needs[], unconfirmed = 0, count = people.length): Unfinished {
  return { second_factor: { count, people }, unconfirmed: { count: unconfirmed, removed_after_days: 7 } };
}

const ROW = {
  id: "00000000-0000-4000-8000-0000000000f6",
  email: "f6@site.test",
  name: null,
  roles: ["member"],
  verified: false,
  second_factor: false,
  status: "active",
  created_at: "2026-12-01T10:00:00Z",
  last_seen_at: null,
};

const NONE: Answer = { status: 200, body: { items: [], next_cursor: null } };
const BASE = {
  "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
  "GET /api/auth/admin/roles": { status: 200, body: { roles: [], permissions: [] } },
  "GET /api/auth/admin/users": NONE,
  "GET /api/auth/admin/invites": NONE,
};

function served(body: Unfinished, more: Record<string, Answer | ((request: Request) => Answer)> = {}) {
  return routedFetch({ ...BASE, "GET /api/auth/admin/unfinished": { status: 200, body }, ...more });
}

async function opened(path = "/admin/people") {
  renderApp({ path, session: admin });
  await screen.findByRole("heading", { level: 1, name: "People" });
}

describe("what the notices say", () => {
  it("draws neither when everyone is done", async () => {
    const { sent } = served(unfinished([]));
    await opened();
    await screen.findByText("No one has an account yet.");
    await waitFor(() => {
      expect(sent.some((request) => request.url.includes("/unfinished"))).toBe(true);
    });
    expect(screen.queryByText(/second factor$/)).toBeNull();
    expect(screen.queryByText(/confirmed their email/)).toBeNull();
  });

  it("counts and names several, above the tabs", async () => {
    served(unfinished([ANN, BO], 3));
    await opened();
    const what = await screen.findByText("2 of your staff haven't set up a second factor");
    expect(screen.getByText("Staff can't open the admin until they do, so Ann Example and b2@site.test can't get in yet.")).toBeInTheDocument();
    expect(screen.getByText("3 people haven't confirmed their email")).toBeInTheDocument();
    expect(screen.getByText("They can't post on the site yet. A member's account that stays unconfirmed is removed after 7 days.")).toBeInTheDocument();
    const tabs = screen.getByRole("navigation", { name: "People" });
    expect(what.compareDocumentPosition(tabs) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("says one as one", async () => {
    served(unfinished([ANN], 1));
    await opened();
    expect(await screen.findByText("1 of your staff hasn't set up a second factor")).toBeInTheDocument();
    expect(screen.getByText("Staff can't open the admin until they do, so Ann Example can't get in yet.")).toBeInTheDocument();
    expect(screen.getByText("1 person hasn't confirmed their email")).toBeInTheDocument();
  });

  it("names two of a crowd and counts the rest", async () => {
    served(unfinished([ANN, BO, CY, DI, EL], 0, 60));
    await opened();
    expect(await screen.findByText("60 of your staff haven't set up a second factor")).toBeInTheDocument();
    expect(screen.getByText(/so Ann Example, b2@site.test and 58 others can't get in yet\./)).toBeInTheDocument();
  });

  it("shows on Invites too, so the tabs stay where they are", async () => {
    served(unfinished([ANN]));
    await opened("/admin/people/invites");
    expect(await screen.findByText("1 of your staff hasn't set up a second factor")).toBeInTheDocument();
  });

  it("says so and offers another try when they can't be read, the list still there", async () => {
    let up = false;
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/unfinished": () => (up ? { status: 200, body: unfinished([ANN]) } : problem(500, "kernel.internal_error")),
    });
    await opened();
    expect(await screen.findByText("Who still has something to finish couldn't be loaded.")).toBeInTheDocument();
    expect(await screen.findByText("No one has an account yet.")).toBeInTheDocument();
    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("1 of your staff hasn't set up a second factor")).toBeInTheDocument();
  });
});

describe("the reminder", () => {
  const posts = (sent: Request[]) => sent.filter((request) => request.method === "POST" && request.url.endsWith("/unfinished/remind"));

  it("emails no one until the names have been seen and Send pressed", async () => {
    let done = false;
    const { sent } = served(unfinished([]), {
      "GET /api/auth/admin/unfinished": () => ({ status: 200, body: unfinished([needs("a1", "Ann Example", !done), needs("b2", null, !done)]) }),
      "POST /api/auth/admin/unfinished/remind": () => {
        done = true;
        return { status: 200, body: { reminded: 2 } };
      },
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Send a reminder" }));
    const dialog = within(screen.getByRole("dialog", { name: "Send a reminder" }));
    expect(dialog.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Ann Examplea1@site.test", "b2@site.test"]);
    expect(posts(sent)).toHaveLength(0);
    await userEvent.click(dialog.getByRole("button", { name: "Cancel" }));
    expect(posts(sent)).toHaveLength(0);

    await userEvent.click(screen.getByRole("button", { name: "Send a reminder" }));
    await userEvent.click(screen.getByRole("button", { name: "Send 2 emails" }));
    expect(await screen.findByText("Sent 2 reminders.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
    const [post] = posts(sent);
    expect(await post?.clone().json()).toEqual({ people: [ANN.id, BO.id] });
    // Reminded now, so there's no one to send another to today.
    expect(await screen.findByText(/can't get in yet\. They were reminded in the last day\./)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send a reminder" })).toBeNull();
    // The button that opened the dialog is gone, so the notices hold the focus.
    expect(screen.getByRole("group", { name: "Still to finish" })).toHaveFocus();
  });

  it("leaves out those reminded in the last day, and says so", async () => {
    const { sent } = served(unfinished([CY, needs("a1", "Ann Example", false)]), {
      "POST /api/auth/admin/unfinished/remind": { status: 200, body: { reminded: 1 } },
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Send a reminder" }));
    const dialog = within(screen.getByRole("dialog", { name: "Send a reminder" }));
    expect(dialog.getAllByRole("listitem")).toHaveLength(1);
    expect(dialog.getByText("Ann Example was reminded in the last day, so isn't sent another yet.")).toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "Send 1 email" }));
    expect(await screen.findByText("Sent 1 reminder.")).toBeInTheDocument();
    expect(await posts(sent)[0]?.clone().json()).toEqual({ people: [CY.id] });
  });

  it("says when no one needed one any more", async () => {
    served(unfinished([ANN]), { "POST /api/auth/admin/unfinished/remind": { status: 200, body: { reminded: 0 } } });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Send a reminder" }));
    await userEvent.click(screen.getByRole("button", { name: "Send 1 email" }));
    expect(await screen.findByText("No one needed a reminder any more.")).toBeInTheDocument();
  });

  it("stays open and says why when the site can't send mail", async () => {
    served(unfinished([ANN]), { "POST /api/auth/admin/unfinished/remind": problem(503, "kernel.mail_off") });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Send a reminder" }));
    await userEvent.click(screen.getByRole("button", { name: "Send 1 email" }));
    const dialog = within(screen.getByRole("dialog", { name: "Send a reminder" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("This site can't send mail yet, so the reminder would never arrive. Set up mail first.");
    expect(dialog.getByRole("button", { name: "Send 1 email" })).toBeEnabled();
  });
});

describe("after a person is changed on the page", () => {
  it("counts again once a role or a name is saved (Codex on #370)", async () => {
    const roles = [
      { id: "editor", name: "Editor", description: "", permissions: [], people: 0, builtin: true },
      { id: "member", name: "Member", description: "", permissions: [], people: 1, builtin: true },
    ];
    let saved: components["schemas"]["Person"] = { ...ROW, status: "active", verified: true };
    const { sent } = served(unfinished([]), {
      "GET /api/auth/admin/roles": { status: 200, body: { roles, permissions: [] } },
      "GET /api/auth/admin/unfinished": () => {
        const staff = saved.roles.includes("editor");
        const people = staff ? [{ id: saved.id, email: saved.email, name: saved.name, reminded_at: null, due: true }] : [];
        return { status: 200, body: { second_factor: { count: people.length, people }, unconfirmed: { count: 0, removed_after_days: 7 } } };
      },
      "GET /api/auth/admin/users": () => ({ status: 200, body: { items: [saved], next_cursor: null } }),
      [`PUT /api/auth/admin/users/${ROW.id}/roles`]: () => {
        saved = { ...saved, roles: ["editor", "member"] };
        return { status: 200, body: saved };
      },
      [`PUT /api/auth/admin/users/${ROW.id}/name`]: () => {
        saved = { ...saved, name: "Cy Example" };
        return { status: 200, body: saved };
      },
    });
    await opened();
    expect(screen.queryByText(/of your staff/)).toBeNull();
    await userEvent.click(await screen.findByRole("button", { name: `Open ${ROW.email}` }));
    let dialog = within(await screen.findByRole("dialog", { name: ROW.email }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Editor/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    expect(await screen.findByText("1 of your staff hasn't set up a second factor")).toBeInTheDocument();
    expect(screen.getByText(`Staff can't open the admin until they do, so ${ROW.email} can't get in yet.`)).toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: `Open ${ROW.email}` }));
    dialog = within(await screen.findByRole("dialog", { name: ROW.email }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Name" }), "Cy Example");
    await userEvent.click(dialog.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Staff can't open the admin until they do, so Cy Example can't get in yet.")).toBeInTheDocument();
    expect(sent.filter((request) => request.method === "GET" && request.url.endsWith("/unfinished"))).toHaveLength(3);
  });
});

describe("see who", () => {
  it("lists only those who haven't confirmed, finds among them, and goes back to everyone", async () => {
    const everyone = { ...ROW, id: "00000000-0000-4000-8000-0000000000a7", email: "a7@site.test", verified: true };
    const { sent } = served(unfinished([], 1), {
      "GET /api/auth/admin/users": (request) => {
        const query = new URL(request.url).searchParams;
        if (query.get("q")) return NONE;
        return { status: 200, body: { items: query.get("unconfirmed") === "true" ? [ROW] : [everyone, ROW], next_cursor: null } };
      },
    });
    await opened();
    await screen.findByText("a7@site.test");
    await userEvent.click(await screen.findByRole("link", { name: "See who" }));
    const few = within(await screen.findByRole("table", { name: "People who haven't confirmed their email, newest first" }));
    expect(few.getAllByRole("row")).toHaveLength(2);
    expect(screen.queryByText("a7@site.test")).toBeNull();
    expect(screen.getByText("Showing only people who haven't confirmed their email.")).toBeInTheDocument();

    await userEvent.type(screen.getByRole("searchbox", { name: "Search by name or email" }), "bo");
    expect(await screen.findByText("No one in this list matches. Try other words, or show everyone.")).toBeInTheDocument();
    const asked = sent.filter((r) => r.url.includes("/admin/users")).map((r) => new URL(r.url).search);
    expect(asked).toEqual(["", "?unconfirmed=true", "?q=bo&unconfirmed=true"]);

    await userEvent.clear(screen.getByRole("searchbox", { name: "Search by name or email" }));
    await userEvent.click(screen.getByRole("button", { name: "Show everyone" }));
    expect(await screen.findByText("a7@site.test")).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Search by name or email" })).toHaveFocus();
    expect(screen.queryByText("Showing only people who haven't confirmed their email.")).toBeNull();
  });

  it("goes together with Staff and Members, and starts from everyone each time", async () => {
    const { sent } = served(unfinished([], 1), {
      "GET /api/auth/admin/users": (request) => (new URL(request.url).searchParams.get("staff") === "true" ? NONE : { status: 200, body: { items: [ROW], next_cursor: null } }),
    });
    await opened("/admin/people?who=members");
    await screen.findByRole("table", { name: "Members, newest first" });
    // The notice counts everyone, so its list is everyone's too.
    await userEvent.click(await screen.findByRole("link", { name: "See who" }));
    await screen.findByRole("table", { name: "People who haven't confirmed their email, newest first" });
    expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(screen.getByRole("button", { name: "Members" }));
    await screen.findByRole("table", { name: "Members who haven't confirmed their email, newest first" });
    expect(screen.getByText("Showing only people who haven't confirmed their email.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Staff" }));
    expect(await screen.findByText("No one in this list has an email left to confirm.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show everyone" }));
    await screen.findByRole("table", { name: "People, newest first" });
    expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
    const asked = sent.filter((r) => r.url.includes("/admin/users")).map((r) => new URL(r.url).search);
    expect(asked).toEqual(["?staff=false", "?unconfirmed=true", "?staff=false&unconfirmed=true", "?staff=true&unconfirmed=true", ""]);
  });

  it("says so when everyone has confirmed since", async () => {
    served(unfinished([]));
    await opened("/admin/people?show=unconfirmed");
    expect(await screen.findByText("Everyone has confirmed their email.")).toBeInTheDocument();
  });
});
