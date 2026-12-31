// The admin's Invites (decision 0099): an address invited with its role
// already set, and the invites waiting or lately ended, each resent or taken
// back by someone who could have sent it.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import { problem, routedFetch, type Answer } from "../test-fetch";
import { invitable, type Invite } from "./Invites";
import type { RoleView } from "./roleAccess";

beforeAll(async () => {
  await Promise.all([import("./Invites"), import("./People"), import("./Roles")]);
});

const HOLDS = ["auth.user.manage", "auth.role.assign", "auth.audit.read"];
const admin = testUser({ roles: ["member", "admin"], second_factor: true, permissions: HOLDS });
const reader = testUser({ roles: ["member", "helper"], second_factor: true, permissions: ["auth.user.manage"] });
const PATH = "/admin/people/invites";

function role(id: string, name: string, permissions: string[], builtin = true): RoleView {
  return { id, name, description: "", permissions, people: 0, builtin };
}
const ROLES: RoleView[] = [
  role("owner", "Owner", [...HOLDS, "kernel.jobs.manage"]),
  role("admin", "Admin", HOLDS),
  role("editor", "Editor", []),
  role("member", "Member", []),
  role("artist", "Artist", [], false),
  role("jobs-crew", "Jobs crew", ["kernel.jobs.manage"], false),
];

const DAY = 24 * 60 * 60 * 1000;
const inDays = (days: number) => new Date(Date.now() + days * DAY).toISOString();

function invite(id: string, fields: Partial<Invite> = {}): Invite {
  return {
    id: `00000000-0000-4000-8000-0000000000${id}`,
    email: `${id}@new.test`,
    role: "artist",
    invited_by: { id: "00000000-0000-4000-8000-0000000000aa", name: "Big Haas" },
    sent_at: inDays(-1),
    ends_at: inDays(6),
    status: "waiting",
    ...fields,
  };
}
const A1 = invite("a1");
const B2 = invite("b2", { role: "jobs-crew", invited_by: { id: "00000000-0000-4000-8000-0000000000bb", name: null } });
const C3 = invite("c3", { role: "member", sent_at: inDays(-9), ends_at: inDays(-2), status: "ended" });
const D4 = invite("d4", { status: "ended" });

function listed(items: Invite[], next: string | null = null): Answer {
  return { status: 200, body: { items, next_cursor: next } };
}

const BASE = {
  "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
  "GET /api/auth/admin/roles": { status: 200, body: { roles: ROLES, permissions: [] } },
  "GET /api/auth/admin/unfinished": { status: 200, body: { second_factor: { count: 0, people: [] }, unconfirmed: { count: 0, removed_after_days: 7 } } },
  "GET /api/auth/admin/invites": listed([A1, B2, C3, D4]),
};
const SEND = "POST /api/auth/admin/invites";

async function opened(session = admin, path = PATH) {
  const app = renderApp({ path, session });
  await screen.findByRole("heading", { level: 1, name: "People" });
  return app;
}

const roleSelect = () => screen.findByRole("combobox", { name: "Role" });

async function typed(address: string) {
  await userEvent.type(await screen.findByRole("textbox", { name: "Email" }), address);
  await userEvent.click(screen.getByRole("button", { name: "Send invite" }));
}

describe("the Invites tab", () => {
  it("stands beside People, each tab a page, the open one marked", async () => {
    routedFetch(BASE);
    await opened();
    const tabs = within(screen.getByRole("navigation", { name: "People" }));
    expect(tabs.getByRole("link", { name: "Invites" })).toHaveAttribute("aria-current", "page");
    expect(tabs.getByRole("link", { name: "People" })).not.toHaveAttribute("aria-current");
    expect(tabs.getByRole("link", { name: "People" })).toHaveAttribute("href", "/admin/people");
    await waitFor(() => {
      expect(document.title).toMatch(/^Invites/);
    });
  });

  it("is reached from People and from Roles by those who may invite, and by no one else", async () => {
    const answers = {
      ...BASE,
      "GET /api/auth/admin/users": { status: 200, body: { items: [], next_cursor: null } },
    };
    for (const path of ["/admin/people", "/admin/roles"]) {
      routedFetch(answers);
      const able = renderApp({ path, session: admin });
      expect(await screen.findByRole("link", { name: "Invite someone" })).toHaveAttribute("href", PATH);
      able.unmount();
      routedFetch(answers);
      const unable = renderApp({ path, session: reader });
      await screen.findByRole("heading", { level: 1 });
      expect(screen.queryByRole("link", { name: "Invite someone" })).toBeNull();
      // No empty box either: at 390 it would wrap to a row of its own.
      expect(document.querySelector(".mf-admin-page-actions")).toBeNull();
      unable.unmount();
    }
  });

  it("puts the focus in the address on Invite someone", async () => {
    routedFetch(BASE);
    await opened();
    const address = await screen.findByRole("textbox", { name: "Email" });
    await userEvent.click(screen.getByRole("button", { name: "Invite someone" }));
    expect(address).toHaveFocus();
  });

  it("only lists them for someone who can't give roles", async () => {
    routedFetch(BASE);
    await opened(reader);
    const table = within(await screen.findByRole("table", { name: "Invites, newest first" }));
    expect(table.getByText("a1@new.test")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /invite/i })).toBeNull();
    expect(screen.queryByRole("textbox", { name: "Email" })).toBeNull();
  });
});

describe("the roles offered", () => {
  const ids = (roles: RoleView[]) => roles.map((each) => each.id);

  it("are the site's own, then the built-in from the least, never owner, and only those you hold all of", () => {
    expect(ids(invitable(ROLES, new Set(HOLDS), false))).toEqual(["artist", "member", "editor", "admin"]);
    expect(ids(invitable(ROLES, new Set(), true))).toEqual(["artist", "jobs-crew", "member", "editor", "admin"]);
  });

  it("start at the one a link asks for", async () => {
    routedFetch(BASE);
    await opened(admin, `${PATH}?role=editor`);
    expect(await roleSelect()).toHaveValue("editor");
  });

  it("say so when the link asks for one you can't give", async () => {
    routedFetch(BASE);
    await opened(admin, `${PATH}?role=jobs-crew`);
    const select = await roleSelect();
    expect(select).toHaveValue("artist");
    expect(select).toHaveAccessibleDescription("You can't invite someone as Jobs crew.");
    await userEvent.selectOptions(select, "editor");
    expect(select).not.toHaveAccessibleDescription();
  });
});

describe("sending an invite", () => {
  it("sends the address and the role, says so, and reads the list again", async () => {
    let made = false;
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/invites": () => listed(made ? [invite("e5", { email: "new@site.test" })] : []),
      [SEND]: () => {
        made = true;
        return { status: 201, body: invite("e5", { email: "new@site.test" }) };
      },
    });
    await opened();
    expect(await screen.findByText("No invite is waiting.")).toBeInTheDocument();
    await userEvent.selectOptions(await roleSelect(), "editor");
    await typed("  new@site.test ");
    expect(await screen.findByText("Sent an invite to new@site.test.")).toBeInTheDocument();
    const table = within(await screen.findByRole("table", { name: "Invites, newest first" }));
    expect(table.getByText("new@site.test")).toBeInTheDocument();
    const post = sent.find((request) => request.method === "POST");
    expect(await post?.clone().json()).toEqual({ email: "new@site.test", role: "editor" });
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveValue("");
  });

  it("asks for an address before it sends anything", async () => {
    const { sent } = routedFetch(BASE);
    await opened();
    await typed("not an address");
    expect(screen.getByRole("textbox", { name: "Email" })).toHaveAccessibleDescription(expect.stringContaining("Enter one email address") as string);
    expect(sent.some((request) => request.method === "POST")).toBe(false);
  });

  it("finds someone who has an account in People instead", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/users": { status: 200, body: { items: [], next_cursor: null } },
      [SEND]: problem(409, "auth.invite_has_account"),
    });
    const { router } = await opened();
    await typed("ann@site.test");
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Email" })).toHaveAccessibleDescription(expect.stringContaining("already has an account") as string);
    });
    await userEvent.click(screen.getByRole("link", { name: "Find them in People" }));
    expect(await screen.findByRole("searchbox", { name: "Search by name or email" })).toHaveValue("ann@site.test");
    await waitFor(() => {
      expect(sent.some((request) => new URL(request.url).searchParams.get("q") === "ann@site.test")).toBe(true);
    });
    // Kept in the move, never in the address bar, the history's or a log's.
    expect(router.state.location.search).toBe("");
  });

  for (const [code, words] of [
    ["auth.invite_waiting", "already has an invite waiting"],
    ["auth.role_not_yours", "whose permissions you all hold"],
    ["auth.role_unknown", "just deleted"],
    ["kernel.mail_off", "can't send mail yet"],
  ] as const) {
    it(`says why the server refused with ${code}, and keeps what was typed`, async () => {
      routedFetch({ ...BASE, [SEND]: problem(409, code) });
      await opened();
      await typed("ann@site.test");
      expect(await screen.findByText(new RegExp(words))).toBeInTheDocument();
      expect(screen.getByRole("textbox", { name: "Email" })).toHaveValue("ann@site.test");
      expect(screen.queryByRole("link", { name: "Find them in People" })).toBeNull();
    });
  }
});

describe("the invites", () => {
  it("say who, their role, when, and who invited them", async () => {
    routedFetch(BASE);
    await opened();
    const table = within(await screen.findByRole("table", { name: "Invites, newest first" }));
    await table.findAllByText("Artist");
    const rows = table.getAllByRole("row").slice(1);
    const cells = rows.map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent));
    expect(cells.map((row) => row.slice(0, 2))).toEqual([
      ["a1@new.testInvited by Big Haas", "Artist"],
      ["b2@new.test", "Jobs crew"],
      ["c3@new.testInvited by Big Haas", "Member"],
      ["d4@new.testInvited by Big Haas", "Artist"],
    ]);
    expect(cells[0]?.[2]).toMatch(/^Sent .+, ends .+$/);
    expect(cells[2]?.[2]).toMatch(/^Sent .+, ended .+$/);
    expect(cells[3]?.[2]).toMatch(/^Sent .+, ended earlyIts sender can no longer send it$/);
  });

  it("leave Resend and Revoke off one whose role you can't give", async () => {
    routedFetch(BASE);
    await opened();
    expect(await screen.findByRole("button", { name: "Resend the invite to a1@new.test" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /b2@new\.test/ })).toBeNull();
  });

  it("send a new link on Resend, and say the old one is over", async () => {
    const { sent } = routedFetch({ ...BASE, [`POST /api/auth/admin/invites/${A1.id}/resend`]: { status: 200, body: A1 } });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Resend the invite to a1@new.test" }));
    expect(await screen.findByText("Sent a1@new.test a new link. The old one no longer works.")).toBeInTheDocument();
    expect(sent.filter((request) => request.method === "POST")).toHaveLength(1);
  });

  it("go on Revoke, the focus kept in the list", async () => {
    let gone = false;
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/invites": () => listed(gone ? [C3] : [A1, C3]),
      [`DELETE /api/auth/admin/invites/${A1.id}`]: () => {
        gone = true;
        return { status: 204 };
      },
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Revoke the invite to a1@new.test" }));
    expect(await screen.findByText("Revoked the invite to a1@new.test.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Revoke the invite to a1@new.test" })).toBeNull();
    });
    expect(screen.getByRole("group", { name: "Invites" })).toHaveFocus();
  });

  it("read again when one was just accepted or revoked elsewhere", async () => {
    let gone = false;
    routedFetch({
      ...BASE,
      "GET /api/auth/admin/invites": () => listed(gone ? [C3] : [A1, C3]),
      [`POST /api/auth/admin/invites/${A1.id}/resend`]: () => {
        gone = true;
        return problem(404, "auth.invite_not_found");
      },
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Resend the invite to a1@new.test" }));
    expect(await screen.findByText("This invite was just accepted or revoked.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText("a1@new.test")).toBeNull();
    });
  });

  it("show more on asking", async () => {
    const { sent } = routedFetch({
      ...BASE,
      "GET /api/auth/admin/invites": (request) => (new URL(request.url).searchParams.get("cursor") === "next" ? listed([C3]) : listed([A1], "next")),
    });
    await opened();
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("c3@new.test")).toBeInTheDocument();
    expect(sent.filter((request) => request.url.includes("/admin/invites")).map((request) => new URL(request.url).search)).toEqual(["", "?cursor=next"]);
  });

  it("offer another try when they can't be read", async () => {
    routedFetch({ ...BASE, "GET /api/auth/admin/invites": problem(500, "kernel.internal_error") });
    await opened();
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
