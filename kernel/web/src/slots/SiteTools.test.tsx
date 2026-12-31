import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "../../testing";
import { defineModule, defineSite } from "../modules";

const KEY = "snags.snag.manage";

const load = vi.fn(() => Promise.resolve({ default: () => <button type="button">The tool</button> }));
const snags = defineModule({
  id: "snags",
  routes: { public: [{ path: "/snags", lazy: () => Promise.resolve({ default: () => <h1>A page</h1> }) }], member: [], admin: [] },
  slots: { "site.tools": [{ id: "flag", lazy: load, permission: KEY }] },
});
const staff = testUser({ roles: ["member", "editor"], permissions: [KEY], second_factor: true });

/** A site whose own header and footer draw none of the slots. */
const bare = defineSite({
  routes: { public: [], member: [] },
  header: () => <header>Ours</header>,
  footer: () => <footer>Ours too</footer>,
});

describe("SiteTools", () => {
  it("is drawn over the site's pages for someone who holds its permission, whatever the site's own header and footer", async () => {
    renderApp({ path: "/snags", modules: [snags], session: staff, sitePages: bare });
    const tool = await screen.findByRole("button", { name: "The tool" });
    expect(await screen.findByRole("heading", { name: "A page" })).toBeInTheDocument();
    expect(screen.getByText("Ours too")).toBeInTheDocument();
    expect(tool.parentElement).toBe(document.body);
  });

  it.each([
    ["a visitor", null],
    ["a member", testUser()],
    ["staff without it", testUser({ roles: ["member", "editor"], permissions: ["blog.post.write"], second_factor: true })],
  ])("is never even loaded for %s", async (_, session) => {
    load.mockClear();
    renderApp({ path: "/snags", modules: [snags], session });
    expect(await screen.findByRole("heading", { name: "A page" })).toBeInTheDocument();
    expect(load).not.toHaveBeenCalled();
  });

  it("isn't drawn while its module is off, in the admin, or on the sign-in pages", async () => {
    load.mockClear();
    const off = renderApp({ path: "/", modules: [snags], on: [], session: staff });
    await screen.findByRole("main");
    off.unmount();
    const admin = renderApp({ path: "/admin/none", modules: [snags], session: staff });
    await screen.findByRole("navigation", { name: "Admin" });
    admin.unmount();
    renderApp({ path: "/auth/forgot", modules: [snags], session: staff });
    await screen.findByRole("main");
    expect(load).not.toHaveBeenCalled();
  });

  it("leaves the page as it was when it fails", async () => {
    const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const broken = defineModule({
      id: "broken",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "site.tools": [
          {
            id: "bad",
            permission: KEY,
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("the tool broke");
                },
              }),
          },
        ],
      },
    });
    renderApp({ path: "/snags", modules: [broken, snags], session: staff });
    expect(await screen.findByRole("heading", { name: "A page" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "The tool" })).toBeInTheDocument();
    await waitFor(() => {
      expect(said).toHaveBeenCalledWith("broken's part of site.tools failed to show.", expect.any(Error), expect.any(String));
    });
    expect(document.querySelector(".mf-part-failed")).toBeNull();
    said.mockRestore();
  });

  it("must say who it's for", () => {
    const entry = { id: "flag", lazy: load };
    const define = (given: object) => () => defineModule({ id: "loose", routes: { public: [], member: [], admin: [] }, slots: { "site.tools": [given as never] } });
    expect(define(entry)).toThrow("loose's site.tools entry flag must name the permission it takes");
    expect(define({ ...entry, permission: "" })).toThrow("must name the permission it takes");
    expect(define({ ...entry, id: "", permission: KEY })).toThrow("loose's site.tools entry must have an id.");
    expect(define({ ...entry, permission: { anyOf: [KEY, "blog.post.write"] } })).not.toThrow();
  });
});
