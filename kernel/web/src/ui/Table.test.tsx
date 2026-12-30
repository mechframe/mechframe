import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Table, type Column } from "./Table";

type Person = { id: string; email: string; roles: number };

const COLUMNS: Column<Person>[] = [
  { key: "email", header: "Email", cell: (person) => person.email },
  { key: "roles", header: "Roles", cell: (person) => person.roles, align: "end" },
  { key: "edit", header: "Actions", cell: (person) => <button type="button">Edit {person.email}</button> },
];

const PEOPLE: Person[] = [
  { id: "1", email: "ann@example.test", roles: 2 },
  { id: "2", email: "bo@example.test", roles: 1 },
];

describe("Table", () => {
  it("is a table named by its caption, a header per column and a row per record", () => {
    render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    const table = screen.getByRole("table", { name: "People" });
    expect(within(table).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(["Email", "Roles", "Actions"]);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(rows[1] as HTMLElement).getByRole("cell", { name: "2" })).toHaveClass("mf-cell-end");
  });

  it("draws the column that names each row as the row's header, the other cells as cells (K6)", () => {
    render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} rowHeader="email" />);
    const table = screen.getByRole("table", { name: "People" });
    const header = within(table).getByRole("rowheader", { name: "ann@example.test" });
    expect(header.tagName).toBe("TH");
    expect(header).toHaveAttribute("scope", "row");
    expect(header).toHaveClass("mf-table-name");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(2);
    expect(within(table).getAllByRole("columnheader")).toHaveLength(3);
    const row = within(table).getAllByRole("row")[1] as HTMLElement;
    expect(within(row).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["2", "Edit ann@example.test"]);
  });

  it("names no row by a key that's no column's, and only ever by one column (cubic on #158)", () => {
    const { unmount } = render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} rowHeader="nobody" />);
    expect(screen.queryAllByRole("rowheader")).toEqual([]);
    unmount();
    render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} rowHeader="roles" />);
    for (const row of screen.getAllByRole("row").slice(1)) expect(within(row).getAllByRole("rowheader")).toHaveLength(1);
  });

  it("keeps its roles when its rows stack on a phone, since a row drawn as a grid can lose its own", () => {
    const { container, unmount } = render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} rowHeader="email" stacks />);
    const roles = (selector: string) => [...container.querySelectorAll(selector)].map((found) => found.getAttribute("role"));
    expect(container.querySelector("table")).toHaveClass("mf-table", "mf-table--stacks");
    expect(roles("table")).toEqual(["table"]);
    expect(roles("thead, tbody")).toEqual(["rowgroup", "rowgroup"]);
    expect(roles("tr")).toEqual(["row", "row", "row"]);
    expect(roles("thead th")).toEqual(["columnheader", "columnheader", "columnheader"]);
    expect(roles("tbody th")).toEqual(["rowheader", "rowheader"]);
    expect(new Set(roles("td"))).toEqual(new Set(["cell"]));
    unmount();
    // Any other table says nothing the elements don't.
    const plain = render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    expect(plain.container.querySelector("table [role], table[role]")).toBeNull();
    expect(plain.container.querySelector("table")).not.toHaveClass("mf-table--stacks");
  });

  it("can keep its caption for screen readers only", () => {
    render(<Table caption="People" captionHidden columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    expect(screen.getByText("People", { selector: "caption" })).toHaveClass("mf-visually-hidden");
  });

  it("shows what's given for no rows, or says there's nothing yet", () => {
    const { unmount } = render(<Table caption="People" columns={COLUMNS} rows={[]} rowKey={(person) => person.id} />);
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByText("Nothing here yet")).toBeInTheDocument();
    unmount();
    render(<Table caption="People" columns={COLUMNS} rows={[]} rowKey={(person) => person.id} empty={<p>No people</p>} />);
    expect(screen.getByText("No people")).toBeInTheDocument();
  });

  it("puts words alone in a paragraph, so a flush card can keep them off its edge", () => {
    render(<Table caption="People" columns={COLUMNS} rows={[]} rowKey={(person) => person.id} empty="No one has an account yet." />);
    expect(screen.getByText("No one has an account yet.").tagName).toBe("P");
  });

  it("scrolls a control that takes the focus into view, and not for the scroller's own focus (the owner, 2026-11-18)", () => {
    const scrolled = vi.spyOn(Element.prototype, "scrollIntoView");
    const { container } = render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    const button = screen.getByRole("button", { name: "Edit bo@example.test" });
    fireEvent.focus(button);
    expect(scrolled).toHaveBeenCalledOnce();
    expect(scrolled.mock.contexts[0]).toBe(button);
    expect(scrolled).toHaveBeenCalledWith({ block: "nearest", inline: "nearest" });
    const scroller = container.querySelector(".mf-table-scroll") as HTMLElement;
    fireEvent.focus(scroller);
    expect(scrolled).toHaveBeenCalledOnce();
  });
});

describe("cubic on #82", () => {
  it("keeps its caption over the empty state, so two empty tables are told apart", () => {
    render(<Table caption="Sign-ins" columns={COLUMNS} rows={[]} rowKey={(person) => person.id} />);
    expect(screen.getByRole("group", { name: "Sign-ins" })).toHaveTextContent("Nothing here yet");
  });

  it("becomes a tab stop when its rows grow wider than it, with the scroller's own size unchanged (CodeRabbit on #82)", () => {
    const callbacks: (() => void)[] = [];
    const watched: Element[] = [];
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          callbacks.push(callback);
        }
        observe(element: Element) {
          watched.push(element);
        }
        disconnect() {
          // Done.
        }
      },
    );
    const wide = vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(300);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300);
    render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    expect(screen.queryByRole("region")).toBeNull();
    expect(watched.some((element) => element.tagName === "TABLE")).toBe(true);
    wide.mockReturnValue(900);
    act(() => {
      for (const callback of callbacks) callback();
    });
    expect(screen.getByRole("region", { name: "People" })).toHaveAttribute("tabindex", "0");
  });

  it("is a tab stop named by its caption while it scrolls sideways, and none while it fits", () => {
    const wide = vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(900);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300);
    const { unmount } = render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    const scroller = screen.getByRole("region", { name: "People" });
    expect(scroller).toHaveAttribute("tabindex", "0");
    unmount();
    wide.mockReturnValue(300);
    render(<Table caption="People" columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} />);
    expect(screen.queryByRole("region")).toBeNull();
  });
});
