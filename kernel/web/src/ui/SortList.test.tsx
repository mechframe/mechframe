import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { dragRow } from "../../testing";
import { SortList, landing, type SortListProps } from "./SortList";

type Song = { id: string; name: string };
const SONGS: Song[] = ["One", "Two", "Three", "Four"].map((name) => ({ id: name.toLowerCase(), name }));
const moved = vi.fn();

function Page(over: Partial<SortListProps<Song>> & { again?: Song[] }) {
  const [songs, setSongs] = useState(SONGS);
  const { again, ...props } = over;
  return (
    <SortList
      label="Songs, in order"
      items={again ?? songs}
      idOf={(song) => song.id}
      nameOf={(song) => song.name}
      onMove={(from, to) => {
        moved(from, to);
        const next = [...songs];
        next.splice(to, 0, ...next.splice(from, 1));
        setSongs(next);
      }}
      {...props}
    >
      {(song, { index, grip, steps }) => (
        <>
          {grip}
          <span data-song>{`${String(index + 1)} ${song.name}`}</span>
          {steps}
          <button type="button">{`Edit ${song.name}`}</button>
        </>
      )}
    </SortList>
  );
}

const list = () => screen.getByRole("list", { name: "Songs, in order" });
const order = () => within(list()).getAllByRole("listitem").map((row) => row.querySelector("[data-song]")?.textContent);
const grip = (name: string) => screen.getByRole("button", { name: `Move ${name}` });
const down = (name: string) => screen.getByRole("button", { name: `Move ${name} down` });
const up = (name: string) => screen.getByRole("button", { name: `Move ${name} up` });

describe("where a row lands", () => {
  const boxes = [0, 40, 80, 160].map((top, at) => ({ top, height: at === 2 ? 80 : 40 }));
  it("is past each row whose middle its leading edge has passed", () => {
    expect(landing(boxes, 0, 0)).toBe(0);
    expect(landing(boxes, 0, 19)).toBe(0);
    expect(landing(boxes, 0, 21)).toBe(1);
    // The tall one's middle is at 120.
    expect(landing(boxes, 0, 79)).toBe(1);
    expect(landing(boxes, 0, 81)).toBe(2);
    expect(landing(boxes, 0, 900)).toBe(3);
    expect(landing(boxes, 3, -39)).toBe(3);
    expect(landing(boxes, 3, -41)).toBe(2);
    expect(landing(boxes, 3, -900)).toBe(0);
    expect(landing([], 0, 50)).toBe(0);
  });
});

describe("a list put in order", () => {
  it("moves a row dragged by its grip, by finger or mouse, and says where it is", () => {
    render(<Page />);
    dragRow(grip("One"), 2, { pointerType: "touch" });
    expect(order()).toEqual(["1 Two", "2 Three", "3 One", "4 Four"]);
    expect(screen.getByRole("status")).toHaveTextContent("One is number 3 of 4.");
    dragRow(grip("Four"), -3);
    expect(order()).toEqual(["1 Four", "2 Two", "3 Three", "4 One"]);
  });

  it("shows where it will land as it goes: the row under the pointer, the rest out of its way", () => {
    render(<Page />);
    dragRow(grip("One"), 2, { letGo: false });
    const rows = within(list()).getAllByRole("listitem");
    expect(rows.map((row) => row.style.transform)).toEqual(["translateY(80px)", "translateY(-40px)", "translateY(-40px)", ""]);
    expect(rows[0]).toHaveClass("mf-sort-row--held");
    fireEvent.pointerUp(window, { pointerId: 1 });
    expect(list()).not.toHaveClass("mf-sort--moving");
    expect(within(list()).getAllByRole("listitem").every((row) => row.style.transform === "")).toBe(true);
  });

  it("lets a mouse take the row by any part of it but a control, and a finger by the grip alone", () => {
    render(<Page />);
    dragRow(screen.getByText("1 One"), 1);
    expect(order()[1]).toBe("2 One");
    moved.mockClear();
    dragRow(screen.getByRole("button", { name: "Edit One" }), 2);
    dragRow(screen.getByText("2 One"), 2, { pointerType: "touch" });
    expect(moved).not.toHaveBeenCalled();
  });

  it("puts it back on Escape, on a drag the browser ends, and when the list is another one meanwhile", () => {
    moved.mockClear();
    const { rerender } = render(<Page />);
    const outer = vi.fn();
    window.addEventListener("keydown", outer);
    dragRow(grip("One"), 2, { letGo: false });
    fireEvent.keyDown(document.body, { key: "Escape" });
    // A dialog around the list doesn't close on it.
    expect(outer).not.toHaveBeenCalled();
    window.removeEventListener("keydown", outer);
    expect(list()).not.toHaveClass("mf-sort--moving");
    fireEvent.pointerUp(window, { pointerId: 1 });
    dragRow(grip("One"), 2, { letGo: false });
    fireEvent.pointerCancel(window, { pointerId: 1 });
    expect(list()).not.toHaveClass("mf-sort--moving");
    dragRow(grip("One"), 2, { letGo: false });
    rerender(<Page again={SONGS.slice(1)} />);
    expect(list()).not.toHaveClass("mf-sort--moving");
    fireEvent.pointerUp(window, { pointerId: 1 });
    expect(moved).not.toHaveBeenCalled();
  });

  it("moves with the arrow keys on the grip, and Home and End, keeping the focus", async () => {
    render(<Page />);
    grip("Three").focus();
    await userEvent.keyboard("{ArrowUp}");
    expect(order()).toEqual(["1 One", "2 Three", "3 Two", "4 Four"]);
    expect(grip("Three")).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(order()[0]).toBe("1 Three");
    await userEvent.keyboard("{ArrowUp}");
    expect(order()[0]).toBe("1 Three");
    await userEvent.keyboard("{End}{ArrowDown}");
    expect(order()[3]).toBe("4 Three");
    expect(grip("Three")).toHaveFocus();
    expect(grip("Three")).toHaveAccessibleDescription("Drag it, or use the up and down arrow keys.");
  });

  it("moves with Move up and Move down, whose end keeps the focus and does nothing", async () => {
    render(<Page />);
    moved.mockClear();
    expect(up("One")).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(up("One"));
    expect(moved).not.toHaveBeenCalled();
    await userEvent.click(down("Three"));
    expect(order()).toEqual(["1 One", "2 Two", "3 Four", "4 Three"]);
    expect(down("Three")).toHaveFocus();
    expect(down("Three")).toHaveAttribute("aria-disabled", "true");
  });

  it("keeps Move up and Move down behind the grip where a row has no room for them", async () => {
    render(<Page steps="asked" />);
    expect(screen.queryByRole("button", { name: "Move Two up" })).not.toBeInTheDocument();
    expect(grip("Two")).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(grip("Two"));
    expect(grip("Two")).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(up("Two"));
    expect(order()[0]).toBe("1 Two");
    // They stay for the next press, and Escape on the grip puts them away.
    expect(down("Two")).toBeInTheDocument();
    grip("Two").focus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("button", { name: "Move Two up" })).not.toBeInTheDocument();
    // Letting go of a drag on the grip isn't a press of it, but Enter after one is.
    dragRow(grip("Two"), 1);
    fireEvent.click(grip("Two"), { detail: 1 });
    expect(screen.queryByRole("button", { name: "Move Two up" })).not.toBeInTheDocument();
    grip("Two").focus();
    await userEvent.keyboard("{Enter}");
    expect(up("Two")).toBeInTheDocument();
  });

  it("holds still while an order saves, with the focus where it was", async () => {
    moved.mockClear();
    const { rerender } = render(<Page />);
    grip("Two").focus();
    rerender(<Page still />);
    expect(grip("Two")).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}");
    await userEvent.click(down("One"));
    dragRow(grip("One"), 2);
    expect(moved).not.toHaveBeenCalled();
    expect(grip("Two")).toHaveAttribute("aria-disabled", "true");
  });

  it("is a plain list for someone who may not put it in order", () => {
    moved.mockClear();
    render(<Page movable={false} />);
    expect(screen.queryByRole("button", { name: /^Move / })).not.toBeInTheDocument();
    dragRow(screen.getByText("1 One"), 2);
    expect(moved).not.toHaveBeenCalled();
  });

  it("scrolls the page on while a row is held at its edge", () => {
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame"] });
    try {
      render(<Page />);
      const page = document.documentElement;
      const before = page.scrollTop;
      dragRow(grip("One"), 1, { letGo: false });
      fireEvent.pointerMove(window, { pointerId: 1, clientX: 10, clientY: window.innerHeight - 2 });
      act(() => {
        vi.advanceTimersByTime(200);
      });
      expect(page.scrollTop).toBeGreaterThan(before);
      fireEvent.keyDown(document.body, { key: "Escape" });
      const stopped = page.scrollTop;
      act(() => {
        vi.advanceTimersByTime(200);
      });
      expect(page.scrollTop).toBe(stopped);
      page.scrollTop = 0;
    } finally {
      vi.useRealTimers();
    }
  });
});
