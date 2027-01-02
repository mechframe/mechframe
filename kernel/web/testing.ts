/**
 * Test helpers for the kernel's and every module's component tests (K4
 * contract §2). Imported from tests only ("@/kernel/testing"), never from a
 * page, so none of it reaches a visitor's bundle.
 *
 * `renderWithKernel(ui, options)` draws `ui` at `path` inside everything a
 * page has: the query cache, the session, the modules on and the site, all
 * given, so nothing is fetched unless the test means it. `renderApp` draws
 * the whole router at `path`. `dragRow(grip, places)` drags a row of the kit's
 * `SortList` that many places down, or up below 0.
 */
import { QueryClient } from "@tanstack/react-query";
import { fireEvent, render, type RenderResult } from "@testing-library/react";
import { StrictMode, createElement, type ReactElement } from "react";
import { RouterProvider, createMemoryRouter } from "react-router";

import type { AdminSection } from "./src/app/context";
import { KernelProviders, drawNow } from "./src/app/mount";
import { buildRoutes } from "./src/app/routes";
import { siteAccountPages, siteFrame, siteSignIn, withSite, type ModuleDefinition, type SiteDefinition } from "./src/modules";
import { SESSION_KEY, type SessionUser } from "./src/session/session";
import { ADMIN_SECTIONS } from "./src/slots/sidebar";
import type { Site } from "./src/site/site";

export type KernelRenderOptions = {
  /** The address the page is drawn at; `/` by default. */
  path?: string;
  /** Who's signed in: `null` (the default) for no one, `"loading"` for not read yet. */
  session?: SessionUser | null | "loading";
  /** The modules' bindings. */
  modules?: ModuleDefinition[];
  /** The site's own pages and slots, as `mountApp({ site })` takes them (`site` here is its identity). */
  sitePages?: SiteDefinition;
  /** The modules on; every module given by default; `"loading"` for not read yet. */
  on?: string[] | "loading";
  /** The site's identity, over `TEST_SITE`; `"loading"` for not read yet. */
  site?: Partial<Site> | "loading";
  adminSections?: AdminSection[];
  /** Draw inside React's StrictMode, as `mountApp` does. */
  strict?: boolean;
};

export type KernelRender = RenderResult & {
  queryClient: QueryClient;
  router: ReturnType<typeof createMemoryRouter>;
};

export const TEST_SITE: Site = {
  name: "Test Site",
  description: "",
  kind: "Organization",
  logo: "",
  card_image: "",
  same_as: [],
  consent: { mode: "ask", categories: [] },
  test_copy: null,
};

/** A signed-in person: a member with nothing extra, unless `overrides` says otherwise. */
export function testUser(overrides: Partial<SessionUser> = {}): SessionUser {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    email: "member@mechframe.test",
    roles: ["member"],
    permissions: [],
    verified: true,
    second_factor: false,
    ...overrides,
  };
}

/**
 * A query cache that never retries and never reads again on its own: not on
 * focus, on reconnect or on a remount, whatever a query's own `staleTime`
 * (cubic on #79). What's given is in it; what's `"loading"` is read when asked.
 */
export function testQueryClient(options: KernelRenderOptions = {}): QueryClient {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        staleTime: Infinity,
        gcTime: Infinity,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
        refetchOnMount: false,
      },
    },
  });
  if (options.session !== "loading") queryClient.setQueryData(SESSION_KEY, options.session ?? null);
  if (options.site !== "loading") queryClient.setQueryData(["get", "/api/kernel/site"], { ...TEST_SITE, ...options.site });
  if (options.on !== "loading") {
    const on = options.on ?? (options.modules ?? []).map((module) => module.id);
    queryClient.setQueryData(["get", "/api/kernel/modules"], { on });
  }
  return queryClient;
}

/** The modules as `mountApp` holds them: the site's own first, when given. */
function allModules(options: KernelRenderOptions): ModuleDefinition[] {
  return withSite(options.modules ?? [], options.sitePages);
}

function drawn(router: ReturnType<typeof createMemoryRouter>, options: KernelRenderOptions): KernelRender {
  const queryClient = testQueryClient(options);
  const setup = { modules: allModules(options), adminSections: options.adminSections ?? ADMIN_SECTIONS, frame: siteFrame(options.sitePages), accountPages: siteAccountPages(options.sitePages), signIn: siteSignIn(options.sitePages) };
  const app = createElement(KernelProviders, { queryClient, setup, children: createElement(RouterProvider, { router, flushSync: drawNow }) });
  const result = render(options.strict ? createElement(StrictMode, null, app) : app);
  return { ...result, queryClient, router };
}

/** `ui` at `options.path`, with the kernel around it. */
export function renderWithKernel(ui: ReactElement, options: KernelRenderOptions = {}): KernelRender {
  const router = createMemoryRouter([{ path: "*", element: ui }], { initialEntries: [options.path ?? "/"] });
  return drawn(router, options);
}

/** The whole app, the kernel's routes and the modules', at `options.path`. */
export function renderApp(options: KernelRenderOptions = {}): KernelRender {
  const modules = options.modules ?? [];
  // As mountApp: the modules on's routes, or every module's while it's not read.
  const on = options.on === "loading" ? undefined : new Set(options.on ?? modules.map((module) => module.id));
  const router = createMemoryRouter(buildRoutes(allModules(options), on), { initialEntries: [options.path ?? "/"] });
  return drawn(router, options);
}

/** How tall `dragRow` says each row is: jsdom lays nothing out. */
const ROW = 40;

/**
 * Drags the row that `by` stands in, its grip for one, `places` down the list,
 * or up for fewer than 0. `letGo: false` leaves it held.
 */
export function dragRow(by: HTMLElement, places: number, { pointerType = "mouse", letGo = true }: { pointerType?: "mouse" | "touch" | "pen"; letGo?: boolean } = {}): void {
  const row = by.closest("li");
  const rows = [...(row?.parentElement?.children ?? [])];
  const at = rows.findIndex((each) => each === row);
  if (at < 0) throw new Error("dragRow: that isn't in a list's row.");
  // Clear of the window's edges, where a held row scrolls the page.
  const top = 200;
  rows.forEach((each, index) => {
    each.getBoundingClientRect = () => new DOMRect(0, top + index * ROW, 300, ROW);
  });
  const from = top + at * ROW + ROW / 2;
  const pointer = { pointerId: 1, pointerType, isPrimary: true, button: 0, clientX: 10 };
  fireEvent.pointerDown(by, { ...pointer, clientY: from });
  fireEvent.pointerMove(by, { ...pointer, clientY: from + places * ROW });
  if (letGo) fireEvent.pointerUp(by, { ...pointer, clientY: from + places * ROW });
}
