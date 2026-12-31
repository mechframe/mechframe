/**
 * review-requests' web (`dev plans/contracts/review-requests.md` §2, §6): the switch
 * and what it says before anybody is emailed, the three lists and what's done from
 * them, a customer added and corrected, the email's preview and test, the Settings
 * section, and the page a Stop link opens. Every answer comes from a fetch that
 * answers by method and path.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { customers, dayOf, dayWords, days, hours, moduleWords, planWords, today, type Overview, type Request, type Stopped } from "../../web/api";
import reviews from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: globalThis.Request, url: URL) => Answer | Promise<Answer>)>;

const ADMIN = "/api/review-requests/admin";
const OVERVIEW = `GET ${ADMIN}/overview`;
const REQUESTS = `${ADMIN}/requests`;
const STOPPED = `${ADMIN}/stopped`;
const SWITCH = `PUT ${ADMIN}/switch`;
const STOP = "/api/review-requests/stop";
const SETTINGS = "/api/kernel/admin/settings/review-requests";

/** Noon on a day where the test runs: the page says a moment's day by the reader's own clock. */
const noon = (month: number, day: number) => new Date(2027, month - 1, day, 12).toISOString();
const uuid = (number: number) => `10000000-0000-4000-8000-${String(number).padStart(12, "0")}`;

function overview(over: Partial<Omit<Overview, "counts">> & { counts?: Partial<Overview["counts"]> } = {}): Overview {
  const { counts, ...rest } = over;
  return {
    on: true,
    missing: [],
    wait_days: 3,
    remind: false,
    remind_days: 7,
    email: {
      subject: "How did it go?",
      paragraphs: ["Hi Sam,", "Would you leave us a review?"],
      about: "About: Kitchen repaint, March 4, 2027",
      places: [{ name: "Google", url: "https://g.page/r/x/review" }],
      footer: ["You're getting this because Bright & Co did some work for you.", "Bright & Co, P.O. Box 12"],
    },
    counts: { waiting: 0, held: 0, passed: 0, asked: 0, reviewed: 0, stopped: 0, ...counts },
    ...rest,
  };
}

function request(number: number, over: Partial<Request> = {}): Request {
  return {
    id: uuid(number),
    version: 1,
    name: `Customer ${String(number)}`,
    email: `customer-${String(number)}@example.org`,
    about: "Kitchen repaint",
    done_on: "2027-03-04",
    state: "waiting",
    due_on: "2027-03-07",
    asked_at: null,
    remind_on: null,
    reminded_at: null,
    problem: null,
    from_module: null,
    ...over,
  };
}

const list = (items: unknown[], next: string | null = null): Answer => ({ status: 200, body: { items, next_cursor: next } });
const none = list([]);

function problem(status: number, code: string, detail: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...extra } };
}

function routed(answers: Answers) {
  const sent: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (asked: globalThis.Request) => {
      const url = new URL(asked.url);
      const json = asked.headers.get("content-type")?.includes("json") ? ((await asked.clone().json()) as unknown) : undefined;
      sent.push({ method: asked.method, path: `${url.pathname}${url.search}`, body: json });
      const found = answers[`${asked.method} ${url.pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(asked, url) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

const staff = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["review-requests.request.manage", "kernel.settings.manage"] });
const owner = testUser({
  roles: ["member", "owner"],
  second_factor: true,
  permissions: ["review-requests.request.manage", "review-requests.sending.switch", "kernel.settings.manage"],
});
const modules = [reviews];
const open = (session = owner, path = "/admin/review-requests") => renderApp({ path, session, modules });
const writes = (sent: { method: string; path: string; body: unknown }[]) => sent.filter((each) => each.method !== "GET");

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("says days, counts and the plan", () => {
    expect(dayWords("2027-03-04")).toBe("March 4, 2027");
    expect(dayOf(noon(3, 4))).toBe("March 4, 2027");
    expect(today(new Date(2027, 2, 4, 23, 30))).toBe("2027-03-04");
    expect([customers(1), customers(1200), days(1), days(7)]).toEqual(["1 customer", "1,200 customers", "1 day", "7 days"]);
    expect(moduleWords("gift-cards")).toBe("Gift cards");
    expect(planWords({ wait_days: 3, remind: false, remind_days: 7 })).toBe("Each customer gets one email 3 days after the work was done. No reminder.");
    expect(planWords({ wait_days: 0, remind: true, remind_days: 7 })).toBe("Each customer gets one email the day after you add them, and one reminder 7 days later.");
  });

  it("offers every hour of the day once, in the reader's own order", () => {
    const all = hours(new Date("2027-03-04T12:00:00Z"));
    expect(new Set(all.map(({ utc }) => utc)).size).toBe(24);
    expect(all[0]?.label).toMatch(/^12:\d\d AM$/);
    expect(all.at(-1)?.label).toMatch(/^11:\d\d PM$/);
  });
});

describe("the switch", () => {
  it("shows what's missing and offers no switch until nothing is", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview({ on: false, missing: ["link", "postal_address", "mail"] }) }, [`GET ${REQUESTS}`]: none });
    open();
    expect(await screen.findByText("There's nowhere to send people yet")).toBeInTheDocument();
    expect(screen.getByText("There's no postal address")).toBeInTheDocument();
    expect(screen.getByText("This site has no mail set up")).toBeInTheDocument();
    expect(screen.getByText("You can switch it on once nothing above is missing.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Switch on" })).toBeNull();
    expect(screen.getByRole("link", { name: "Add the link" })).toHaveAttribute("href", "/admin/settings");
  });

  it("says who will hear and who won't before it switches on", async () => {
    let on = false;
    const counts = { waiting: 5, passed: 2, held: 1 };
    const sent = routed({
      [OVERVIEW]: () => ({ status: 200, body: overview({ on, counts }) }),
      [`GET ${REQUESTS}`]: none,
      [SWITCH]: () => {
        on = true;
        return { status: 200, body: overview({ on, counts }) };
      },
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Switch on" }));
    const dialog = screen.getByRole("dialog", { name: "Switch on review requests?" });
    expect(dialog).toHaveTextContent("3 customers in the list will be asked, each on their own day.");
    expect(dialog).toHaveTextContent("3 customers should have been asked before today. They won’t be, unless you ask them yourself.");
    expect(dialog).toHaveTextContent("Everyone gets the same email, happy or not.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Not yet" }));
    expect(writes(sent)).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Switch on" }));
    await userEvent.click(screen.getByRole("button", { name: "Switch them on" }));
    expect(await screen.findByText("Review requests are on.")).toBeInTheDocument();
    expect(writes(sent)).toEqual([{ method: "PUT", path: `${ADMIN}/switch`, body: { on: true } }]);
    expect(await screen.findByRole("button", { name: "Switch off" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("switches off at once", async () => {
    const sent = routed({ [OVERVIEW]: { status: 200, body: overview() }, [`GET ${REQUESTS}`]: none, [SWITCH]: { status: 200, body: overview({ on: false }) } });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Switch off" }));
    expect(await screen.findByText("Review requests are off. Nobody is emailed.")).toBeInTheDocument();
    expect(writes(sent)[0]?.body).toEqual({ on: false });
  });

  it("isn't staff's to press", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview({ on: false }) }, [`GET ${REQUESTS}`]: none });
    open(staff);
    expect(await screen.findByText("Only the site’s owner can switch this on.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Switch/ })).toBeNull();
  });

  it("says why it couldn't be switched on, and keeps the question open", async () => {
    routed({
      [OVERVIEW]: { status: 200, body: overview({ on: false }) },
      [`GET ${REQUESTS}`]: none,
      [SWITCH]: problem(409, "review-requests.not_ready", "Review requests can't go out yet. They need a postal address."),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Switch on" }));
    await userEvent.click(screen.getByRole("button", { name: "Switch them on" }));
    expect(await screen.findByText("Review requests can't go out yet. They need a postal address.")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("asks everyone held only when told to", async () => {
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview({ counts: { held: 4 } }) },
      [`GET ${REQUESTS}`]: none,
      [`POST ${ADMIN}/held/ask`]: { status: 200, body: { asking: 4 } },
    });
    open();
    expect(await screen.findByText("4 customers are waiting for you to ask")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ask them all" }));
    expect(writes(sent)).toEqual([]);
    const dialog = screen.getByRole("dialog", { name: "Ask all 4 customers?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Ask them all" }));
    expect(await screen.findByText("4 customers will be asked.")).toBeInTheDocument();
    expect(writes(sent)).toHaveLength(1);
  });

  it("says what stops it while it's on", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview({ missing: ["postal_address"], counts: { held: 1 } }) }, [`GET ${REQUESTS}`]: list([request(1, { state: "held" })]) });
    open();
    expect(await screen.findByText(/Until then, nothing goes out\./)).toBeInTheDocument();
    expect(await screen.findByText("Ask by hand")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Ask/ })).toBeNull();
  });

  it("says when the page couldn't be read, and reads it again", async () => {
    let works = false;
    routed({ [OVERVIEW]: () => (works ? { status: 200, body: overview() } : problem(503, "kernel.busy", "Try again soon.")), [`GET ${REQUESTS}`]: none });
    open();
    const failed = await screen.findByText(/Whether review requests are on/, {}, { timeout: 5000 });
    expect(failed).toBeInTheDocument();
    works = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Switch off" })).toBeInTheDocument();
  });
});

describe("the customers to ask", () => {
  it("lists them with when each goes, page after page", async () => {
    routed({
      [OVERVIEW]: { status: 200, body: overview({ counts: { waiting: 2, held: 1 } }) },
      [`GET ${REQUESTS}`]: (_, url) =>
        url.searchParams.get("cursor") === "more"
          ? list([request(3, { about: "", from_module: "booking" })])
          : list([request(1, { state: "held", due_on: "2027-03-01" }), request(2)], "more"),
    });
    open();
    const table = await screen.findByRole("table", { name: "Customers to ask, the next to go first" });
    expect(within(table).getByRole("row", { name: /Customer 1/ })).toHaveTextContent("Ask by handWas due March 1, 2027");
    expect(within(table).getByRole("row", { name: /Customer 2/ })).toHaveTextContent("WaitingGoes March 7, 2027");
    expect(screen.getByRole("tab", { name: "To ask (3)" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(await screen.findByRole("row", { name: /Customer 3/ })).toHaveTextContent("Their workFinished March 4, 2027, added by Booking");
    expect(screen.getByRole("row", { name: /Customer 1/ })).toBeInTheDocument();
  });

  it("keeps the rows when the next ones can't be read", async () => {
    routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: (_, url) => (url.searchParams.get("cursor") ? problem(500, "kernel.error", "Broken.") : list([request(1)], "more")),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText(/The next customers/, {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Customer 1/ })).toBeInTheDocument();
  });

  it("asks one now after a question, and not while it's off", async () => {
    let on = true;
    const sent = routed({
      [OVERVIEW]: () => ({ status: 200, body: overview({ on }) }),
      [`GET ${REQUESTS}`]: list([request(1)]),
      [`POST ${REQUESTS}/${uuid(1)}/ask`]: { status: 200, body: request(1, { state: "asked" }) },
    });
    const { unmount } = open();
    await userEvent.click(await screen.findByRole("button", { name: "Ask now: Customer 1" }));
    const dialog = screen.getByRole("dialog", { name: "Ask Customer 1 now?" });
    expect(dialog).toHaveTextContent("The email goes to customer-1@example.org right away, and can’t be called back.");
    expect(writes(sent)).toEqual([]);
    await userEvent.click(within(dialog).getByRole("button", { name: "Ask now" }));
    expect(await screen.findByText("The email to Customer 1 is on its way.")).toBeInTheDocument();
    expect(writes(sent)).toHaveLength(1);
    unmount();
    on = false;
    open();
    expect(await screen.findByRole("button", { name: "Edit Customer 1" })).toBeInTheDocument();
    expect(await screen.findByText("Off")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ask now: Customer 1" })).toBeNull();
    expect(screen.getByText("Due March 7, 2027")).toBeInTheDocument();
  });

  it("removes one after a question", async () => {
    let rows = [request(1)];
    routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: () => list(rows),
      [`DELETE ${REQUESTS}/${uuid(1)}`]: () => {
        rows = [];
        return { status: 204 };
      },
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Remove Customer 1" }));
    await userEvent.click(within(screen.getByRole("dialog", { name: "Remove Customer 1?" })).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Customer 1 won't be asked.")).toBeInTheDocument();
    expect(await screen.findByText("Nobody to ask")).toBeInTheDocument();
  });
});

describe("adding and correcting a customer", () => {
  it("checks what's typed, then says when they'll be asked", async () => {
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: none,
      [`POST ${REQUESTS}`]: { status: 201, body: request(1, { name: "Dana Whitfield" }) },
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Add a customer" }));
    const dialog = screen.getByRole("dialog", { name: "Add a customer" });
    expect(within(dialog).getByLabelText("Day it was finished")).toHaveValue(today());
    await userEvent.click(within(dialog).getByRole("button", { name: "Add them" }));
    expect(within(dialog).getByText("Enter their name.")).toBeInTheDocument();
    expect(within(dialog).getByText("Enter their email address.")).toBeInTheDocument();
    expect(writes(sent)).toEqual([]);
    await userEvent.type(within(dialog).getByLabelText("Name"), " Dana Whitfield ");
    await userEvent.type(within(dialog).getByLabelText("Email"), "dana@example.org");
    await userEvent.type(within(dialog).getByLabelText("What you did"), "Kitchen repaint");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add them" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(screen.getByText("Dana Whitfield will be asked on March 7, 2027.")).toBeInTheDocument();
    expect(writes(sent)).toEqual([
      { method: "POST", path: REQUESTS, body: { name: "Dana Whitfield", email: "dana@example.org", about: "Kitchen repaint", done_on: today() } },
    ]);
  });

  it("says why an address is refused beside it, and anything else under the form", async () => {
    let answer = problem(422, "kernel.invalid_request", "Some of what was sent isn't valid.", { errors: { email: ["They asked not to get these emails."] } });
    routed({ [OVERVIEW]: { status: 200, body: overview({ on: false }) }, [`GET ${REQUESTS}`]: none, [`POST ${REQUESTS}`]: () => answer });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Add a customer" }));
    await userEvent.type(screen.getByLabelText("Name"), "Dana");
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.org");
    await userEvent.click(screen.getByRole("button", { name: "Add them" }));
    expect(await screen.findByText("They asked not to get these emails.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("They asked not to get these emails.");
    answer = problem(429, "kernel.rate_limited", "Too many at once. Try again in a minute.");
    await userEvent.click(screen.getByRole("button", { name: "Add them" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many at once.");
    answer = { status: 201, body: request(1, { name: "Dana" }) };
    await userEvent.click(screen.getByRole("button", { name: "Add them" }));
    expect(await screen.findByText("Dana is in the list. Nobody is asked until review requests are on.")).toBeInTheDocument();
  });

  it("corrects one at the version it was read at", async () => {
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: list([request(1, { version: 4 })]),
      [`PATCH ${REQUESTS}/${uuid(1)}`]: problem(409, "review-requests.changed", "Someone else changed this since you opened it. Reload the page to see it as it is."),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Edit Customer 1" }));
    const dialog = screen.getByRole("dialog", { name: "Edit Customer 1" });
    await userEvent.clear(within(dialog).getByLabelText("What you did"));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else changed this since you opened it.");
    expect(writes(sent)[0]?.body).toEqual({ version: 4, name: "Customer 1", email: "customer-1@example.org", about: "", done_on: "2027-03-04" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("the windows over the lists", () => {
  it("says one that's held is still for staff to ask, whatever its day", async () => {
    const held = request(1, { state: "held", due_on: "2027-03-01" });
    routed({
      [OVERVIEW]: { status: 200, body: overview({ counts: { held: 1 } }) },
      [`GET ${REQUESTS}`]: list([held]),
      [`PATCH ${REQUESTS}/${uuid(1)}`]: { status: 200, body: { ...held, name: "Dana" } },
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Edit Customer 1" }));
    await userEvent.clear(screen.getByLabelText("Name"));
    await userEvent.type(screen.getByLabelText("Name"), "Dana");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Dana is saved. Their day has passed, so they're still yours to ask by hand.")).toBeInTheDocument();
  });

  it("marks what has to be filled in", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview() }, [`GET ${REQUESTS}`]: none });
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Add a customer" }));
    for (const name of ["Name", "Email", "Day it was finished"]) expect(screen.getByLabelText(name)).toBeRequired();
    expect(screen.getByLabelText("What you did")).not.toBeRequired();
  });

  it.each([
    { name: "a removal", first: "Remove Customer 1", then: "Remove", answers: `DELETE ${REQUESTS}/${uuid(1)}`, over: {} },
    { name: "switching on", first: "Switch on", then: "Switch them on", answers: SWITCH, over: { on: false } },
    { name: "asking them all", first: "Ask them all", then: "Ask them all", answers: `POST ${ADMIN}/held/ask`, over: { counts: { held: 2 } } },
  ])("keeps the question open by Escape too while $name is under way", async ({ first, then, answers, over }) => {
    let answer: (() => void) | undefined;
    routed({
      [OVERVIEW]: { status: 200, body: overview(over) },
      [`GET ${REQUESTS}`]: list([request(1)]),
      [answers]: () =>
        new Promise((resolve) => {
          answer = () => {
            resolve(answers.startsWith("DELETE") ? { status: 204 } : { status: 200, body: answers === SWITCH ? overview() : { asking: 2 } });
          };
        }),
    });
    open();
    await userEvent.click(await screen.findByRole("button", { name: first }));
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: then }));
    await waitFor(() => {
      expect(answer).toBeDefined();
    });
    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(screen.getByRole("dialog")).toBe(dialog);
    answer?.();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });
});

describe("who was asked, and who never is", () => {
  const asked = { asked_at: noon(3, 7) };

  it("says how each one stands, and marks a review with a way back", async () => {
    const rows = [
      request(1, { state: "asked", ...asked, remind_on: "2027-03-14" }),
      request(2, { state: "reviewed", ...asked, reminded_at: noon(3, 14) }),
      request(3, { state: "stopped", ...asked, problem: "That address doesn't exist." }),
      request(4, { state: "stopped", ...asked }),
    ];
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: list(rows),
      [`POST ${REQUESTS}/${uuid(1)}/reviewed`]: { status: 200, body: rows[0] },
      [`POST ${REQUESTS}/${uuid(2)}/reviewed`]: { status: 200, body: rows[1] },
    });
    open(staff, "/admin/review-requests?tab=asked");
    const row = async (number: number) => await screen.findByRole("row", { name: new RegExp(`Customer ${String(number)}`) });
    expect(await row(1)).toHaveTextContent("AskedAsked March 7, 2027Reminder goes March 14, 2027");
    expect(await row(2)).toHaveTextContent("Left a reviewAsked March 7, 2027Reminded March 14, 2027");
    expect(await row(3)).toHaveTextContent("Didn’t arriveAsked March 7, 2027That address doesn't exist.");
    expect(await row(4)).toHaveTextContent("StoppedAsked March 7, 2027");
    expect(sent.some((each) => each.path === `${REQUESTS}?tab=asked`)).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "They reviewed: Customer 1" }));
    expect(await screen.findByText("Marked: Customer 1 left a review.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo: Customer 2 left a review" }));
    expect(await screen.findByText("Customer 2 is back to asked.")).toBeInTheDocument();
    expect(writes(sent).map((each) => each.body)).toEqual([{ reviewed: true }, { reviewed: false }]);
  });

  it("forgets one, saying their address stays on the list", async () => {
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: list([request(1, { state: "asked", ...asked })]),
      [`DELETE ${REQUESTS}/${uuid(1)}`]: { status: 204 },
    });
    open(staff, "/admin/review-requests?tab=asked");
    await userEvent.click(await screen.findByRole("button", { name: "Remove Customer 1" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Their address goes on the Don’t ask list");
    await userEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Customer 1 is removed, and won't be asked again.")).toBeInTheDocument();
    expect(writes(sent)).toHaveLength(1);
  });

  it("adds an address by hand, and takes off only one of staff's", async () => {
    const row = (number: number, why: Stopped["why"]): Stopped => ({ id: uuid(number), email: `no-${String(number)}@example.org`, why, since: noon(3, 7) });
    let refused = true;
    const sent = routed({
      [OVERVIEW]: { status: 200, body: overview() },
      [`GET ${REQUESTS}`]: none,
      [`GET ${STOPPED}`]: list([row(1, "asked"), row(2, "staff"), row(3, "bounced"), row(4, "complained")]),
      [`POST ${STOPPED}`]: () =>
        refused
          ? problem(422, "kernel.invalid_request", "Some of what was sent isn't valid.", { errors: { "body.email": ["Enter one email address, like name@example.com."] } })
          : { status: 201, body: row(5, "staff") },
      [`DELETE ${STOPPED}/${uuid(2)}`]: { status: 204 },
    });
    open(staff);
    await userEvent.click(await screen.findByRole("tab", { name: "Don't ask" }));
    expect(await screen.findByRole("row", { name: /no-1@/ })).toHaveTextContent("They askedMarch 7, 2027");
    expect(screen.getByRole("row", { name: /no-3@/ })).toHaveTextContent("Mail to them bounces");
    expect(screen.getByRole("row", { name: /no-4@/ })).toHaveTextContent("Marked one as spam");
    expect(screen.getAllByRole("button", { name: /^Take off the list/ })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Take off the list: no-2@example.org" }));
    expect(await screen.findByText("no-2@example.org can be asked again.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Never ask someone" }));
    const dialog = screen.getByRole("dialog", { name: "Never ask someone" });
    await userEvent.type(within(dialog).getByLabelText("Email"), "dana");
    await userEvent.click(within(dialog).getByRole("button", { name: "Never ask them" }));
    expect(await within(dialog).findByText("Enter one email address, like name@example.com.")).toBeInTheDocument();
    refused = false;
    await userEvent.type(within(dialog).getByLabelText("Email"), "@example.org");
    await userEvent.click(within(dialog).getByRole("button", { name: "Never ask them" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(writes(sent).at(-1)?.body).toEqual({ email: "dana@example.org" });
  });

  it("says when nobody is there yet", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview() }, [`GET ${REQUESTS}`]: none, [`GET ${STOPPED}`]: none });
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Asked" }));
    expect(await screen.findByText("Nobody has been asked yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Don't ask" }));
    expect(await screen.findByText("Nobody here yet")).toBeInTheDocument();
  });

  it.each(["to-ask", "asked", "dont-ask"])("says when the list %s couldn't be read", async (tab) => {
    routed({ [OVERVIEW]: { status: 200, body: overview() } });
    open(owner, `/admin/review-requests?tab=${tab}`);
    expect(await screen.findByText(tab === "dont-ask" ? /The addresses/ : /The customers/, {}, { timeout: 5000 })).toBeInTheDocument();
  });
});

describe("the email", () => {
  it("shows it as a customer gets it, and sends a test to the reader", async () => {
    routed({
      [OVERVIEW]: { status: 200, body: overview({ on: false }) },
      [`GET ${REQUESTS}`]: none,
      [`POST ${ADMIN}/test`]: { status: 200, body: { to: "me@example.org" } },
    });
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "The email" }));
    expect(screen.getByText("How did it go?")).toBeInTheDocument();
    expect(screen.getByText("Hi Sam,")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Review us on Google\s*\(opens in a new tab\)$/ })).toHaveAttribute("href", "https://g.page/r/x/review");
    expect(screen.getByText("Stop these emails")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send me a test" }));
    expect(await screen.findByText("A test is on its way to me@example.org.")).toBeInTheDocument();
  });

  it("offers no test on a site with no mail", async () => {
    routed({ [OVERVIEW]: { status: 200, body: overview({ on: false, missing: ["mail"] }) } });
    open(owner, "/admin/review-requests?tab=email");
    expect(await screen.findByText("Hi Sam,")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send me a test" })).toBeNull();
  });
});

describe("the page a Stop link opens", () => {
  it("changes nothing until Stop is pressed", async () => {
    const sent = routed({ [`POST ${STOP}`]: { status: 200, body: { email_hint: "d…@example.org", stopped: true } } });
    renderApp({ path: "/review-requests/stop?token=abc", modules });
    expect(await screen.findByRole("heading", { level: 1, name: "Stop review emails" })).toBeInTheDocument();
    expect(sent.filter((each) => each.path.startsWith(STOP))).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Stop" }));
    const done = await screen.findByRole("status");
    expect(done).toHaveTextContent("That’s stoppedWe won’t email d…@example.org to ask for a review again.");
    expect(done).toHaveFocus();
    expect(sent.find((each) => each.path.startsWith(STOP))?.path).toBe(`${STOP}?token=abc`);
  });

  it("says a link that isn't known, one that failed, and one with nothing in it", async () => {
    let answer = problem(404, "review-requests.unknown_link", "This link isn't one the site knows any more.");
    routed({ [`POST ${STOP}`]: () => answer });
    const { unmount } = renderApp({ path: "/review-requests/stop?token=abc", modules });
    await userEvent.click(await screen.findByRole("button", { name: "Stop" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This link isn't one the site knows any more.");
    answer = problem(500, "kernel.error", "Broken.");
    await userEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByText("That didn't go through. Try again in a moment.")).toBeInTheDocument();
    unmount();
    renderApp({ path: "/review-requests/stop", modules });
    expect(await screen.findByText(/This page needs the link from the email/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop" })).toBeNull();
  });
});

describe("Settings", () => {
  const values = {
    on: false,
    google_link: "",
    other_link: "",
    other_name: "",
    subject: "How did it go?",
    message: "Hi ${name},",
    postal_address: "",
    wait_days: 3,
    send_hour: 15,
    remind: false,
    remind_days: 7,
    per_day: 50,
  };
  let saved: Record<string, unknown>[];
  beforeEach(() => {
    saved = [];
  });
  const empty = { status: 200, body: { items: [], next_cursor: null, people: {} } };
  /** The rest of the Site tab, which every section of Settings is on. */
  const site: Answers = {
    "GET /api/kernel/admin/settings/kernel.site": {
      status: 200,
      body: { version: 1, values: { description: "", kind: "Organization", logo: "", card_image: "", same_as: [], llms_summary: "", ai_crawlers: "allow" } },
    },
    "GET /api/kernel/admin/settings/kernel.auth": { status: 200, body: { version: 0, values: { sign_up_mode: "closed" } } },
    "GET /api/kernel/admin/settings/kernel.site/history": empty,
    "GET /api/kernel/admin/settings/kernel.auth/history": empty,
    [`GET ${SETTINGS}/history`]: empty,
  };
  const answers = (put: () => Answer = () => ({ status: 200, body: { version: 2, changed: [], merged: [] } })): Answers => ({
    ...site,
    [`GET ${SETTINGS}`]: { status: 200, body: { version: 1, values } },
    [`PUT ${SETTINGS}`]: async (asked) => {
      saved.push((await asked.json()) as Record<string, unknown>);
      return put();
    },
  });

  it("saves the link, the words, the address and when it goes, and never the switch", async () => {
    routed(answers());
    open(owner, "/admin/settings");
    await userEvent.type(await screen.findByLabelText("Your Google review link"), "https://g.page/r/x/review");
    await userEvent.type(screen.getByLabelText("Link to one other place"), "https://facebook.com/x");
    await userEvent.type(screen.getByLabelText("What to call that place"), "Facebook");
    await userEvent.type(screen.getByLabelText("The email's subject"), "!");
    await userEvent.type(screen.getByLabelText("The email's words"), " thanks");
    await userEvent.type(screen.getByLabelText("Your postal address"), "P.O. Box 12");
    const wait = screen.getByLabelText("Days to wait after the work");
    await userEvent.clear(wait);
    expect(wait).toHaveDisplayValue("");
    await userEvent.type(wait, "5");
    await userEvent.selectOptions(screen.getByLabelText("Time of day"), "14");
    expect(screen.queryByLabelText("Days until the reminder")).toBeNull();
    await userEvent.click(screen.getByRole("switch", { name: /Send one reminder/ }));
    const until = screen.getByLabelText("Days until the reminder");
    await userEvent.clear(until);
    await userEvent.type(until, "10");
    const most = screen.getByLabelText("Most emails a day");
    await userEvent.clear(most);
    await userEvent.type(most, "20");
    await userEvent.tab();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saved).toHaveLength(1);
    });
    expect(saved[0]).toEqual({
      version: 1,
      changes: {
        google_link: "https://g.page/r/x/review",
        other_link: "https://facebook.com/x",
        other_name: "Facebook",
        subject: "How did it go?!",
        message: "Hi ${name}, thanks",
        postal_address: "P.O. Box 12",
        wait_days: 5,
        send_hour: 14,
        remind: true,
        remind_days: 10,
        per_day: 20,
      },
    });
  });

  it("shows the reminder's days with reminders off while the site refuses them", async () => {
    routed(answers(() => problem(422, "kernel.invalid_request", "Some of what was sent isn't valid.", { errors: { remind_days: ["Input should be greater than or equal to 3"] } })));
    open(owner, "/admin/settings");
    const remind = await screen.findByRole("switch", { name: /Send one reminder/ });
    await userEvent.click(remind);
    const until = screen.getByLabelText("Days until the reminder");
    await userEvent.clear(until);
    await userEvent.type(until, "0");
    await userEvent.click(remind);
    expect(screen.queryByLabelText("Days until the reminder")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByLabelText("Days until the reminder")).toHaveAccessibleDescription(/greater than or equal to 3/);
  });

  it("asks which words to keep when someone else saved them first", async () => {
    let first = true;
    routed(
      answers(() => {
        if (!first) return { status: 200, body: { version: 3, changed: ["subject"], merged: [] } };
        first = false;
        return problem(409, "kernel.settings_conflict", "Someone else saved this.", {
          version: 2,
          at: null,
          conflicts: [{ field: "subject", yours: "Mine", theirs: "Theirs" }],
        });
      }),
    );
    open(owner, "/admin/settings");
    const subject = await screen.findByLabelText("The email's subject");
    await userEvent.clear(subject);
    await userEvent.type(subject, "Mine");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    const field = within(asked).getByRole("group", { name: "The email's subject" });
    expect(field).toHaveTextContent("Theirs");
    await userEvent.click(within(field).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("Settings saved.")).toBeInTheDocument();
    expect(saved[1]).toEqual({ version: 2, changes: { subject: "Mine" } });
  });

  it("says when they couldn't be read", async () => {
    routed({ ...site, [`GET ${SETTINGS}`]: problem(500, "kernel.error", "Broken.") });
    open(owner, "/admin/settings");
    expect(await screen.findByText(/The review requests' settings/, {}, { timeout: 5000 })).toBeInTheDocument();
  });
});
