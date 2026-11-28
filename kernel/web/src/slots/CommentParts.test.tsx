import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "../../testing";
import { defineModule } from "../modules";
import { CommentParts } from "./CommentParts";
import type { CommentPartProps } from "./types";

function Given({ type, id }: CommentPartProps) {
  return <output>{`${type} ${id}`}</output>;
}

const comments = defineModule({
  id: "comments",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "content.comments": [{ id: "section", lazy: () => Promise.resolve({ default: Given }) }],
  },
});

describe("CommentParts", () => {
  it("gives each part the thing by its type and id, signed out too", async () => {
    renderWithKernel(<CommentParts type="blog.post" id="p1" />, { modules: [comments], session: null });
    expect(await screen.findByRole("status")).toHaveTextContent("blog.post p1");
  });

  it("draws nothing while the module that fills it is off", () => {
    const { container } = renderWithKernel(<CommentParts type="blog.post" id="p1" />, {
      modules: [comments],
      on: [],
    });
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the page when a part fails", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const broken = defineModule({
      id: "broken",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "content.comments": [
          {
            id: "bad",
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("the section broke");
                },
              }),
          },
        ],
      },
    });
    const { container } = renderWithKernel(
      <>
        <h1>The post</h1>
        <CommentParts type="blog.post" id="p1" />
      </>,
      { modules: [broken, comments] },
    );
    expect(await screen.findByText("blog.post p1")).toBeInTheDocument();
    await waitFor(() => {
      expect(container.querySelector(".mf-part-failed")).not.toBeNull();
    });
    expect(screen.getByRole("heading", { name: "The post" })).toBeInTheDocument();
  });
});
