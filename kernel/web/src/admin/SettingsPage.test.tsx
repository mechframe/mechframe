// The Settings tabs' breadcrumb ends in the tab's own name, as VM Website's AdminAI, AdminWriting and
// AdminStyle boards draw it: the sidebar lists Site, Features and System alone, so the rest said "Site".
import { screen, waitFor, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import { routedFetch } from "../test-fetch";

const owner = testUser({
  roles: ["member", "owner"],
  second_factor: true,
  permissions: ["kernel.settings.manage", "kernel.module.manage", "kernel.oauth.manage", "kernel.writing.manage"],
});

it.each([
  ["/admin/settings", "Site"],
  ["/admin/settings/features", "Features"],
  ["/admin/settings/system", "System"],
  ["/admin/settings/ai", "AI"],
  ["/admin/settings/sign-in", "Sign-in"],
  // A trailing slash opens the same page, so it ends in the same name.
  ["/admin/settings/sign-in/", "Sign-in"],
  ["/admin/settings/writing", "Writing"],
  ["/admin/settings/writing/styles/new", "Writing"],
])("%s ends its breadcrumb in %s", async (path, last) => {
  routedFetch({
    "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
    "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
  });
  renderApp({ path, session: owner });
  await screen.findByRole("heading", { level: 1, name: "Settings" });
  const crumbs = within(screen.getByRole("navigation", { name: "Breadcrumb" }));
  await waitFor(() => {
    expect(crumbs.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Admin", "Settings", last]);
  });
});
