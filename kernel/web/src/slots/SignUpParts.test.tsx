import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { renderWithKernel } from "../../testing";
import { defineModule } from "../modules";
import { SignUpParts } from "./SignUpParts";
import type { SignUpPartProps } from "./types";

function Box({ news, onNews }: SignUpPartProps) {
  return (
    <button
      type="button"
      aria-pressed={news}
      onClick={() => {
        onNews(!news);
      }}
    >
      News
    </button>
  );
}

const news = defineModule({
  id: "news",
  routes: { public: [], member: [], admin: [] },
  slots: { "auth.sign_up": [{ id: "box", lazy: () => Promise.resolve({ default: Box }) }] },
});

function Form() {
  const [wanted, setWanted] = useState(false);
  return (
    <form aria-label="Sign up">
      <SignUpParts news={wanted} onNews={setWanted} />
    </form>
  );
}

describe("SignUpParts", () => {
  it("gives the part the answer and a way to change it", async () => {
    renderWithKernel(<Form />, { modules: [news] });
    const box = await screen.findByRole("button", { name: "News" });
    expect(box).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(box);
    expect(box).toHaveAttribute("aria-pressed", "true");
  });

  it("draws nothing while the module that fills it is off", () => {
    renderWithKernel(<Form />, { modules: [news], on: [] });
    expect(screen.getByRole("form")).toBeEmptyDOMElement();
  });

  it("leaves out a part that fails, and keeps the form", async () => {
    const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const broken = defineModule({
      id: "broken",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "auth.sign_up": [
          {
            id: "bad",
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("the box broke");
                },
              }),
          },
        ],
      },
    });
    renderWithKernel(<Form />, { modules: [broken, news] });
    await waitFor(() => {
      expect(said).toHaveBeenCalledWith("broken's part of auth.sign_up failed to show.", expect.any(Error), expect.any(String));
    });
    expect(await screen.findByRole("button", { name: "News" })).toBeInTheDocument();
    expect(screen.getByRole("form").children).toHaveLength(1);
  });

  it("refuses an entry without an id", () => {
    expect(() =>
      defineModule({
        id: "nameless",
        routes: { public: [], member: [], admin: [] },
        slots: { "auth.sign_up": [{ id: "", lazy: () => Promise.resolve({ default: Box }) }] },
      }),
    ).toThrow("nameless's auth.sign_up entry must have an id.");
  });
});
