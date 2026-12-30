/**
 * mail-log's admin page (`dev plans/contracts/mail-log.md` §2 and §7): the week in one
 * line, a site with no mail set up, each standing in words, the steps with their times,
 * the search and the two filters, and sending one again. Every answer comes from a
 * fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { READ, RETRY, asideWords, moment, monthWords, readAgainIn, steps, stoppedWords, weekWords, type Mail, type Summary } from "../../web/api";
import mailLog from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer)>;

const LIST = "GET /api/mail-log/admin/mail";
const SUMMARY = "GET /api/mail-log/admin/summary";
const ID = "11111111-1111-4111-8111-111111111111";
const AGAIN = `POST /api/mail-log/admin/mail/${ID}/retry`;
const ASKED = "2029-12-29T20:47:00+00:00";
const WHY = "The mail server doesn't know this address.";

function mail(overrides: Partial<Mail> = {}): Mail {
  return {
    id: ID,
    kind: "shop.receipt",
    label: "Order receipt",
    address: "tom@example.org",
    state: "sent",
    why: null,
    tries: 1,
    asked_at: ASKED,
    ended_at: ASKED,
    outcome_at: null,
    next_at: null,
    again: null,
    ...overrides,
  };
}

function summary(overrides: Partial<Summary> = {}): Summary {
  return {
    set_up: true,
    week: { sent: 212, not_delivered: 3, skipped: 5, stopped: 0, newsletters: 0 },
    waiting: 0,
    months: [{ month: "2029-12", sent: 1212, not_delivered: 4, skipped: 5, stopped: 0, newsletters: 9000 }],
    kinds: [
      { kind: "campaigns.newsletter", label: "Newsletter", newsletter: true },
      { kind: "shop.receipt", label: "Order receipt", newsletter: false },
    ],
    keep_days: 30,
    ...overrides,
  };
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: Mail[]): Answer => ok({ items, next_cursor: null });

function refused(status: number, code: string, detail: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } };
}

/** Answers each request, and remembers it as "GET /path?query". */
function routed(answers: Answers): string[] {
  const sent: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      const { pathname, search } = new URL(request.url);
      const asked = `${request.method} ${pathname}`;
      sent.push(`${asked}${decodeURIComponent(search)}`);
      const found = answers[asked];
      if (!found) return Promise.reject(new TypeError("Failed to fetch"));
      const answer = typeof found === "function" ? found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return Promise.resolve(new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } }));
    }),
  );
  return sent;
}

function open(answers: Answers = {}, { permissions = [READ, RETRY], path = "/admin/mail" } = {}) {
  const sent = routed({ [SUMMARY]: ok(summary()), [LIST]: list(mail()), ...answers });
  const drawn = renderApp({ path, modules: [mailLog], session: testUser({ roles: ["member", "owner"], second_factor: true, permissions }) });
  return { sent, drawn };
}

const table = async (): Promise<HTMLElement> => screen.findByRole("table", { name: "The emails, newest first" });
const asks = (sent: string[]): string[] => sent.filter((each) => each.startsWith(LIST)).map((each) => each.slice(LIST.length));

beforeEach(() => {
  vi.stubEnv("TZ", "UTC");
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("how soon the list is read again", () => {
  const now = Date.parse("2029-12-29T20:50:00+00:00");
  const between = (next: string): Mail => mail({ state: "waiting", tries: 2, ended_at: null, next_at: next });

  it("never, once every email on it has ended", () => {
    expect(readAgainIn([mail(), mail({ state: "failed" })], now)).toBe(false);
  });
  it("in seconds, while one is about to go", () => {
    expect(readAgainIn([between("2029-12-29T21:20:00+00:00"), mail({ state: "waiting", tries: 0, ended_at: null })], now)).toBe(5_000);
  });
  it("just after the next try, and each minute until one that's further off", () => {
    expect(readAgainIn([mail(), between("2029-12-29T20:50:30+00:00")], now)).toBe(32_000);
    expect(readAgainIn([between("2029-12-29T21:20:00+00:00")], now)).toBe(60_000);
    expect(readAgainIn([between("2029-12-29T20:49:00+00:00")], now)).toBe(5_000);
  });
});

describe("the week", () => {
  it("is one line, and says nothing's wrong when nothing is", async () => {
    open();
    const week = await screen.findByRole("region", { name: "The last 7 days" });
    expect(week).toHaveTextContent("212 sent, 3 not delivered, 5 not sent on purpose");
    expect(screen.queryByText("This site has no mail set up")).not.toBeInTheDocument();
  });

  it("says first that no mail is set up, and how many that stopped", async () => {
    open({ [SUMMARY]: ok(summary({ set_up: false, week: { sent: 0, not_delivered: 0, skipped: 0, stopped: 12, newsletters: 0 } })) });
    const said = await screen.findByText("This site has no mail set up");
    expect(screen.getByText(/^12 emails went nowhere in the last 7 days/)).toBeInTheDocument();
    const week = screen.getByRole("region", { name: "The last 7 days" });
    expect(said.compareDocumentPosition(week) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("counts newsletters apart, and says what's still to go", () => {
    const busy = summary({ waiting: 1, week: { sent: 1, not_delivered: 0, skipped: 0, stopped: 1, newsletters: 4812 } });
    expect(weekWords(busy)).toBe("1 sent, 0 not delivered, 0 not sent on purpose, 1 stopped with no mail set up");
    expect(asideWords(busy)).toBe("1 is waiting to go now. Newsletters aren't counted here: 4,812 emails of theirs.");
    expect(asideWords(summary())).toBe("");
    expect(stoppedWords(busy)).toMatch(/^1 email went nowhere/);
    expect(stoppedWords(summary())).toMatch(/^Nothing it's asked to send will go\./);
  });

  it("leaves the emails readable when the counts can't be read", async () => {
    open({ [SUMMARY]: refused(500, "kernel.internal", "Something went wrong.") });
    expect(await within(await table()).findByRole("rowheader", { name: "tom@example.org" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("a row", () => {
  it("says who it was for, what it was, when and how it stands", async () => {
    open({
      [LIST]: list(
        mail(),
        mail({ id: "2", state: "failed", why: WHY, again: "gone" }),
        mail({ id: "3", state: "skipped", why: "This address is already on the newsletter's list.", ended_at: null }),
        mail({ id: "4", kind: "kernel.account_deleted", label: "Account deleted", address: null }),
      ),
    });
    const [sent, failed, skipped, gone] = within(await table()).getAllByRole("row").slice(1);
    expect(sent).toHaveTextContent("tom@example.orgSentOrder receiptDec 29, 2029, 8:47 PM");
    expect(failed).toHaveTextContent(`Failed${WHY}`);
    expect(skipped).toHaveTextContent("Not sent on purposeThis address is already on the newsletter's list.");
    expect(gone).toHaveTextContent("An account that's goneSentAccount deleted");
  });

  it("opens on its steps, and shuts again", async () => {
    open({ [LIST]: list(mail({ state: "failed", why: WHY, again: "run_out" })) });
    const button = await screen.findByRole("button", { name: "Steps: Order receipt to tom@example.org" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const said = within(screen.getByRole("list", { name: "What happened" })).getAllByRole("listitem");
    expect(said.map((each) => each.textContent)).toEqual([
      "Asked for on Dec 29, 2029, 8:47 PM.",
      `It failed at 8:47 PM. ${WHY}`,
      "The code or link in it has run out, so it can't be sent again. They can ask for a new one.",
    ]);
    // Once, not beside the pill as well.
    expect(screen.getAllByText(new RegExp(WHY))).toHaveLength(1);
    await userEvent.click(button);
    expect(screen.queryByRole("list", { name: "What happened" })).not.toBeInTheDocument();
  });
});

describe("the steps", () => {
  const after = (overrides: Partial<Mail>): string[] => steps(mail(overrides)).slice(1);
  const LATER = "2029-12-30T06:02:00+00:00";

  it("are said for every standing", () => {
    expect(after({ state: "waiting", tries: 0, ended_at: null })).toEqual(["It's in the queue, and goes in a moment."]);
    expect(after({ state: "waiting", tries: 1, ended_at: null, next_at: "2029-12-29T20:57:00+00:00" })).toEqual([
      "Tried once, and it didn't go. The next try is at 8:57 PM.",
    ]);
    expect(after({ state: "waiting", tries: 3, ended_at: null })).toEqual(["Tried 3 times, and it didn't go."]);
    expect(after({ tries: 2 })).toEqual(["The mail server took it at 8:47 PM, on try 2."]);
    expect(after({ state: "delivered", outcome_at: ASKED })).toEqual([
      "The mail server took it at 8:47 PM.",
      "Their own mail server took it at 8:47 PM.",
    ]);
    expect(after({ state: "bounced", outcome_at: LATER })).toEqual([
      "The mail server took it at 8:47 PM.",
      "It came back on Dec 30, 2029, 6:02 AM.",
    ]);
    expect(after({ state: "complained", outcome_at: ASKED })[1]).toBe("They marked it as spam at 8:47 PM.");
    expect(after({ state: "unset" })).toEqual(["It went nowhere at 8:47 PM: the site had no mail set up."]);
    expect(after({ state: "skipped", ended_at: null, why: "The bot check held this sign-up." })).toEqual([
      "The site chose not to send it. The bot check held this sign-up.",
    ]);
    expect(after({ state: "failed", tries: 5, why: WHY, again: "gone" })).toEqual([
      `It failed at 8:47 PM, on try 5. ${WHY}`,
      "What it said isn't kept any more, so it can't be sent again.",
    ]);
    expect(after({ state: "failed", outcome_at: LATER, why: "It said no." })).toEqual([
      "The mail server took it at 8:47 PM.",
      "It failed on Dec 30, 2029, 6:02 AM. It said no.",
    ]);
  });

  it("give the date only on another day, and a month its name", () => {
    expect(moment(ASKED, ASKED)).toBe("at 8:47 PM");
    expect(moment(LATER, ASKED)).toBe("on Dec 30, 2029, 6:02 AM");
    expect(monthWords("2029-12")).toBe("December 2029");
  });
});

describe("the search", () => {
  it("asks for an address, says when there's nothing, and clears", async () => {
    const { sent } = open({
      [LIST]: (request) => (new URL(request.url).searchParams.has("q") ? list() : list(mail())),
    });
    await table();
    const box = screen.getByRole("searchbox", { name: "Search by address" });
    await userEvent.type(box, " nobody@example.org {Enter}");
    expect(await screen.findByText("Nothing here for “nobody@example.org”. Newsletters are left out until you pick them.")).toBeInTheDocument();
    expect(asks(sent)).toEqual(["", "?q=nobody@example.org"]);
    // A person's address isn't put in the page's own, where a shared link would carry it.
    expect(window.location.href).not.toContain("nobody");
    await userEvent.clear(box);
    expect(await table()).toBeInTheDocument();
  });

  it("offers the kinds in the log and every standing, and keeps them in the page's address", async () => {
    const { sent } = open({}, { path: "/admin/mail?state=bounced" });
    await table();
    expect(asks(sent)).toEqual(["?state=bounced"]);
    const stands = screen.getByRole("combobox", { name: "How it stands" });
    expect(stands).toHaveValue("bounced");
    const kinds = screen.getByRole("combobox", { name: "Kind of email" });
    await waitFor(() => {
      expect(within(kinds).getAllByRole("option").map((each) => each.textContent)).toEqual([
        "All but newsletters",
        "Every kind",
        "Newsletter",
        "Order receipt",
      ]);
    });
    await userEvent.selectOptions(kinds, "Newsletter");
    await userEvent.selectOptions(stands, "However it stands");
    await waitFor(() => {
      expect(asks(sent)).toEqual(["?state=bounced", "?kind=campaigns.newsletter&state=bounced", "?kind=campaigns.newsletter"]);
    });
  });

  it("doesn't ask for a standing there isn't", async () => {
    const { sent } = open({}, { path: "/admin/mail?state=toString" });
    await table();
    expect(asks(sent)).toEqual([""]);
  });

  it("shows more when asked", async () => {
    open({
      [LIST]: (request) =>
        new URL(request.url).searchParams.get("cursor") === "more"
          ? list(mail({ id: "2", address: "second@example.org" }))
          : ok({ items: [mail()], next_cursor: "more" }),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByRole("rowheader", { name: "second@example.org" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    open({
      [LIST]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? ok({ items: [mail()], next_cursor: "more" }) : up ? list(mail({ id: "2", address: "second@example.org" })) : { status: 500, body: {} },
    });

    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The older emails couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "tom@example.org" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("rowheader", { name: "second@example.org" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "tom@example.org" })).toBeInTheDocument();
    expect(screen.queryByText("The older emails couldn't be loaded.")).toBeNull();
  });

  it("says what the page is for while it's empty", async () => {
    open({ [LIST]: list(), [SUMMARY]: ok(summary({ months: [], kinds: [] })) });
    expect(await screen.findByText(/^No emails yet\./)).toBeInTheDocument();
    expect(screen.queryByText("Month by month")).not.toBeInTheDocument();
  });
});

describe("Try again", () => {
  const NAME = "Try again: Order receipt to tom@example.org";
  const failed = mail({ state: "failed", why: WHY, again: "yes" });

  it("sends a failed one again, once, and the row says so", async () => {
    let now = failed;
    const { sent } = open({
      [LIST]: () => list(now),
      [AGAIN]: () => {
        now = mail({ state: "waiting", tries: 0, ended_at: null });
        return { status: 202, body: now };
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: NAME }));
    expect(await screen.findByText("It's in the queue again. This page says how it goes.")).toBeInTheDocument();
    await waitFor(() => {
      expect(within(screen.getByRole("table", { name: "The emails, newest first" })).getByText("Waiting")).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: NAME })).not.toBeInTheDocument();
    expect(sent.filter((each) => each === AGAIN)).toHaveLength(1);
    // The button is gone, and the focus is still on its row.
    expect(screen.getByRole("button", { name: "Steps: Order receipt to tom@example.org" })).toHaveFocus();
  });

  it("says why it couldn't", async () => {
    open({ [LIST]: list(failed), [AGAIN]: refused(409, "mail-log.gone", "What it said isn't kept any more, so it can't go.") });
    await userEvent.click(await screen.findByRole("button", { name: NAME }));
    expect(await screen.findByText("What it said isn't kept any more, so it can't go.")).toBeInTheDocument();
  });

  it("isn't there for one that can't be, or for someone who may only look", async () => {
    const { drawn } = open({ [LIST]: list(mail({ state: "failed", again: "run_out" }), mail({ id: "2", state: "failed", again: "gone" })) });
    await table();
    expect(screen.queryByRole("button", { name: /^Try again/ })).not.toBeInTheDocument();
    drawn.unmount();
    open({ [LIST]: list(failed) }, { permissions: [READ] });
    await table();
    expect(screen.queryByRole("button", { name: /^Try again/ })).not.toBeInTheDocument();
  });
});

describe("what to know", () => {
  it("says what each word means, that no words are kept, and the months", async () => {
    open();
    await userEvent.click(await screen.findByText("What each word means"));
    expect(screen.getByText(/It went nowhere: this site has no mail variables/)).toBeInTheDocument();
    expect(screen.getByText(/What an email said is never kept/)).toHaveTextContent("Each stays on this page for 30 days.");
    await userEvent.click(screen.getByText("Month by month"));
    const months = screen.getByRole("table", { name: "Emails by month, newest first" });
    expect(within(months).getAllByRole("row")[1]).toHaveTextContent("December 20291,2124509,000");
  });
});
