import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DatePicker, choicesAt, isoOf, localOf, timeProblem, type DatePickerProps } from "./DatePicker";

/** New York's clocks, which change in the spring and the autumn. */
const HOME = process.env.TZ;
beforeEach(() => {
  process.env.TZ = "America/New_York";
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-30T10:12:00")); // a Wednesday
});
afterEach(() => {
  vi.useRealTimers();
  if (HOME === undefined) delete process.env.TZ;
  else process.env.TZ = HOME;
});

function picker(given: Partial<DatePickerProps> = {}) {
  const heard = vi.fn<(value: string, problem: string) => void>();
  function Page() {
    const [value, setValue] = useState(given.value ?? "");
    return (
      <>
        <DatePicker
          label="Goes live at"
          {...given}
          value={value}
          onChange={(next, problem) => {
            heard(next, problem);
            setValue(next);
          }}
        />
        <button
          type="button"
          onClick={() => {
            setValue("");
          }}
        >
          Clear
        </button>
      </>
    );
  }
  render(<Page />);
  const field = screen.getByLabelText<HTMLInputElement>("Goes live at");
  const type = (value: string) => fireEvent.change(field, { target: { value } });
  return { heard, field, type, last: () => heard.mock.calls.at(-1)?.[0] };
}
const words = (now: string, time = true) => choicesAt(new Date(now), time).map((choice) => choice.words);

describe("a time picked", () => {
  it("offers the next few plain ones, and says the one pressed in full, and whose it is", () => {
    const { heard, field } = picker({ time: true, ahead: true });
    expect(screen.getByRole("status")).toHaveTextContent("In your own time, Eastern Standard Time.");
    const choices = screen.getByRole("group", { name: "Quick choices" });
    expect([...choices.children].map((each) => each.textContent)).toEqual(["Today at 5 PM", "Tomorrow at 9 AM", "Friday at 9 AM", "Monday at 9 AM"]);
    fireEvent.click(screen.getByRole("button", { name: "Friday at 9 AM" }));
    expect(heard).toHaveBeenLastCalledWith("2027-01-01T09:00", "");
    expect(field).toHaveValue("2027-01-01T09:00");
    expect(screen.getByRole("button", { name: "Friday at 9 AM" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Friday, January 1, 2027 at 9:00 AM, in your own time, Eastern Standard Time.");
  });

  it("says when the form wants one", () => {
    expect(picker({ time: true, required: true }).field).toBeRequired();
    cleanup();
    expect(picker({ time: true }).field).not.toBeRequired();
  });

  it("names the zone as it is on that day", () => {
    picker({ time: true, value: "2027-07-02T18:30" });
    expect(screen.getByRole("status")).toHaveTextContent("Friday, July 2, 2027 at 6:30 PM, in your own time, Eastern Daylight Time.");
  });

  it("keeps one that's gone by in the field, says so, and hands up nothing", () => {
    const { heard, field, type, last } = picker({ time: true, ahead: true });
    type("2026-12-29T09:00");
    expect(heard).toHaveBeenLastCalledWith("", "That's already gone by. Pick a time still to come.");
    expect(field).toHaveValue("2026-12-29T09:00");
    expect(field).toBeInvalid();
    expect(field).toHaveAccessibleDescription("That's already gone by. Pick a time still to come.");
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    type("2026-12-31T09:00");
    expect(last()).toBe("2026-12-31T09:00");
    expect(field).toBeValid();
  });

  it("takes one gone by where that's allowed", () => {
    const { type, last } = picker({ time: true });
    type("2026-12-29T09:00");
    expect(last()).toBe("2026-12-29T09:00");
  });

  it("won't have a time the clocks skip in the spring", () => {
    const { field, type, last } = picker({ time: true });
    type("2027-03-14T02:30");
    expect(last()).toBe("");
    expect(field).toHaveAccessibleDescription("That time doesn't exist on that day: the clocks change then.");
  });

  it("goes with the page: emptied there, it's empty here, and a choice moves on with the clock", () => {
    const { field } = picker({ time: true, ahead: true });
    fireEvent.click(screen.getByRole("button", { name: "Today at 5 PM" }));
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(field).toHaveValue("");
    act(() => {
      vi.setSystemTime(new Date("2026-12-30T16:40:00"));
      vi.advanceTimersByTime(30_000);
    });
    expect(screen.queryByRole("button", { name: "Today at 5 PM" })).toBeNull();
  });

  it("does nothing while it's disabled", () => {
    const { field } = picker({ time: true, disabled: true });
    expect(field).toBeDisabled();
    expect(screen.getByRole("button", { name: "Tomorrow at 9 AM" })).toBeDisabled();
  });

  it("is the field alone where its choices are left out", () => {
    picker({ time: true, plain: true });
    expect(screen.queryByRole("group")).toBeNull();
  });
});

it("says tomorrow once, and never a week from today", () => {
  expect(words("2026-12-31T16:29:00")).toEqual(["Today at 5 PM", "Tomorrow at 9 AM", "Monday at 9 AM"]); // Thursday
  expect(words("2027-01-01T16:30:00")).toEqual(["Tomorrow at 9 AM", "Monday at 9 AM"]); // Friday
  expect(words("2027-01-02T10:00:00")).toEqual(["Today at 5 PM", "Tomorrow at 9 AM", "Monday at 9 AM", "Friday at 9 AM"]); // Saturday
  expect(words("2027-01-03T20:00:00")).toEqual(["Tomorrow at 9 AM", "Friday at 9 AM"]); // Sunday
  expect(choicesAt(new Date("2026-12-31T20:00:00"), true)[0]?.value).toBe("2027-01-01T09:00");
});

describe("a day picked", () => {
  it("offers today and yesterday, and says the weekday, with no time zone", () => {
    const { heard } = picker();
    fireEvent.click(screen.getByRole("button", { name: "Yesterday" }));
    expect(heard).toHaveBeenLastCalledWith("2026-12-29", "");
    expect(screen.getByRole("status")).toHaveTextContent(/^Tuesday, December 29, 2026\.$/);
  });

  it("shows what the server said of it", () => {
    const { field } = picker({ error: "Give the day it happened.", hint: "The day it happened." });
    expect(field).toHaveAccessibleDescription("The day it happened. Give the day it happened.");
  });
});

it("takes a moment to the field and back", () => {
  expect(localOf("2027-01-01T14:00:00.000Z")).toBe("2027-01-01T09:00");
  expect(isoOf("2027-01-01T09:00")).toBe("2027-01-01T14:00:00.000Z");
  expect([localOf(null), localOf("nonsense"), isoOf(""), isoOf("nonsense")]).toEqual(["", "", null, null]);
  expect([timeProblem(""), timeProblem("2027-11-07T01:30")]).toEqual(["", ""]);
});
