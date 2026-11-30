import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TimeAgo, timeAgo } from "./TimeAgo";

const NOW = new Date("2026-11-28T12:00:00Z");

function before(ms: number): Date {
  return new Date(NOW.getTime() - ms);
}

describe("timeAgo", () => {
  it("says a moment in words, one unit at a time", () => {
    expect(timeAgo(before(20_000), NOW)).toBe("just now");
    expect(timeAgo(before(60_000), NOW)).toBe("1 minute ago");
    expect(timeAgo(before(5 * 60_000), NOW)).toBe("5 minutes ago");
    expect(timeAgo(before(3 * 3_600_000), NOW)).toBe("3 hours ago");
    expect(timeAgo(before(2 * 86_400_000), NOW)).toBe("2 days ago");
    expect(timeAgo(before(15 * 86_400_000), NOW)).toBe("2 weeks ago");
  });

  it("gives the date past four weeks, and never a time to come", () => {
    // In US order (the owner, 2026-11-29).
    expect(timeAgo(new Date("2026-03-03T12:00:00Z"), NOW)).toBe("March 3, 2026");
    expect(timeAgo(new Date("2026-11-28T12:05:00Z"), NOW)).toBe("just now");
  });
});

describe("TimeAgo", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("draws a time whose title is the full date", () => {
    // The clock held at NOW, so the words never depend on the day the test runs (cubic on #175).
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
    render(<TimeAgo at="2026-03-03T12:00:00Z" />);
    const time = screen.getByText("March 3, 2026");
    expect(time.tagName).toBe("TIME");
    expect(time).toHaveAttribute("datetime", "2026-03-03T12:00:00Z");
    // The full date and time, in the reader's own zone (cubic on #175).
    expect(time.getAttribute("title")).toContain("March 3, 2026");
    expect(time.getAttribute("title")).toMatch(/\d{1,2}:\d{2}/);
  });
});
