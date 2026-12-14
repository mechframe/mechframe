// Every date a person reads is in US order, "December 14, 2026", whatever
// order their browser writes dates in (decision 0107, SPEC 8). These read the
// kernel's and the modules' date words with a browser set to British English;
// ESLint's rule refuses a date written with no order named.
import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { dayWords } from "../../../kernel/web/src/account/AccountPage";
import { dayOf } from "../../../kernel/web/src/account/DeleteAccount";
import { Day } from "../../../kernel/web/src/ui/Day";
import { when } from "../../../kernel/web/src/ui/words";
import * as blog from "../../../modules/blog/web/api";
import * as campaigns from "../../../modules/campaigns/web/api";
import { whenWords } from "../../../modules/community/web/words";
import * as pages from "../../../modules/pages/web/api";
import * as social from "../../../modules/social/web/api";

const AT = "2026-12-14T15:05:00Z";

// Read in UTC, so the day and the minute are the same wherever the test runs (CodeRabbit on #260).
beforeEach(() => {
  for (const written of ["toLocaleDateString", "toLocaleString"] as const) {
    vi.spyOn(Date.prototype, written).mockImplementation(function (this: Date, order?: Intl.LocalesArgument, options?: Intl.DateTimeFormatOptions) {
      return new Intl.DateTimeFormat(order ?? "en-GB", { timeZone: "UTC", ...options }).format(this);
    });
  }
});

describe("a date, for a reader whose browser writes the day first", () => {
  it("starts with the month in the kernel's words", () => {
    expect(dayWords(AT)).toBe("Dec 14, 2026");
    expect(dayOf(AT)).toBe("December 14, 2026");
    expect(render(<Day at={AT} />).container).toHaveTextContent(/^Dec 14, 2026$/);
    expect(when(AT)).toMatch(/^Dec 14, 2026, 0?3:05\sPM$/);
  });

  it.each([
    ["blog", blog.day],
    ["campaigns", campaigns.day],
    ["pages", pages.day],
  ])("starts with the month in %s's words", (_, day) => {
    expect(day(AT)).toBe("December 14, 2026");
  });

  it.each([
    ["campaigns", campaigns.dayAndTime],
    ["social", social.dayAndTime],
  ])("starts with the month in %s's day and time", (_, moment) => {
    expect(moment(AT)).toMatch(/^December 14, 2026 at 0?3:05\sPM$/);
  });

  it("starts with the month in community's time-out line", () => {
    expect(whenWords(AT)).toMatch(/^Dec 14, 2026, 0?3:05\sPM$/);
  });
});
