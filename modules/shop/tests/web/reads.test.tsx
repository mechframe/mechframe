/**
 * shop's public reads for a site's own Marketplace pages
 * (`dev plans/contracts/shop-public-reads.md`, VM Website's SP11): the
 * categories with something live in them, from `public.ts` as a site imports them.
 */
import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "@/kernel/testing";

import { useCategories, type Category } from "../../web/public";

function CategoriesProbe() {
  const categories = useCategories();
  const items: Category[] = categories.data?.items ?? [];
  return (
    <ul aria-label="Categories">
      {items.map((each) => (
        <li key={each.slug}>{`${each.label} at ${each.slug}`}</li>
      ))}
    </ul>
  );
}

describe("useCategories", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("asks the site for the categories with something live, and keeps their order", async () => {
    const asked: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        asked.push(`${request.method} ${new URL(request.url).pathname}`);
        return Promise.resolve(
          Response.json({
            items: [
              { slug: "records", label: "Records" },
              { slug: "prints", label: "Prints" },
            ],
          }),
        );
      }),
    );
    renderWithKernel(<CategoriesProbe />);
    const shown = await screen.findAllByRole("listitem");
    expect(shown.map((each) => each.textContent)).toEqual(["Records at records", "Prints at prints"]);
    expect(asked).toEqual(["GET /api/shop/categories"]);
  });
});
