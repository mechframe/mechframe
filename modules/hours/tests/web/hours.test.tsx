/**
 * hours' web half (`dev plans/contracts/hours.md` §2 and §6): the parts a site puts where it
 * likes, the page, and the admin's week, closed today, holidays, days and place. The words are
 * the server's; what's tested here is what's sent and what's shown. Every answer comes from a
 * fetch that answers by method and address.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { ADMIN, DAYS, HOURS, MANAGE, PAGE, TODAY, missing, otherZones, wayOf, type DayView, type HoursAdmin, type HoursView, type Stretch } from "../../web/api";
import hours from "../../web/module.web";
import { nextLook, zoneWords } from "../../web/reads";

type Sent = { method: string; path: string; body: Record<string, unknown> };
type Answer = { status: number; body: unknown };

const NINE: Stretch = { opens: "09:00", closes: "17:00" };
const WEEK: Stretch[][] = [[NINE], [NINE], [NINE], [NINE], [NINE], [], []];
const EASTERN = "America/New_York";
const PLACE = { kind: "Bakery", name: "", street: "12 Main Street", city: "Portland", region: "ME", postal_code: "04101", country: "US", phone: "(207) 555-0123" } as const;
const view = (more: Partial<HoursView> = {}): HoursView => ({
  set: true,
  zone: EASTERN,
  summary: "Monday to Friday 9 AM to 5 PM",
  description: "When it's open.",
  now: { open: true, words: "Open now, until 5 PM", note: "", changes_at: "2030-01-07T22:00:00+00:00" },
  week: ["Monday", "Tuesday"].map((day, at) => ({ day, words: at ? "Closed" : "9 AM to 5 PM", hours: at ? [] : [NINE], today: at === 0 })),
  days: [{ first: "2030-01-21", last: "2030-01-21", name: "Martin Luther King Jr. Day", when: "Monday, January 21, 2030", words: "Closed", note: "Back Tuesday." }],
  place: { name: "The studio", lines: ["12 Main Street", "Portland, ME 04101"], phone: "(207) 555-0123", phone_link: "tel:+12075550123", directions: "https://www.google.com/maps/search/?api=1&query=12" },
  ...more,
});
const DAY: DayView = {
  id: "0190a000-0000-7000-8000-000000000001",
  version: 4,
  first: "2030-02-11",
  last: "2030-02-16",
  kind: "hours",
  hours: [{ opens: "12:00", closes: "16:00" }],
  name: "Winter hours",
  note: "",
  when: "February 11 to 16, 2030",
  words: "Noon to 4 PM",
};
const page = (more: Partial<HoursAdmin> = {}): HoursAdmin => ({
  version: 3,
  zone: EASTERN,
  week: WEEK,
  place: PLACE,
  holidays: true,
  today: { on: "2030-01-07", words: "Monday, January 7", closed: false, note: "" },
  days: [DAY],
  ask: [{ on: "2030-01-21", name: "Martin Luther King Jr. Day", when: "Monday, January 21" }],
  shown: view(),
  ...more,
});
const FRESH = page({ version: 0, zone: "", week: [], today: null, days: [], ask: [], shown: view({ set: false, zone: "", now: null, week: [], days: [], place: null }) });
const refused = (status: number, code: string, detail: string, errors?: Record<string, string[]>): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...(errors ? { errors } : {}) },
});

/** A site whose Hours page is `held`; `answer` says what a change gets, `held` as it is if not. */
function site(held: HoursAdmin, answer: (sent: Sent) => Answer | undefined = () => undefined) {
  const state = { held, sent: [] as Sent[], reads: 0 };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname: path } = new URL(request.url);
      let found: Answer | undefined;
      if (request.method === "GET" && path === HOURS) found = { status: 200, body: state.held.shown };
      else if (request.method === "GET" && path === ADMIN) {
        state.reads += 1;
        found = { status: 200, body: state.held };
      } else if (path.startsWith("/api/hours/admin/")) {
        const text = await request.clone().text();
        const sent = { method: request.method, path, body: (text ? JSON.parse(text) : {}) as Record<string, unknown> };
        state.sent.push(sent);
        found = answer(sent) ?? { status: 200, body: state.held };
      }
      if (!found) throw new TypeError("Failed to fetch");
      return new Response(JSON.stringify(found.body), { status: found.status, headers: { "content-type": found.status >= 400 ? "application/problem+json" : "application/json" } });
    }),
  );
  return state;
}
function admin(held: HoursAdmin = page(), answer?: (sent: Sent) => Answer | undefined) {
  const state = site(held, answer);
  renderApp({ path: PAGE, modules: [hours], session: testUser({ roles: ["member", "editor"], second_factor: true, permissions: [MANAGE] }) });
  return state;
}
const press = async (name: string | RegExp, within_: { findByRole: typeof screen.findByRole } = screen) => {
  await userEvent.click(await within_.findByRole("button", { name }));
};

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("what's worked out here", () => {
  it("knows a day that's shut, one with hours and one that's open all of it", () => {
    expect([wayOf([]), wayOf([NINE]), wayOf([{ opens: "00:00", closes: "00:00" }])]).toEqual(["closed", "hours", "all"]);
    expect(wayOf([{ opens: "00:00", closes: "00:00" }, NINE])).toBe("hours");
  });

  it("asks for a time that's missing, and leaves the rest to the server", () => {
    expect(missing([NINE])).toBe("");
    expect(missing([NINE, { opens: "18:00", closes: "" }])).toBe("Fill in both times.");
  });

  it("lists every time zone once, the one that's kept too", () => {
    const zones = otherZones("Mars/Olympus");
    expect(zones).toContain("Mars/Olympus");
    expect(zones).toContain("Europe/London");
    expect(zones).not.toContain(EASTERN);
    expect(new Set(zones).size).toBe(zones.length);
  });

  it("looks again just after it opens or closes, and every five minutes at least", () => {
    const at = Date.parse("2030-01-07T22:00:00+00:00");
    expect(nextLook(view(), at - 60_000)).toBe(61_000);
    expect(nextLook(view(), at - 3_600_000)).toBe(300_000);
    expect(nextLook(view(), at + 60_000)).toBe(15_000); // a device whose clock is ahead
    expect(nextLook(undefined, at)).toBe(300_000);
    expect(nextLook(view({ now: { open: true, words: "Open 24 hours", note: "", changes_at: null } }), at)).toBe(300_000);
  });

  it("says whose time it is only to someone whose own clock says another", () => {
    const here = Intl.DateTimeFormat().resolvedOptions().timeZone;
    expect(zoneWords(here)).toBe("");
    expect(zoneWords("")).toBe("");
    const january = new Date("2030-01-07T12:00:00Z");
    expect(zoneWords(here === "Asia/Tokyo" ? EASTERN : "Asia/Tokyo", january)).toMatch(/^Times are .+ Time\.$/);
  });
});

describe("the page", () => {
  it("says now, what's coming, the week and where it is", async () => {
    site(page());
    renderApp({ path: "/hours", modules: [hours] });
    expect(await screen.findByRole("status")).toHaveTextContent("Open now, until 5 PM");
    const coming = screen.getByRole("region", { name: "Coming up" });
    expect(within(coming).getByText("Closed")).toHaveTextContent("Back Tuesday.");
    expect(within(screen.getByRole("region", { name: "The week" })).getByText("Monday")).toHaveTextContent("Monday Today");
    expect(screen.getByRole("group", { name: "Find us" })).toHaveTextContent("The studio12 Main StreetPortland, ME 04101(207) 555-0123Directions");
    expect(screen.getByRole("link", { name: "(207) 555-0123" })).toHaveAttribute("href", "tel:+12075550123");
    expect(screen.getByRole("link", { name: "Directions" })).toHaveAttribute("rel", "noreferrer");
  });

  it("says they aren't here yet, and says so when it couldn't be read", async () => {
    site(FRESH);
    const { unmount } = renderApp({ path: "/hours", modules: [hours] });
    expect(await screen.findByText("They aren't here yet.")).toBeInTheDocument();
    unmount();
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    renderApp({ path: "/hours", modules: [hours] });
    expect(await screen.findByRole("button", { name: "Try again" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("They aren't here yet.")).toBeNull();
  });

  it("is in the site's header once there's something on it", async () => {
    const links = hours.links?.["nav.public"];
    if (typeof links !== "function") throw new Error("The header's link is worked out.");
    site(page());
    expect(await links()).toEqual([expect.objectContaining({ to: "/hours" })]);
    site(FRESH);
    expect(await links()).toEqual([]);
  });
});

describe("the week", () => {
  it("is set up from nothing, every weekday from Monday's", async () => {
    const state = admin(FRESH, () => ({ status: 200, body: page() }));
    await userEvent.selectOptions(await screen.findByLabelText("Monday"), "hours");
    expect(screen.queryByRole("switch", { name: "Closed today" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add a day" })).toBeNull();
    const closes = screen.getByLabelText("Monday closes at");
    await userEvent.clear(closes);
    await userEvent.type(closes, "18:30");
    await press("Same on every weekday");
    expect(screen.getByLabelText("Friday closes at")).toHaveValue("18:30");
    expect(screen.getByLabelText("Saturday")).toHaveValue("closed");
    await userEvent.selectOptions(screen.getByLabelText("Time zone"), "America/Chicago");
    await press("Save");
    expect(await screen.findByText("Your hours are on the site.")).toBeInTheDocument();
    const long = [{ opens: "09:00", closes: "18:30" }];
    expect(state.sent).toEqual([{ method: "PUT", path: ADMIN, body: { version: 0, zone: "America/Chicago", week: [long, long, long, long, long, [], []] } }]);
    expect(await screen.findByRole("switch", { name: "Closed today" })).toBeInTheDocument();
  });

  it("takes more hours in a day, with the focus on what's new, and asks for a time left out", async () => {
    const state = admin();
    await press("Add more hours: Tuesday");
    expect(screen.getByLabelText("Tuesday opens at, 2 of 2")).toHaveFocus();
    await press("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent("Fill in both times.");
    expect(state.sent).toEqual([]);
    await press("Take away: Tuesday, 2 of 2");
    expect(screen.getByLabelText("Tuesday opens at")).toHaveFocus();
    expect(screen.queryByRole("region", { name: "Changes not saved" })).toBeNull();
  });

  it("puts what the server says of a day beside that day", async () => {
    admin(page(), () => refused(422, "hours.not_usable", "Those hours can't be used.", { "week.0": ["These run on into Tuesday's hours."] }));
    await userEvent.selectOptions(await screen.findByLabelText("Monday"), "all");
    await press("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent("These run on into Tuesday's hours.");
    expect(screen.getByLabelText("Monday")).toHaveValue("all");
  });

  it("keeps what's written when someone else changed the week, and shows theirs once it's let go", async () => {
    const theirs = page({ version: 4, week: [[], ...WEEK.slice(1)] });
    const state = admin(page(), () => {
      state.held = theirs;
      return refused(409, "kernel.settings_conflict", "Someone else saved.");
    });
    await userEvent.selectOptions(await screen.findByLabelText("Saturday"), "all");
    await press("Save");
    expect(await screen.findByText(/^Someone else changed these just now\./)).toBeInTheDocument();
    await waitFor(() => {
      expect(state.reads).toBe(2);
    });
    expect(screen.getByLabelText("Saturday")).toHaveValue("all");
    await press("Discard");
    expect(await screen.findByLabelText("Monday")).toHaveValue("closed");
    expect(screen.getByLabelText("Saturday")).toHaveValue("closed");
  });
});

describe("closed today", () => {
  it("shuts at once, takes why, and goes back", async () => {
    const on = "2030-01-07";
    const state = admin(page(), ({ body }) => {
      state.held = page({ today: { on, words: "Monday, January 7", closed: body.closed as boolean, note: body.note as string } });
      return undefined;
    });
    const shut = await screen.findByRole("switch", { name: "Closed today" });
    await userEvent.click(shut);
    expect(await screen.findByText("The site says you're closed today.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Why, if you like"), "The power's out.");
    await userEvent.click(within(screen.getByLabelText("Why, if you like").closest("form") as HTMLElement).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("It's on the site.")).toBeInTheDocument();
    await userEvent.click(shut);
    expect(await screen.findByText("You're back to your usual hours.")).toBeInTheDocument();
    expect(shut).not.toBeChecked();
    expect(state.sent).toEqual([
      { method: "PUT", path: TODAY, body: { on, closed: true, note: "" } },
      { method: "PUT", path: TODAY, body: { on, closed: true, note: "The power's out." } },
      { method: "PUT", path: TODAY, body: { on, closed: false, note: "" } },
    ]);
  });

  it("reads the page again when midnight went by on it", async () => {
    const state = admin(page(), () => refused(409, "hours.another_day", "It's Tuesday there now. Look again, then choose."));
    await userEvent.click(await screen.findByRole("switch", { name: "Closed today" }));
    expect(await screen.findByText("It's Tuesday there now. Look again, then choose.")).toBeInTheDocument();
    await waitFor(() => {
      expect(state.reads).toBe(2);
    });
  });
});

describe("holidays and other days", () => {
  it("answers a holiday with one press, and the focus stays by the list", async () => {
    const state = admin(page(), () => ({ status: 200, body: page({ ask: [{ on: "2030-02-18", name: "Presidents' Day", when: "Monday, February 18" }] }) }));
    await press("Closed on Martin Luther King Jr. Day");
    expect(await screen.findByText("Martin Luther King Jr. Day: closed.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Are you open?" })).toHaveFocus();
    await press("Open as usual on Presidents' Day");
    expect(await screen.findByText("Presidents' Day: open as usual.")).toBeInTheDocument();
    const said = { hours: [], note: "" };
    expect(state.sent).toEqual([
      { method: "POST", path: DAYS, body: { ...said, first: "2030-01-21", last: "2030-01-21", kind: "closed", name: "Martin Luther King Jr. Day" } },
      { method: "POST", path: DAYS, body: { ...said, first: "2030-02-18", last: "2030-02-18", kind: "usual", name: "Presidents' Day" } },
    ]);
  });

  it("opens the form on a holiday with other hours", async () => {
    const state = admin();
    await press("Other hours on Martin Luther King Jr. Day");
    const dialog = await screen.findByRole("dialog", { name: "Add a day" });
    expect(within(dialog).getByLabelText("That day it's")).toHaveValue("hours");
    expect(within(dialog).getByLabelText("What it is")).toHaveValue("Martin Luther King Jr. Day");
    await press("Add it", within(dialog));
    await waitFor(() => {
      expect(state.sent[0]?.body).toEqual({ first: "2030-01-21", last: "2030-01-21", kind: "hours", hours: [NINE], name: "Martin Luther King Jr. Day", note: "" });
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("asks for the day, and says beside it what the server says", async () => {
    const state = admin(page(), () => refused(409, "hours.day_taken", "Those days are on the list already.", { first: ["Those days are on the list already."] }));
    await press("Add a day");
    const dialog = await screen.findByRole("dialog", { name: "Add a day" });
    await press("Add it", within(dialog));
    expect(await within(dialog).findByText("Pick a day.")).toBeInTheDocument();
    expect(state.sent).toEqual([]);
    await userEvent.type(within(dialog).getByLabelText("Day"), "2030-02-11");
    await press("Add it", within(dialog));
    expect(await within(dialog).findByText("Those days are on the list already.")).toBeInTheDocument();
  });

  it("changes one at the version it was read, and takes it away", async () => {
    const state = admin();
    await press("Change it: Winter hours");
    let dialog = await screen.findByRole("dialog", { name: "Change this day" });
    expect(within(dialog).getByLabelText("Last day")).toHaveValue("2030-02-16");
    await userEvent.type(within(dialog).getByLabelText("Anything to add"), "Soup only.");
    await press("Save", within(dialog));
    expect(await screen.findByText("It's changed.")).toBeInTheDocument();
    await press("Change it: Winter hours");
    dialog = await screen.findByRole("dialog", { name: "Change this day" });
    await press("Take it away", within(dialog));
    expect(await screen.findByText("It's off the list. That day is like the week again.")).toBeInTheDocument();
    const path = `${DAYS}/${DAY.id}`;
    expect(state.sent).toEqual([
      { method: "PUT", path, body: { version: 4, first: "2030-02-11", last: "2030-02-16", kind: "hours", hours: DAY.hours, name: "Winter hours", note: "Soup only." } },
      { method: "DELETE", path, body: {} },
    ]);
  });

  it("keeps the form and reads the list again when someone else changed the day", async () => {
    const state = admin(page(), () => refused(409, "hours.changed", "Someone else changed it just now."));
    await press("Change it: Winter hours");
    const dialog = await screen.findByRole("dialog", { name: "Change this day" });
    await userEvent.type(within(dialog).getByLabelText("Anything to add"), "Soup only.");
    await press("Save", within(dialog));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else changed it just now.");
    await waitFor(() => {
      expect(state.reads).toBe(2);
    });
    expect(within(dialog).getByLabelText("Anything to add")).toHaveValue("Soup only.");
  });

  it("stops asking about holidays when it's told to", async () => {
    const state = admin();
    await userEvent.click(await screen.findByRole("switch", { name: "Ask about US holidays" }));
    expect(await screen.findByText("Holidays aren't asked about any more.")).toBeInTheDocument();
    expect(state.sent).toEqual([{ method: "PUT", path: ADMIN, body: { version: 3, holidays: false } }]);
  });
});

describe("the place", () => {
  it("is saved whole, with a country's letters made big", async () => {
    const state = admin();
    expect(await screen.findByText("A bakery")).toBeInTheDocument();
    expect(screen.getByText("Portland, ME 04101")).toBeInTheDocument();
    await press("Change the place");
    const dialog = await screen.findByRole("dialog", { name: "The place" });
    await userEvent.selectOptions(within(dialog).getByLabelText("What it is"), "Restaurant");
    await userEvent.clear(within(dialog).getByLabelText("Country"));
    await userEvent.type(within(dialog).getByLabelText("Country"), "ca");
    await press("Save", within(dialog));
    await waitFor(() => {
      expect(state.sent).toEqual([{ method: "PUT", path: ADMIN, body: { version: 3, place: { ...PLACE, kind: "Restaurant", country: "CA" } } }]);
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("says beside the country what's wrong with it", async () => {
    admin(page(), () => refused(422, "kernel.validation", "Some of it can't be used.", { "place.country": ["String should match pattern"] }));
    await press("Change the place");
    const dialog = await screen.findByRole("dialog", { name: "The place" });
    await press("Save", within(dialog));
    expect(await within(dialog).findByText("Two letters, such as US.")).toBeInTheDocument();
    expect(within(dialog).queryByText("Some of it can't be used.")).toBeNull();
  });
});
