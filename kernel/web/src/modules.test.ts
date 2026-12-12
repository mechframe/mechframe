import { describe, expect, it, vi } from "vitest";

import { defineModule, defineSite, type LinkLoaders, type ModuleDefinition, type SiteDefinition, type Slots } from "../index";
import { siteAccountPages, withSite } from "./modules";
import kernelManifest from "../../kernel.json";
import { KERNEL_WEB_VERSION } from "./version";

const page = () => Promise.resolve({ default: () => null });

function blog(overrides: Partial<ModuleDefinition> = {}): ModuleDefinition {
  return {
    id: "blog",
    routes: {
      public: [{ path: "/blog", lazy: page }],
      member: [],
      admin: [{ path: "/admin/blog", lazy: page, permission: "blog.post.write" }],
    },
    slots: { "nav.admin": [{ label: "Posts", to: "/admin/blog" }] },
    ...overrides,
  };
}

describe("defineModule", () => {
  it("returns a good definition as it was", () => {
    const definition = blog();
    expect(defineModule(definition)).toBe(definition);
  });

  it("refuses an id that isn't one", () => {
    expect(() => defineModule(blog({ id: "Blog_Posts" }))).toThrow(/isn't a module id/);
  });

  it("refuses an admin route outside /admin/", () => {
    const routes = { ...blog().routes, admin: [{ path: "/blog/edit", lazy: page, permission: "blog.post.write" }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/must start with \/admin\//);
  });

  it("refuses an admin route with no permission", () => {
    const routes = { ...blog().routes, admin: [{ path: "/admin/blog", lazy: page }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/must name a permission/);
  });

  it("refuses a path given twice", () => {
    const routes = { ...blog().routes, member: [{ path: "/blog", lazy: page }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/twice/);
  });

  it.each([
    ["public", "/sign-in"],
    ["member", "/account/:tab"],
    ["admin", "/admin/people"],
  ] as const)("refuses a %s route that takes a kernel page: %s", (level, path) => {
    const routes = { ...blog().routes, [level]: [{ path, lazy: page, permission: "blog.post.write" }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/takes the kernel's page/);
  });

  it("takes a public or member route that runs full bleed", () => {
    const routes = {
      ...blog().routes,
      public: [{ path: "/blog", lazy: page, bleed: true }],
      member: [{ path: "/blog/drafts", lazy: page, bleed: true }],
    };
    expect(() => defineModule(blog({ routes }))).not.toThrow();
  });

  it("refuses an admin route that runs full bleed", () => {
    const routes = { ...blog().routes, admin: [{ path: "/admin/blog", lazy: page, permission: "blog.post.write", bleed: true }] };
    expect(() => defineModule(blog({ routes }))).toThrow(
      "blog's admin route /admin/blog can't be bleed: the admin frame has its own layout.",
    );
  });

  it.each(["public", "member"] as const)("refuses a %s route under /admin", (level) => {
    const routes = { ...blog().routes, [level]: [{ path: "/admin/mine", lazy: page }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/list it as an admin route/);
  });

  it.each(["auth", "kernel", "site"])("refuses the id %s, which the kernel keeps (cubic on #79)", (id) => {
    expect(() => defineModule(blog({ id }))).toThrow(/the kernel's own/);
  });

  it("refuses an admin link that leaves /admin once its dots are read", () => {
    expect(() => defineModule(blog({ slots: { "nav.admin": [{ label: "Out", to: "/admin/../sign-in" }] } }))).toThrow(
      /must go under \/admin/,
    );
  });

  it("takes an admin link with a query", () => {
    const definition = blog({ slots: { "nav.admin": [{ label: "People", to: "/admin?tab=people" }] } });
    expect(defineModule(definition)).toBe(definition);
  });

  it("refuses a slot the kernel doesn't have", () => {
    const slots = { "nav.sidebar": [{ label: "Posts", to: "/blog" }] } as unknown as Slots;
    expect(() => defineModule(blog({ slots }))).toThrow(/doesn't have/);
  });

  it.each(["https://evil.test/", "//evil.test", "blog", "/a\\b"])("refuses a link off the site: %s", (to) => {
    expect(() => defineModule(blog({ slots: { "nav.public": [{ label: "Out", to }] } }))).toThrow(/path on this site/);
  });

  it("refuses an admin link outside /admin", () => {
    expect(() => defineModule(blog({ slots: { "nav.admin": [{ label: "Posts", to: "/blog" }] } }))).toThrow(
      /must go under \/admin/,
    );
  });

  it("refuses a part that doesn't load", () => {
    const slots = { "site.footer": [{ lazy: "nope" }] } as unknown as Slots;
    expect(() => defineModule(blog({ slots }))).toThrow(/must load its part/);
  });

  it("takes every slot it knows, parts and links", () => {
    const definition = blog({
      slots: {
        "nav.public": [{ label: "Blog", to: "/blog" }],
        "nav.member": [{ label: "Drafts", to: "/blog/drafts" }],
        "nav.admin": [{ label: "Posts", to: "/admin/blog", section: "Content", icon: "document" }],
        "admin.dashboard.widget": [{ lazy: page }],
        "admin.settings.section": [{ id: "blog", title: "Blog", lazy: page }],
        "account.section": [{ id: "blog", title: "Your posts", lazy: page }],
        "site.footer": [{ lazy: page }],
      },
    });
    expect(defineModule(definition)).toBe(definition);
  });
});

describe("a page any of its permissions opens (decision 0097)", () => {
  const either = { anyOf: ["blog.post.write", "blog.post.publish"] };

  it("takes an admin route and an admin link that name anyOf", () => {
    const routes = { ...blog().routes, admin: [{ path: "/admin/blog", lazy: page, permission: either }] };
    const definition = blog({ routes, slots: { "nav.admin": [{ label: "Posts", to: "/admin/blog", permission: either }] } });
    expect(defineModule(definition)).toBe(definition);
  });

  // Each row is one anyOf, wrapped so `it.each` hands it over whole.
  const wrong: [readonly string[]][] = [[[]], [["blog.post.write"]], [["blog.post.write", "blog.post.write"]], [[""]], [["blog.post.write", ""]]];

  it.each(wrong)("refuses an admin route's anyOf of %j, naming the module and the path", (anyOf) => {
    const routes = { ...blog().routes, admin: [{ path: "/admin/blog", lazy: page, permission: { anyOf } }] };
    expect(() => defineModule(blog({ routes }))).toThrow(/^blog's admin route \/admin\/blog .*two or more different permissions/);
  });

  it.each(wrong)("refuses a fixed nav.admin link's anyOf of %j, naming the module and the path", (anyOf) => {
    const slots = { "nav.admin": [{ label: "Posts", to: "/admin/blog", permission: { anyOf } }] };
    expect(() => defineModule(blog({ slots }))).toThrow(/^blog's nav.admin link \/admin\/blog .*two or more different permissions/);
  });

  it("refuses a link's permission that isn't a key or an anyOf", () => {
    const slots = { "nav.public": [{ label: "Blog", to: "/blog", permission: 7 }] } as unknown as Slots;
    expect(() => defineModule(blog({ slots }))).toThrow(/^blog's nav.public link \/blog .*permission/);
  });
});

describe("refs.upload (decision 0081)", () => {
  const uploader = () => Promise.resolve({ default: { upload: () => Promise.resolve({ id: "1", title: "t" }) } });
  const entry = {
    type: "blog.post",
    label: "Upload a post",
    hint: "Markdown, up to 1 MB.",
    into: "Posts",
    accept: ".md",
    multiple: true,
    permission: "blog.post.write",
    lazy: uploader,
  };

  it("takes an offer to make the module's own type from a file", () => {
    const definition = blog({ slots: { "refs.upload": [entry] } });
    expect(defineModule(definition)).toBe(definition);
  });

  it("refuses another module's type, a type that isn't one, and an offer anyone could use", () => {
    for (const type of ["media.video", "blog", "blog.Post", ""]) {
      expect(() => defineModule(blog({ slots: { "refs.upload": [{ ...entry, type }] } }))).toThrow(/blog\.<name>/);
    }
    expect(() => defineModule(blog({ slots: { "refs.upload": [{ ...entry, permission: "" }] } }))).toThrow(/permission/);
  });

  it("refuses an offer without its words or the file input's", () => {
    for (const missing of ["label", "hint", "into", "accept"] as const) {
      const slots = { "refs.upload": [{ ...entry, [missing]: "" }] } as unknown as Slots;
      expect(() => defineModule(blog({ slots }))).toThrow(new RegExp(missing));
    }
    const slots = { "refs.upload": [{ ...entry, multiple: "yes" }] } as unknown as Slots;
    expect(() => defineModule(blog({ slots }))).toThrow(/multiple/);
  });
});

describe("the kernel's version", () => {
  it("matches kernel.json", () => {
    expect(KERNEL_WEB_VERSION).toBe(kernelManifest.version);
  });
});

describe("a module's loaded links (decision 0056)", () => {
  const bare = { id: "pages", routes: { public: [], member: [], admin: [] } };

  it("takes a loader for each link slot", () => {
    const load = () => Promise.resolve([]);
    expect(() => defineModule({ ...bare, links: { "nav.public": load, "nav.footer": load } })).not.toThrow();
  });

  it("refuses links for a slot that holds parts, and a loader that isn't a function", () => {
    expect(() => defineModule({ ...bare, links: { "site.footer": () => Promise.resolve([]) } as unknown as LinkLoaders })).toThrow(
      /isn't one of the kernel's link slots/,
    );
    expect(() => defineModule({ ...bare, links: { "nav.public": [] } as unknown as LinkLoaders })).toThrow(/a function that loads them/);
  });

  it("checks a fixed nav.footer link as it does the others", () => {
    expect(() => defineModule({ ...bare, slots: { "nav.footer": [{ label: "Out", to: "//elsewhere.test" }] } })).toThrow(/path on this site/);
  });
});

describe("the account cards a site leaves off (decision 0093)", () => {
  const section = { id: "downloads", title: "Downloads", lazy: page };
  const downloads: ModuleDefinition = {
    id: "downloads",
    routes: { public: [], member: [], admin: [] },
    slots: { "account.section": [section], "nav.admin": [{ label: "Downloads", to: "/admin/downloads" }] },
  };
  const routes = { public: [], member: [] };

  it("drops the named modules' account sections and keeps the rest of each", () => {
    const site = defineSite({ routes, leaveOff: { "account.section": ["downloads"] } });
    const [own, kept, other] = withSite([downloads, blog()], site);
    expect(own?.id).toBe("site");
    expect(kept?.slots?.["account.section"]).toBeUndefined();
    expect(kept?.slots?.["nav.admin"]).toEqual([{ label: "Downloads", to: "/admin/downloads" }]);
    expect(other).toEqual(blog());
    expect(downloads.slots?.["account.section"]).toEqual([section]);
  });

  it("keeps every card when the site names none, and the modules alone with no site", () => {
    expect(withSite([downloads], defineSite({ routes }))[1]).toBe(downloads);
    expect(withSite([downloads])).toEqual([downloads]);
  });

  it("refuses a list that isn't module ids, and a slot it can't leave off", () => {
    expect(() => defineSite({ routes, leaveOff: { "account.section": ["Downloads"] } })).toThrow(/module id/);
    expect(() => defineSite({ routes, leaveOff: { "account.section": "downloads" } as unknown as NonNullable<SiteDefinition["leaveOff"]> })).toThrow(/list/);
    expect(() => defineSite({ routes, leaveOff: { "nav.admin": ["downloads"] } as unknown as NonNullable<SiteDefinition["leaveOff"]> })).toThrow(/account\.section/);
  });

  it("warns of a module named that draws no account card here", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    try {
      withSite([blog()], defineSite({ routes, leaveOff: { "account.section": ["downloads"] } }));
      expect(warn).toHaveBeenCalledWith(expect.stringContaining("downloads"));
    } finally {
      warn.mockRestore();
    }
  });
});

describe("the site's own account pages (decision 0098)", () => {
  const routes = {
    public: [],
    member: [
      { path: "/account/downloads", lazy: page },
      { path: "/account/orders", lazy: page },
      { path: "/library", lazy: page },
      { path: "/account/orders/:id", lazy: page },
    ],
  };
  type Pages = NonNullable<SiteDefinition["accountPages"]>;

  it("gives the site's pages for the pills, in the site's order", () => {
    const pages = [
      { to: "/account/orders", label: "Orders" },
      { to: "/account/downloads", label: "Downloads" },
    ];
    expect(siteAccountPages(defineSite({ routes, accountPages: pages }))).toEqual(pages);
  });

  it("gives none for a site that names none, and for no site", () => {
    expect(siteAccountPages(defineSite({ routes }))).toEqual([]);
    expect(siteAccountPages()).toEqual([]);
  });

  it("refuses what isn't a list of pages, each with its words", () => {
    expect(() => defineSite({ routes, accountPages: { to: "/account/downloads", label: "Downloads" } as unknown as Pages })).toThrow(/list/);
    expect(() => defineSite({ routes, accountPages: ["/account/downloads"] as unknown as Pages })).toThrow(/to.*label/);
    expect(() => defineSite({ routes, accountPages: [{ to: "/account/downloads", label: " " }] })).toThrow(/label/);
  });

  it("refuses a page that isn't one of the site's own member pages under /account/", () => {
    expect(() => defineSite({ routes, accountPages: [{ to: "/library", label: "Library" }] })).toThrow(/under \/account\//);
    expect(() => defineSite({ routes, accountPages: [{ to: "/account/wishlist", label: "Wishlist" }] })).toThrow(/routes\.member/);
    expect(() => defineSite({ routes, accountPages: [{ to: "/account/orders/:id", label: "An order" }] })).toThrow(/fixed address/);
    expect(() => defineSite({ routes, accountPages: [{ to: "/account/profile", label: "Profile" }] })).toThrow(/kernel's/);
  });

  // CodeRabbit on #246: the router reads "//account/downloads" as another host's address.
  it("refuses an address that isn't a plain path, such as one starting //", () => {
    for (const to of ["//account/downloads", "/account//downloads", "/\\account/downloads", "/account/downloads?tab=all", "/account/downloads/../profile", "/account/./downloads"]) {
      expect(() => defineSite({ routes, accountPages: [{ to, label: "Downloads" }] }), to).toThrow(/plain path/);
    }
    expect(siteAccountPages(defineSite({ routes, accountPages: [{ to: "/account/downloads", label: "Downloads" }] }))).toHaveLength(1);
  });

  it("refuses a page given twice", () => {
    const twice = [
      { to: "/account/downloads", label: "Downloads" },
      { to: "/account/downloads", label: "Files" },
    ];
    expect(() => defineSite({ routes, accountPages: twice })).toThrow(/twice/);
  });
});
