/** A test copy says what it is on every page (`dev plans/contracts/test-copy.md` §2). */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderApp, testUser } from "../../testing";
import { routedFetch } from "../test-fetch";

const copy = { test_copy: { of: "studio.test", made_at: "2027-01-02T18:30:00+00:00" } };
const staff = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["auth.user.manage"] });

describe("a test copy's label", () => {
  it.each([
    ["a public page", "/", null],
    ["the sign-in page", "/sign-in", null],
    ["the admin", "/admin", staff],
  ] as const)("is on %s, and says whose copy it is, when it was made and that nothing leaves it", async (_, path, session) => {
    routedFetch({});
    renderApp({ path, session, site: copy });
    const said = await screen.findByRole("complementary", { name: "Test copy" });
    expect(said).toHaveTextContent(
      "Test copy of studio.test, made Jan 2, 2027. The people are made up, and no email, post or real payment leaves it.",
    );
  });

  it("is put away by Hide until the page is loaded again", async () => {
    renderApp({ path: "/", site: copy });
    const said = await screen.findByRole("complementary", { name: "Test copy" });
    await userEvent.click(within(said).getByRole("button", { name: "Hide" }));
    expect(screen.queryByRole("complementary", { name: "Test copy" })).toBeNull();
  });

  it("is never on a live site", async () => {
    renderApp({ path: "/" });
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    });
    expect(screen.queryByRole("complementary", { name: "Test copy" })).toBeNull();
  });
});
