import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithKernel, testUser } from "../../testing";
import { defineModule } from "../modules";
import { OrderActionParts } from "./OrderActionParts";
import type { OrderActionPartProps } from "./types";

function Given({ orderId, number, status, delivers }: OrderActionPartProps) {
  return <output>{`${orderId} #${String(number)} ${status} ${delivers.map((each) => `${each.type}:${each.id}`).join(",")}`}</output>;
}

const downloads = defineModule({
  id: "downloads",
  routes: { public: [], member: [], admin: [] },
  slots: {
    "shop.order.actions": [{ id: "resend", lazy: () => Promise.resolve({ default: Given }), permission: "downloads.access.manage" }],
  },
});

const staff = testUser({ roles: ["member", "admin"], permissions: ["downloads.access.manage"] });
const FILE = [{ type: "downloads.file", id: "f1" }];

describe("OrderActionParts", () => {
  it("gives each part the order's id, number, status and what it delivers", async () => {
    renderWithKernel(<OrderActionParts orderId="o1" number={1001} status="paid" delivers={FILE} />, {
      modules: [downloads],
      session: staff,
    });
    expect(await screen.findByRole("status")).toHaveTextContent("o1 #1001 paid downloads.file:f1");
  });

  it("draws nothing while the module that fills it is off", () => {
    const { container } = renderWithKernel(<OrderActionParts orderId="o1" number={1001} status="paid" delivers={FILE} />, {
      modules: [downloads],
      on: [],
      session: staff,
    });
    expect(container).toBeEmptyDOMElement();
  });

  it("draws nothing for someone without the part's permission", () => {
    const { container } = renderWithKernel(<OrderActionParts orderId="o1" number={1001} status="paid" delivers={FILE} />, {
      modules: [downloads],
      session: testUser({ roles: ["member", "admin"], permissions: [] }),
    });
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the panel when a part fails", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const broken = defineModule({
      id: "broken",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "shop.order.actions": [
          {
            id: "bad",
            lazy: () =>
              Promise.resolve({
                default: () => {
                  throw new Error("the button broke");
                },
              }),
          },
        ],
      },
    });
    renderWithKernel(
      <>
        <h2>Order 1001</h2>
        <OrderActionParts orderId="o1" number={1001} status="paid" delivers={FILE} />
      </>,
      { modules: [broken, downloads], session: staff },
    );
    expect(await screen.findByRole("status")).toHaveTextContent("#1001 paid");
    expect(screen.getByRole("heading", { name: "Order 1001" })).toBeInTheDocument();
  });

  it("refuses an entry without an id", () => {
    expect(() =>
      defineModule({
        id: "nameless",
        routes: { public: [], member: [], admin: [] },
        slots: { "shop.order.actions": [{ id: "", lazy: () => Promise.resolve({ default: Given }) }] },
      }),
    ).toThrow("nameless's shop.order.actions entry must have an id.");
  });
});
