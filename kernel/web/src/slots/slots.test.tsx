import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithKernel, testUser } from "../../testing";
import { defineModule } from "../modules";
import { SESSION_KEY } from "../session/session";
import { ADMIN_SECTIONS, adminSidebar } from "./sidebar";
import { SlotOutlet, useSlot, type Placed } from "./slots";
import type { LinkEntry } from "./types";

const part = (words: string) => () => Promise.resolve({ default: () => <span>{words}</span> });

const blog = defineModule({
  id: "blog",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "nav.public": [
      { label: "Blog", to: "/blog" },
      { label: "Drafts", to: "/blog/drafts", permission: "blog.post.write" },
    ],
    "site.footer": [{ lazy: part("Blog footer") }],
  },
});

const shop = defineModule({
  id: "shop",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "nav.public": [{ label: "Shop", to: "/shop" }],
    "site.footer": [
      {
        lazy: () =>
          Promise.resolve({
            default: () => {
              throw new Error("the shop's footer broke");
            },
          }),
      },
      { lazy: part("Shop footer") },
    ],
  },
});

function Labels() {
  return <output>{useSlot("nav.public").map((entry) => `${entry.module}:${entry.label}`).join(",")}</output>;
}

describe("useSlot", () => {
  it("gives the entries of the modules on, in their order", () => {
    renderWithKernel(<Labels />, { modules: [blog, shop] });
    expect(screen.getByRole("status")).toHaveTextContent("blog:Blog,shop:Shop");
  });

  it("leaves out a module that's off", () => {
    renderWithKernel(<Labels />, { modules: [blog, shop], on: ["shop"] });
    expect(screen.getByRole("status")).toHaveTextContent(/^shop:Shop$/);
  });

  it("shows an entry with a permission to those who hold it", () => {
    renderWithKernel(<Labels />, {
      modules: [blog],
      session: testUser({ roles: ["member", "editor"], permissions: ["blog.post.write"] }),
    });
    expect(screen.getByRole("status")).toHaveTextContent("blog:Blog,blog:Drafts");
  });

  it("offers a refs.upload only to those who hold its permission (decision 0081)", () => {
    const music = defineModule({
      id: "music",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "refs.upload": [
          {
            type: "music.track",
            label: "Upload a track",
            hint: "WAV or MP3.",
            into: "Music",
            accept: ".wav,.mp3",
            multiple: true,
            permission: "music.release.manage",
            lazy: () => Promise.resolve({ default: { upload: () => Promise.resolve({ id: "1", title: "t" }) } }),
          },
        ],
      },
    });
    function Offers() {
      return <output>{useSlot("refs.upload").map((offer) => `${offer.type}:${offer.label}`).join(",")}</output>;
    }
    const { unmount } = renderWithKernel(<Offers />, { modules: [music] });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    unmount();
    renderWithKernel(<Offers />, {
      modules: [music],
      session: testUser({ roles: ["member", "editor"], permissions: ["music.release.manage"] }),
    });
    expect(screen.getByRole("status")).toHaveTextContent("music.track:Upload a track");
  });

  it("is empty until the modules on are known", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));
    renderWithKernel(<Labels />, { modules: [blog], on: "loading" });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("names each entry by its module and place in that module's list, whatever is filtered out", () => {
    function Keys() {
      return <output>{useSlot("nav.public").map((entry) => entry.key).join(",")}</output>;
    }
    renderWithKernel(<Keys />, { modules: [blog, shop] });
    expect(screen.getByRole("status")).toHaveTextContent("blog:nav.public:0,shop:nav.public:0");
  });
});

describe("SlotOutlet", () => {
  it("shows a menu's links", () => {
    renderWithKernel(<SlotOutlet name="nav.public" label="Site" />, { modules: [blog, shop] });
    expect(screen.getByRole("list", { name: "Site" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Shop" })).toHaveAttribute("href", "/shop");
  });

  it("shows nothing for an empty slot", () => {
    const { container } = renderWithKernel(<SlotOutlet name="nav.member" />, { modules: [blog] });
    expect(container).toBeEmptyDOMElement();
  });

  it("shows each part, one failing in its own boundary while the rest stay", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    renderWithKernel(<SlotOutlet name="site.footer" />, { modules: [blog, shop] });
    expect(await screen.findByText("Blog footer")).toBeInTheDocument();
    expect(await screen.findByText("Shop footer")).toBeInTheDocument();
    expect(await screen.findByText(/This part didn't load/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/This part didn't load/)).toBeInTheDocument(); // it fails again, still alone
    expect(screen.getByText("Shop footer")).toBeInTheDocument();
  });

  it("loads a part again on Try again when its code didn't arrive the first time (cubic, CodeRabbit on #79)", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    let tries = 0;
    const flaky = defineModule({
      id: "flaky",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "site.footer": [
          {
            lazy: () => {
              tries += 1;
              return tries === 1
                ? Promise.reject(new TypeError("Failed to fetch dynamically imported module"))
                : Promise.resolve({ default: () => <span>Flaky footer</span> });
            },
          },
        ],
      },
    });
    renderWithKernel(<SlotOutlet name="site.footer" />, { modules: [flaky] });
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Flaky footer")).toBeInTheDocument();
    expect(tries).toBe(2);
  });

  it("keeps each part's own boundary when an entry before it is hidden (cubic, CodeRabbit on #79)", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const guarded = defineModule({
      id: "guarded",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "admin.dashboard.widget": [
          {
            permission: "x.see",
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("the first widget broke");
                },
              }),
          },
          { lazy: part("Second widget") },
        ],
      },
    });
    const editor = testUser({ roles: ["member", "editor"], permissions: ["x.see"] });
    const { queryClient } = renderWithKernel(<SlotOutlet name="admin.dashboard.widget" />, {
      modules: [guarded],
      session: editor,
    });
    expect(await screen.findByText("Second widget")).toBeInTheDocument();
    expect(await screen.findByText(/This part didn't load/)).toBeInTheDocument();
    act(() => {
      queryClient.setQueryData(SESSION_KEY, { ...editor, permissions: [] });
    });
    await waitFor(() => {
      expect(screen.queryByText(/This part didn't load/)).toBeNull();
    });
    expect(screen.getByText("Second widget")).toBeInTheDocument();
  });
});

describe("the admin sidebar's order", () => {
  const entry = (label: string, section?: string): Placed<"nav.admin"> =>
    section === undefined
      ? { label, to: `/admin/${label}`, module: "m", key: label }
      : { label, to: `/admin/${label}`, section, module: "m", key: label };

  it("is Dashboard, the sections in the site's order then the rest as they come, People and access, Settings", () => {
    const groups = adminSidebar(
      [entry("posts", "Content"), entry("orders", "Shop"), entry("loose"), entry("pages", "Content"), entry("odd", "Other")],
      [
        { label: "Shop", icon: "shop" },
        { label: "Content", icon: "document" },
        { label: "Unused", icon: "close" },
      ],
      () => true,
    );
    expect(groups.map((group) => [group.label, group.icon, group.items.map((item) => item.label)])).toEqual([
      [undefined, undefined, ["Dashboard", "loose"]],
      ["Shop", "shop", ["orders"]],
      ["Content", "document", ["posts", "pages"]],
      ["Other", undefined, ["odd"]],
      ["Community", undefined, ["Moderation queue"]],
      ["People and access", "lock", ["People", "Roles", "Activity"]],
      ["Settings", "settings", ["Site", "Features", "System"]],
    ]);
  });

  it("puts the kernel's Moderation queue in Community, between Channels and Comments to approve (decision 0078)", () => {
    const entries = [entry("Comments to approve", "Community"), entry("Channels", "Community")].map((each, at) => ({
      ...each,
      to: at === 0 ? "/admin/comments" : "/admin/community",
    }));
    const community = (can: (permission: string) => boolean) =>
      adminSidebar(entries, ADMIN_SECTIONS, can).find((group) => group.label === "Community")?.items.map((item) => item.label);
    expect(community(() => true)).toEqual(["Channels", "Moderation queue", "Comments to approve"]);
    expect(community((permission) => permission !== "kernel.moderation.act")).toEqual(["Channels", "Comments to approve"]);
  });

  it("puts Marketplace's and Collective's pages in the boards' order, whichever module came first (VM Website's PF4)", () => {
    const at = (label: string, section: string, to: string): Placed<"nav.admin"> => ({ label, to, section, module: "m", key: label });
    const entries = [
      at("Downloads", "Marketplace", "/admin/downloads"),
      at("Payments", "Marketplace", "/admin/payments"),
      at("Portfolio", "Collective", "/admin/portfolio"),
      at("Members", "Collective", "/admin/roster"),
      at("Products", "Marketplace", "/admin/shop/products"),
      at("Orders", "Marketplace", "/admin/shop/orders"),
    ];
    const pages = (section: string) =>
      adminSidebar(entries, ADMIN_SECTIONS, () => false).find((group) => group.label === section)?.items.map((item) => item.label);
    expect(pages("Marketplace")).toEqual(["Products", "Orders", "Downloads", "Payments"]);
    expect(pages("Collective")).toEqual(["Members", "Portfolio"]);
  });

  it("drops the kernel's links the person can't open, and an empty group", () => {
    const groups = adminSidebar([], [], (permission) => permission === "kernel.module.manage");
    expect(groups.map((group) => group.items.map((item) => item.label))).toEqual([["Dashboard"], ["Features"]]);
  });

  it("names a section once, however often the site lists it (cubic on #79)", () => {
    const groups = adminSidebar(
      [entry("posts", "Content")],
      [
        { label: "Content", icon: "document" },
        { label: "Content", icon: "people" },
      ],
      () => false,
    );
    expect(groups.map((group) => [group.label, group.icon, group.items.length])).toEqual([
      [undefined, undefined, 1],
      ["Content", "document", 1],
    ]);
  });

  it("has the boards' sections for a site that gives none, so a module's group has its icon (VM Website's AdminMedia board)", () => {
    const groups = adminSidebar([entry("media", "Content"), entry("music", "Music")], ADMIN_SECTIONS, () => false);
    expect(groups.map((group) => [group.label, group.icon])).toEqual([
      [undefined, undefined],
      ["Music", "music"],
      ["Content", "document"],
    ]);
  });

  it("keeps an entry's icon", () => {
    const [top] = adminSidebar([{ label: "x", to: "/admin/x", icon: "bell", module: "m", key: "m:0" }], [], () => false);
    expect(top?.items[1]).toEqual({ label: "x", to: "/admin/x", icon: "bell" });
  });

  it("puts a section's pages in the order the site lists them, then the rest as they come", () => {
    const groups = adminSidebar(
      [entry("posts", "Content"), entry("media", "Content"), entry("pages", "Content"), entry("odd", "Content")],
      [
        { label: "Content", icon: "document", pages: ["/admin/pages", "/admin/gone", "/admin/posts"] },
        { label: "Content", icon: "people", pages: ["/admin/odd"] },
      ],
      () => false,
    );
    expect(groups[1]?.items.map((item) => item.label)).toEqual(["pages", "posts", "media", "odd"]);
  });

  it("draws a page once, however often its section lists it (CodeRabbit on #140)", () => {
    const groups = adminSidebar(
      [entry("posts", "Content"), entry("pages", "Content")],
      [{ label: "Content", icon: "document", pages: ["/admin/pages", "/admin/posts", "/admin/pages"] }],
      () => false,
    );
    expect(groups[1]?.items.map((item) => item.label)).toEqual(["pages", "posts"]);
  });

  it("has the boards' order in Content: Pages, Blog, Newsletter, Inbox, Media (VM Website's admin boards)", () => {
    const placed = (label: string, to: string): Placed<"nav.admin"> => ({ label, to, section: "Content", module: "m", key: to });
    const groups = adminSidebar(
      [
        placed("Blog", "/admin/blog"),
        placed("Newsletter", "/admin/campaigns"),
        placed("Inbox", "/admin/contact"),
        placed("Media", "/admin/media"),
        placed("Pages", "/admin/pages"),
      ],
      ADMIN_SECTIONS,
      () => false,
    );
    expect(groups[1]?.items.map((item) => item.label)).toEqual(["Pages", "Blog", "Newsletter", "Inbox", "Media"]);
  });
});

describe("links any of several permissions open (decision 0097)", () => {
  const either = { anyOf: ["blog.post.write", "blog.post.publish"] };
  const hub = defineModule({
    id: "blog",
    routes: { public: [], member: [], admin: [] },
    slots: {
      "nav.admin": [
        { label: "Posts", to: "/admin/blog" },
        { label: "Desk", to: "/admin/blog/desk", permission: either },
      ],
    },
  });

  function AdminLabels() {
    return <output>{useSlot("nav.admin").map((entry) => entry.label).join(",")}</output>;
  }

  it.each(["blog.post.write", "blog.post.publish"])("shows a nav.admin entry naming anyOf to a holder of %s", (key) => {
    renderWithKernel(<AdminLabels />, { modules: [hub], session: testUser({ roles: ["member", "editor"], permissions: [key] }) });
    expect(screen.getByRole("status")).toHaveTextContent("Posts,Desk");
  });

  it("hides it from someone who holds neither", () => {
    renderWithKernel(<AdminLabels />, {
      modules: [hub],
      session: testUser({ roles: ["member", "editor"], permissions: ["shop.order.manage"] }),
    });
    expect(screen.getByRole("status")).toHaveTextContent(/^Posts$/);
  });

  it("leaves out a loaded link whose permission isn't a key or an anyOf of two or more, with a warning", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const pages = defineModule({
      id: "pages",
      routes: { public: [], member: [], admin: [] },
      slots: { "nav.public": [{ label: "Fixed", to: "/fixed" }] },
      links: {
        "nav.public": () =>
          Promise.resolve([
            { label: "Odd", to: "/odd", permission: { anyOf: "pages.page.write" } },
            { label: "Lone", to: "/lone", permission: { anyOf: ["pages.page.write"] } },
            { label: "About", to: "/about" },
          ] as unknown as LinkEntry[]),
      },
    });
    renderWithKernel(<Labels />, {
      modules: [pages],
      session: testUser({ roles: ["member", "editor"], permissions: ["pages.page.write"] }),
    });
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/^pages:Fixed,pages:About$/);
    });
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("permission"), expect.anything());
    warn.mockRestore();
  });
});

describe("links a module loads (decision 0056)", () => {
  const menu = (load: () => Promise<{ label: string; to: string; permission?: string }[]>) =>
    defineModule({
      id: "pages",
      routes: { public: [], member: [], admin: [] },
      slots: { "nav.public": [{ label: "Fixed", to: "/fixed" }] },
      links: { "nav.public": load },
    });

  it("puts a module's loaded links after its fixed ones, and before the next module's", async () => {
    const pages = menu(() => Promise.resolve([{ label: "About", to: "/about" }, { label: "Credits", to: "/credits" }]));
    renderWithKernel(<Labels />, { modules: [pages, shop] });
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("pages:Fixed,pages:About,pages:Credits,shop:Shop");
    });
  });

  it("asks nothing of a module that's off", async () => {
    const load = vi.fn(() => Promise.resolve([{ label: "About", to: "/about" }]));
    renderWithKernel(<Labels />, { modules: [menu(load), shop], on: ["shop"] });
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/^shop:Shop$/);
    });
    expect(load).not.toHaveBeenCalled();
  });

  it("keeps the fixed entries and the other modules' when a load fails", async () => {
    const load = vi.fn(() => Promise.reject(new Error("the menu didn't load")));
    renderWithKernel(<Labels />, { modules: [menu(load), shop] });
    await waitFor(() => {
      expect(load).toHaveBeenCalled();
    });
    expect(screen.getByRole("status")).toHaveTextContent(/^pages:Fixed,shop:Shop$/);
  });

  it("leaves out a loaded link that isn't a path on this site, and one the person may not see", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const pages = menu(() =>
      Promise.resolve([
        { label: "Away", to: "https://elsewhere.test/" },
        { label: "Drafts", to: "/drafts", permission: "pages.page.write" },
        { label: "About", to: "/about" },
      ]),
    );
    renderWithKernel(<Labels />, { modules: [pages] });
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/^pages:Fixed,pages:About$/);
    });
    expect(warn).toHaveBeenCalledWith(expect.stringContaining("isn't a path on this site"), expect.anything());
  });

  it("gives SlotOutlet the loaded links as links", async () => {
    const footer = defineModule({
      id: "pages",
      routes: { public: [], member: [], admin: [] },
      links: { "nav.footer": () => Promise.resolve([{ label: "Privacy", to: "/privacy" }]) },
    });
    renderWithKernel(<SlotOutlet name="nav.footer" label="Footer" />, { modules: [footer] });
    const list = await screen.findByRole("list", { name: "Footer" });
    expect(list).toContainElement(screen.getByRole("link", { name: "Privacy" }));
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
  });
});
