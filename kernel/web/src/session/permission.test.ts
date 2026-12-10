import { describe, expect, it } from "vitest";

import { holds } from "./permission";

const holding =
  (...keys: string[]) =>
  (key: string) =>
    keys.includes(key);

describe("holds (decision 0097)", () => {
  it("passes a key held and fails one not held", () => {
    expect(holds(holding("blog.post.write"), "blog.post.write")).toBe(true);
    expect(holds(holding("blog.post.write"), "blog.post.publish")).toBe(false);
  });

  it("passes an anyOf for a holder of its first key or its second, and fails for neither", () => {
    const either = { anyOf: ["downloads.file.manage", "downloads.access.manage"] };
    expect(holds(holding("downloads.file.manage"), either)).toBe(true);
    expect(holds(holding("downloads.access.manage"), either)).toBe(true);
    expect(holds(holding("shop.order.manage"), either)).toBe(false);
    expect(holds(holding(), either)).toBe(false);
  });

  it("passes when none is given", () => {
    expect(holds(holding(), undefined)).toBe(true);
  });
});
