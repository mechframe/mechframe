// The admin's People (K4.7): everyone with an account, found by name or
// address, fifty at a time, and a person's name (decision 0061) and roles
// changed within what you may change.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import type { components } from "../api/schema";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { roleName, roleWords, whyNotGrant, whyNotRename } from "./roleAccess";

type Person = components["schemas"]["Person"];
type RoleView = components["schemas"]["RoleView"];

beforeAll(async () => {
  await import("./People");
});

const ADMIN_HOLDS = ["auth.user.manage", "auth.role.assign", "auth.audit.read"];
const admin = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ADMIN_HOLDS });

const ROLES: RoleView[] = [
  { id: "owner", name: "Owner", description: "", permissions: ["auth.audit.read", "auth.role.assign", "auth.user.manage", "kernel.jobs.manage"], people: 1, builtin: true },
  { id: "admin", name: "Admin", description: "", permissions: ADMIN_HOLDS, people: 1, builtin: true },
  { id: "editor", name: "Editor", description: "Content", permissions: [], people: 0, builtin: true },
  { id: "member", name: "Member", description: "", permissions: [], people: 3, builtin: true },
  { id: "jobs-crew", name: "Jobs crew", description: "Retries jobs", permissions: ["kernel.jobs.manage"], people: 0, builtin: false },
];

function person(id: string, fields: Partial<Person>): Person {
  return {
    id: `00000000-0000-4000-8000-0000000000${id}`,
    email: `${id}@site.test`,
    name: null,
    roles: ["member"],
    verified: true,
    second_factor: false,
    status: "active",
    created_at: "2026-11-01T10:00:00Z",
    last_seen_at: "2026-11-18T10:00:00Z",
    ...fields,
  };
}

const ANN = person("a1", { name: "Ann Example", roles: ["admin", "member"], second_factor: true });
const BO = person("b2", { roles: ["editor"] });
const CY = person("c3", { verified: false, last_seen_at: null });
const DI = person("d4", { status: "suspended" });

function page(items: Person[], next: string | null = null): Answer {
  return { status: 200, body: { items, next_cursor: next } };
}

const BASE = {
  "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
  "GET /api/auth/admin/roles": { status: 200, body: { roles: ROLES, permissions: [] } },
  "GET /api/auth/admin/unfinished": { status: 200, body: { second_factor: { count: 0, people: [] }, unconfirmed: { count: 0, removed_after_days: 7 } } },
};

async function opened(session = admin) {
  renderApp({ path: "/admin/people", session });
  await screen.findByRole("heading", { level: 1, name: "People" });
  return within(await screen.findByRole("table", { name: "People, newest first" }));
}

describe("the people list", () => {
  it("names each person's roles, second factor, last visit and standing", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/users": page([ANN, BO, CY, DI]) });
    const table = await opened();
    await table.findAllByRole("button", { name: /^Open / });
    const rows = table.getAllByRole("row").slice(1);
    const cells = rows.map((row) =>
      within(row)
        .getAllByRole("cell")
        .filter((_, index) => index !== 3)
        .slice(0, 4)
        .map((cell) => cell.textContent),
    );
    expect(cells).toEqual([
      ["Ann Examplea1@site.test", "Admin", "On", "Active"],
      ["b2@site.test", "Editor", "Not set up", "Active"],
      ["c3@site.test", "Member", "Off", "Email not confirmed"],
      ["d4@site.test", "Member", "Off", "Suspended"],
    ]);
    expect(within(rows[2] as HTMLElement).getByText("Never")).toBeInTheDocument();
    expect(rows[0]?.querySelector("time")).toHaveAttribute("dateTime", "2026-11-18T10:00:00Z");
  });

  it("finds people by address once typing rests, and shows more on asking", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": (request) => {
        const query = new URL(request.url).searchParams;
        if (query.get("q") === "bo") return page([BO]);
        return query.get("cursor") === "next" ? page([CY]) : page([ANN], "next");
      },
    });
    const table = await opened();
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    await table.findByText("c3@site.test");
    await userEvent.type(screen.getByRole("searchbox", { name: "Search by name or email" }), "bo");
    const found = within(await screen.findByRole("table", { name: 'People whose name or email holds "bo", newest first' }));
    expect(found.getByText("b2@site.test")).toBeInTheDocument();
    const asked = sent.filter((request) => request.url.includes("/api/auth/admin/users")).map((r) => new URL(r.url).search);
    expect(asked).toEqual(["", "?cursor=next", "?q=bo"]);
  });

  it("keeps the people shown when the next ones can't be read, says so, and reads them again", async () => {
    // Every row went, and the page said the people list couldn't be loaded.
    let up = false;
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": (request) =>
        new URL(request.url).searchParams.get("cursor") !== "next" ? page([ANN], "next") : up ? page([CY]) : problem(500, "kernel.internal_error"),
    });
    const table = await opened();
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The next people couldn't be loaded.")).toBeInTheDocument();
    expect(table.getAllByRole("row")).toHaveLength(2);
    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await table.findByText("c3@site.test")).toBeInTheDocument();
    expect(screen.queryByText("The next people couldn't be loaded.")).toBeNull();
  });

  it("keeps staff, members or one of the site's own roles, with the search", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": (request) => {
        const query = new URL(request.url).searchParams;
        if (query.get("q")) return page([]);
        if (query.get("role") === "jobs-crew") return page([]);
        return page(query.get("staff") === "true" ? [ANN, BO] : query.get("staff") === "false" ? [CY] : [ANN, BO, CY]);
      },
    });
    await opened();
    const show = within(await screen.findByRole("group", { name: "Show" }));
    // The site's own roles by their own names; the built-in ones are Staff, or Members.
    expect(show.getAllByRole("button").map((chip) => chip.textContent)).toEqual(["All", "Staff", "Jobs crew", "Members"]);
    expect(show.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(show.getByRole("button", { name: "Staff" }));
    expect(within(await screen.findByRole("table", { name: "Staff, newest first" })).getAllByRole("row")).toHaveLength(3);
    expect(show.getByRole("button", { name: "Staff" })).toHaveAttribute("aria-pressed", "true");
    expect(show.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(show.getByRole("button", { name: "Members" }));
    expect(within(await screen.findByRole("table", { name: "Members, newest first" })).getByText("c3@site.test")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("searchbox", { name: "Search by name or email" }), "bo");
    expect(await screen.findByText("No one in this list matches. Try other words, or show everyone.")).toBeInTheDocument();
    await userEvent.clear(screen.getByRole("searchbox", { name: "Search by name or email" }));
    await screen.findByRole("table", { name: "Members, newest first" });

    await userEvent.click(show.getByRole("button", { name: "Jobs crew" }));
    expect(await screen.findByText("No one has the role Jobs crew yet.")).toBeInTheDocument();
    // Pressed again, it's everyone.
    await userEvent.click(show.getByRole("button", { name: "Jobs crew" }));
    await screen.findByRole("table", { name: "People, newest first" });
    expect(show.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
    const asked = sent.filter((request) => request.url.includes("/api/auth/admin/users")).map((r) => new URL(r.url).search);
    expect([...new Set(asked)]).toEqual(["", "?staff=true", "?staff=false", "?q=bo&staff=false", "?role=jobs-crew"]);
  });

  it("opens on whom its address asks for, once the roles are read, and on everyone for a role that's gone", async () => {
    const { sent } = routedFetch({ ...BASE, "GET /api/auth/admin/users": page([ANN]) });
    const asked = () => sent.filter((request) => request.url.includes("/api/auth/admin/users")).map((r) => new URL(r.url).search);
    const { unmount } = renderApp({ path: "/admin/people?who=role.jobs-crew", session: admin });
    await screen.findByRole("table", { name: "People with the role Jobs crew, newest first" });
    expect(asked()).toEqual(["?role=jobs-crew"]);
    unmount();
    sent.length = 0;
    renderApp({ path: "/admin/people?who=role.long-gone", session: admin });
    await screen.findByRole("table", { name: "People, newest first" });
    expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
    expect(asked()).toEqual([""]);
  });

  it("still keeps staff or members when the roles can't be read", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/roles": problem(500, "kernel.internal_error"), "GET /api/auth/admin/users": page([ANN]) });
    await opened();
    const show = within(await screen.findByRole("group", { name: "Show" }));
    expect(show.getAllByRole("button").map((chip) => chip.textContent)).toEqual(["All", "Staff", "Members"]);
  });

  it("waits for the roles again when its address asks for one and they can't be read (CodeRabbit on #372)", async () => {
    // It said All was pressed, and showed everyone, under an address that asks for a role.
    let up = false;
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/roles": () => (up ? BASE["GET /api/auth/admin/roles"] : problem(500, "kernel.internal_error")),
      "GET /api/auth/admin/users": page([ANN]),
    });
    const asked = () => sent.filter((request) => request.url.includes("/api/auth/admin/users")).map((r) => new URL(r.url).search);
    renderApp({ path: "/admin/people?who=role.jobs-crew", session: admin });
    expect(await screen.findByText("The roles couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("table")).toBeNull();
    expect(asked()).toEqual([]);
    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("table", { name: "People with the role Jobs crew, newest first" });
    expect(screen.getByRole("button", { name: "Jobs crew" })).toHaveAttribute("aria-pressed", "true");
    expect(asked()).toEqual(["?role=jobs-crew"]);
  });

  it("still shows everyone on asking when the roles can't be read", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/roles": problem(500, "kernel.internal_error"), "GET /api/auth/admin/users": page([ANN]) });
    renderApp({ path: "/admin/people?who=role.jobs-crew", session: admin });
    await userEvent.click(await screen.findByRole("button", { name: "All" }));
    expect(await screen.findByRole("table", { name: "People, newest first" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");
  });

  it("puts the focus on the search when a role saved takes the person off the list", async () => {
    let staff = true;
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": () => page(staff ? [BO] : []),
      [`PUT /api/auth/admin/users/${BO.id}/roles`]: () => {
        staff = false;
        return { status: 200, body: { ...BO, roles: ["member"] } };
      },
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Staff" }));
    const table = within(await screen.findByRole("table", { name: "Staff, newest first" }));
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Editor/ }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Member/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(screen.queryByText("b2@site.test")).toBeNull();
    expect(screen.getByRole("searchbox", { name: "Search by name or email" })).toHaveFocus();
  });

  it("offers another try when the list can't be read", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/users": problem(500, "kernel.internal_error") });
    renderApp({ path: "/admin/people", session: admin });
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("keeps the list and offers another try when the roles can't be read (CodeRabbit on #85)", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/users": page([ANN]), "GET /api/auth/admin/roles": problem(500, "kernel.internal_error") });
    renderApp({ path: "/admin/people", session: admin });
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(await screen.findByRole("table", { name: "People, newest first" })).toBeInTheDocument();
    expect(screen.getByText(/The roles/)).toBeInTheDocument();
  });

  it("opens for anyone on People, with the name and no roles without auth.role.assign", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/users": page([BO]) });
    const reader = testUser({ roles: ["member", "helper"], second_factor: true, permissions: ["auth.user.manage"] });
    const table = await opened(reader);
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    expect(dialog.getByRole("textbox", { name: "Name" })).toHaveValue("");
    expect(dialog.queryByRole("switch")).toBeNull();
    expect(dialog.queryByRole("button", { name: "Save roles" })).toBeNull();
    expect(dialog.getByRole("button", { name: "Close" })).toBeEnabled();
  });
});

describe("a person's name", () => {
  it("is saved on its own, the dialog left open under the new name", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([BO]),
      "PUT /api/auth/admin/users/00000000-0000-4000-8000-0000000000b2/name": { status: 200, body: { ...BO, name: "Bo Example" } },
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    expect(dialog.getByRole("button", { name: "Save name" })).toBeDisabled();
    await userEvent.type(dialog.getByRole("textbox", { name: "Name" }), "  Bo   Example ");
    await userEvent.click(dialog.getByRole("button", { name: "Save name" }));
    expect(await screen.findByRole("dialog", { name: "Bo Example" })).toBeInTheDocument();
    expect(dialog.getByRole("textbox", { name: "Name" })).toHaveValue("Bo Example");
    expect(dialog.getByRole("button", { name: "Save name" })).toBeDisabled();
    const put = sent.find((request) => request.method === "PUT");
    expect(await put?.json()).toEqual({ name: "  Bo   Example " });
    expect(await screen.findByText("Saved the name Bo Example.")).toBeInTheDocument();
  });

  it("is removed when emptied", async () => {
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([ANN]),
      "PUT /api/auth/admin/users/00000000-0000-4000-8000-0000000000a1/name": { status: 200, body: { ...ANN, name: null } },
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open Ann Example" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Ann Example" }));
    await userEvent.clear(dialog.getByRole("textbox", { name: "Name" }));
    await userEvent.click(dialog.getByRole("button", { name: "Save name" }));
    expect(await screen.findByRole("dialog", { name: "a1@site.test" })).toBeInTheDocument();
    expect(await screen.findByText("Removed the name.")).toBeInTheDocument();
  });

  it("is read-only, with the reason, for an owner when you aren't one", async () => {
    const owner = person("e5", { name: "Big Haas", roles: ["owner", "member"], second_factor: true });
    routedFetch({ ...BASE, "GET /api/auth/admin/users": page([owner]) });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open Big Haas" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Big Haas" }));
    expect(dialog.getByRole("textbox", { name: "Name" })).toHaveAttribute("readonly");
    expect(dialog.getByText("Only an owner changes an owner's name.")).toBeInTheDocument();
    expect(dialog.queryByRole("button", { name: "Save name" })).toBeNull();
  });

  it("says why the server refused, and stays open", async () => {
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([BO]),
      "PUT /api/auth/admin/users/00000000-0000-4000-8000-0000000000b2/name": problem(422, "kernel.invalid_request"),
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Name" }), "Bo");
    await userEvent.click(dialog.getByRole("button", { name: "Save name" }));
    expect(await dialog.findByText("A name is up to 120 characters, on one line.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "b2@site.test" })).toBeInTheDocument();
  });
});

describe("a person's roles", () => {
  it("are switched on and saved, a role you couldn't grant left as it is with its reason", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([BO]),
      "PUT /api/auth/admin/users/00000000-0000-4000-8000-0000000000b2/roles": { status: 200, body: { ...BO, roles: ["editor", "member"] } },
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    expect(dialog.getByRole("switch", { name: /^Owner/ })).toBeDisabled();
    expect(dialog.getByText("Only an owner grants or removes it.")).toBeInTheDocument();
    expect(dialog.getByRole("switch", { name: /^Jobs crew/ })).toBeDisabled();
    expect(dialog.getByRole("switch", { name: /^Editor/ })).toBeChecked();
    expect(dialog.getByRole("button", { name: "Save roles" })).toBeDisabled();
    // As every other dialog's: the way back first, then what it does, together at the right.
    expect(dialog.getByRole("button", { name: "Cancel" }).nextElementSibling).toBe(dialog.getByRole("button", { name: "Save roles" }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Member/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    const put = sent.find((request) => request.method === "PUT");
    expect(await put?.json()).toEqual({ roles: ["editor", "member"] });
    expect(await screen.findByText("Saved b2@site.test's roles.")).toBeInTheDocument();
  });

  it("reads the session again after you change your own roles (Codex on #85)", async () => {
    const me = person("01", { email: admin.email, roles: ["admin", "member"], second_factor: true });
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([{ ...me, id: admin.id }]),
      [`PUT /api/auth/admin/users/${admin.id}/roles`]: { status: 200, body: { ...me, id: admin.id, roles: ["admin", "editor", "member"] } },
      "GET /api/auth/session": { status: 200, body: { user: { ...admin, roles: ["admin", "editor", "member"] } } },
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: `Open ${admin.email}` }));
    const dialog = within(await screen.findByRole("dialog", { name: admin.email }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Editor/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    await waitFor(() => {
      expect(sent.some((request) => request.method === "GET" && request.url.endsWith("/api/auth/session"))).toBe(true);
    });
  });

  it("are shown as saved when the save lands while a search's first page is on its way (K4's gate)", async () => {
    const saved = { ...CY, roles: ["editor", "member"] };
    let committed = false;
    const { fetch, sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": () => page([committed ? saved : CY]),
      [`PUT /api/auth/admin/users/${CY.id}/roles`]: () => {
        committed = true;
        return { status: 200, body: saved };
      },
    });
    // The search's first page is read before the save commits, and answers after it.
    const answer = fetch.getMockImplementation();
    let searches = 0;
    let releaseSearch: () => void = () => undefined;
    fetch.mockImplementation((request: Request) => {
      const reply = answer?.(request) ?? Promise.reject(new TypeError("Failed to fetch"));
      const searching = request.method === "GET" && new URL(request.url).searchParams.has("q");
      if (!searching || searches++ > 0) return reply;
      return new Promise<Response>((resolve) => {
        releaseSearch = () => {
          resolve(reply);
        };
      });
    });
    const table = await opened();
    await userEvent.type(screen.getByRole("searchbox", { name: "Search by name or email" }), "c3");
    await userEvent.click(table.getByRole("button", { name: "Open c3@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "c3@site.test" }));
    await waitFor(() => {
      expect(sent.some((request) => new URL(request.url).searchParams.get("q") === "c3")).toBe(true);
    });
    await userEvent.click(dialog.getByRole("switch", { name: /^Editor/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    await waitFor(() => {
      expect(committed).toBe(true);
    });
    releaseSearch();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    const found = within(await screen.findByRole("table", { name: 'People whose name or email holds "c3", newest first' }));
    expect(await found.findByText("Editor")).toBeInTheDocument();
    expect(found.getByText("Not set up")).toBeInTheDocument();
  });

  it("can't be dismissed while its save is on its way, so the save can't close another person's (CodeRabbit on #85)", async () => {
    const { fetch } = routedFetch({ ...BASE, "GET /api/auth/admin/users": page([BO]) });
    const answer = fetch.getMockImplementation();
    let release: () => void = () => undefined;
    fetch.mockImplementation((request: Request) => {
      if (request.method !== "PUT") return answer?.(request) ?? Promise.reject(new TypeError("Failed to fetch"));
      return new Promise((resolve) => {
        release = () => {
          resolve(new Response(JSON.stringify({ ...BO, roles: ["editor", "member"] }), { status: 200, headers: { "content-type": "application/json" } }));
        };
      });
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open b2@site.test" }));
    const dialog = within(await screen.findByRole("dialog", { name: "b2@site.test" }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Member/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    expect(dialog.getByRole("button", { name: "Cancel" })).toBeDisabled();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "b2@site.test" })).toBeInTheDocument();
    release();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("says why the server refused, and stays open", async () => {
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": page([ANN]),
      "PUT /api/auth/admin/users/00000000-0000-4000-8000-0000000000a1/roles": problem(409, "auth.last_owner"),
    });
    const table = await opened();
    await userEvent.click(await table.findByRole("button", { name: "Open Ann Example" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Ann Example" }));
    await userEvent.click(dialog.getByRole("switch", { name: /^Admin/ }));
    await userEvent.click(dialog.getByRole("button", { name: "Save roles" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("The site's last owner stays an owner.");
  });
});

describe("role words", () => {
  it("leaves a member's role out of a row beside any other", async () => {
    const { shownRoles } = await import("./People");
    expect(shownRoles(["admin", "member"])).toEqual(["admin"]);
    expect(shownRoles(["member"])).toEqual(["member"]);
    expect(shownRoles([])).toEqual([]);
  });

  it("names a role from the roles read, or from its id without it", () => {
    expect(roleName("jobs-crew", ROLES)).toBe("Jobs crew");
    expect(roleName("beat-makers")).toBe("Beat makers");
    expect(roleWords(["member", "jobs-crew"], ROLES)).toBe("Jobs crew");
    expect(roleWords(["member"])).toBe("Member");
  });

  it("says ahead whose name the server will refuse to change", () => {
    const held = new Set(ADMIN_HOLDS);
    expect(whyNotRename(["owner", "member"], ROLES, held, true)).toBeNull();
    expect(whyNotRename(["owner", "member"], ROLES, held, false)).toBe("Only an owner changes an owner's name.");
    expect(whyNotRename(["admin", "member"], ROLES, held, false)).toBeNull();
    expect(whyNotRename(["member"], ROLES, new Set(), false)).toBeNull();
    expect(whyNotRename(["jobs-crew"], ROLES, held, false)).toMatch(/^They hold permissions you don't/);
  });

  it("says ahead what the server will refuse to grant", () => {
    const held = new Set(ADMIN_HOLDS);
    const [owner, adminRole, , member, crew] = ROLES as [RoleView, RoleView, RoleView, RoleView, RoleView];
    expect(whyNotGrant(owner, held, false)).toBe("Only an owner grants or removes it.");
    expect(whyNotGrant(adminRole, held, false)).toBeNull();
    expect(whyNotGrant({ ...member, permissions: ["shop.order.manage"] }, held, false)).toBeNull();
    expect(whyNotGrant(crew, held, false)).toBe("It carries permissions you don't hold.");
    expect(whyNotGrant(crew, held, true)).toBeNull();
  });
});
