/**
 * chargebacks' admin pages (`dev plans/contracts/chargebacks.md` §4): the list, whether Stripe
 * tells the site, and one opened with its proof: words saved, a save someone else got to
 * first, the proof put in Stripe, and what was bought opened again. Every answer comes from a
 * fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { MANAGE, asText, failedName, moneyWords, standing, type DisputeOpened, type DisputeRow, type Telling } from "../../web/api";
import { stale } from "../../web/components/StripeTells";
import chargebacks from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const API = "/api/chargebacks/admin";
const LIST = `GET ${API}/disputes`;
const ONE = `GET ${API}/disputes/d1`;
const WORDS = `PUT ${API}/disputes/d1/words`;
const STAGE = `POST ${API}/disputes/d1/stage`;
const REOPEN = `POST ${API}/disputes/d1/reopen`;
const TELLING = `GET ${API}/telling`;
const CHECK = `POST ${API}/check`;
const PAGE = "/admin/chargebacks";

function row(overrides: Partial<DisputeRow> = {}): DisputeRow {
  return {
    id: "d1",
    money: "$32.00",
    test: false,
    says: "They say it never came",
    sold: "1 x Night Drive, Vinyl",
    state: "open",
    answerable: true,
    due_by: "2029-12-14T15:00:00+00:00",
    opened_at: "2029-12-05T15:00:00+00:00",
    closed_at: null,
    held: true,
    staged_at: null,
    ...overrides,
  };
}

function opened(overrides: Partial<DisputeOpened> = {}): DisputeOpened {
  return {
    ...row(),
    means: "The buyer says what they paid for never reached them.",
    answers: ["Proof that it did: the parcel's tracking."],
    parts: [
      { key: "product_description", label: "What was sold", text: "1 x Night Drive, Vinyl" },
      { key: "uncategorized_text", label: "What happened, in order", text: "December 5, 2029, 15:00 UTC: Order 12 paid." },
    ],
    gaps: [],
    failed: [],
    links: ["/admin/shop/orders/12"],
    words: "",
    version: 0,
    changed: false,
    let_go_at: null,
    stripe_url: "https://dashboard.stripe.com/payments/pi_1",
    ...overrides,
  };
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const list = (...items: DisputeRow[]): Answer => ok({ items, next_cursor: null });
const telling = (missing: string[] | null = [], at: string | null = new Date().toISOString()): Telling => ({ missing, asked_at: at });

function refused(status: number, code: string, detail: string): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code } };
}
const CHANGED = refused(409, "chargebacks.changed", "Someone saved these words since you opened them.");

type Sent = { asked: string; search: string; body: unknown };

function open(path: string, answers: Answers = {}): Sent[] {
  const all: Answers = { [TELLING]: ok(telling()), [LIST]: list(row()), [ONE]: ok(opened()), ...answers };
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname, search } = new URL(request.url);
      const asked = `${request.method} ${pathname}`;
      const words = request.method === "GET" ? "" : await request.clone().text();
      sent.push({ asked, search, body: words ? (JSON.parse(words) as unknown) : undefined });
      const found = all[asked];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  renderApp({ path, modules: [chargebacks], session: testUser({ roles: ["member", "owner"], second_factor: true, permissions: [MANAGE] }) });
  return sent;
}

const asks = (sent: Sent[], asked: string): Sent[] => sent.filter((each) => each.asked === asked);
const button = (name: string): HTMLElement => screen.getByRole("button", { name });
const field = async (): Promise<HTMLElement> => screen.findByRole("textbox", { name: "Your side of it" });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the words", () => {
  it("say how each one stands, and what it means for the money", () => {
    const cases: [Partial<DisputeRow>, string, RegExp][] = [
      [{}, "Waiting for your answer", /fee, which Stripe gives back if you win/],
      [{ state: "inquiry" }, "The bank is asking", /No money has been taken yet/],
      [{ answerable: false }, "The bank is deciding", /Your answer is in/],
      [{ state: "won", answerable: false }, "You won", /The money is yours/],
      [{ state: "lost", answerable: false }, "The buyer got it back", /last word/],
      [{ state: "over", answerable: false }, "Closed, nothing taken", /No money was taken/],
    ];
    for (const [how, label, money] of cases) {
      expect(standing(row(how)).label).toBe(label);
      expect(moneyWords(row(how))).toMatch(money);
    }
  });

  it("put the proof in one text, the owner's words where Stripe has them", () => {
    const { parts } = opened();
    expect(asText(parts, " They thanked us. ")).toBe(
      "What was sold:\n1 x Night Drive, Vinyl\n\nWhat happened, in order:\nThey thanked us.\n\nDecember 5, 2029, 15:00 UTC: Order 12 paid.",
    );
    expect(asText([], "They thanked us.")).toBe("What happened:\nThey thanked us.");
    expect(asText([], "")).toBe("");
    expect(failedName("stripe")).toBe("Stripe");
    expect(failedName("downloads")).toBe("This site's downloads module");
  });

  it("know when to ask Stripe again", () => {
    const now = Date.now();
    expect(stale(telling([], null), now)).toBe(true);
    expect(stale(telling(null), now)).toBe(true);
    expect(stale(telling(["charge.dispute.created"]), now)).toBe(true);
    expect(stale(telling([], new Date(now - 60_000).toISOString()), now)).toBe(false);
    expect(stale(telling([], new Date(now - 25 * 3600_000).toISOString()), now)).toBe(true);
  });
});

describe("the list", () => {
  it("shows each one with what was bought, how it stands and until when, and asks Stripe nothing", async () => {
    const sent = open(PAGE, {
      [LIST]: list(
        row({ staged_at: "2029-12-06T15:00:00+00:00" }),
        row({ id: "d2", money: "$9.99", test: true, sold: null, state: "won", answerable: false, due_by: null, closed_at: "2029-12-06T15:00:00+00:00" }),
      ),
    });
    const table = await screen.findByRole("table", { name: "The chargebacks, the ones waiting for your answer first" });
    const [, first, second] = within(table).getAllByRole("row");
    expect(first).toHaveTextContent(/\$32\.00.*1 x Night Drive, Vinyl.*Waiting for your answer.*They say it never came.*Dec 14, 2029.*In Stripe, not sent/);
    expect(second).toHaveTextContent(/\$9\.99 \(test\).*The site can't say what was bought.*You won.*Closed/);
    expect(within(table).getByRole("link", { name: "$32.00" })).toHaveAttribute("href", `${PAGE}/d1`);
    expect(asks(sent, CHECK)).toHaveLength(0);
    expect(screen.queryByText("Stripe has to tell this site first")).toBeNull();
  });

  it("says there are none, in a card, as the kit draws a page with nothing in it", async () => {
    open(PAGE, { [LIST]: list() });
    const none = await screen.findByText("No chargebacks");
    expect(none).toBeVisible();
    // The kit's dashed box is for `.mf-card > .mf-empty` alone.
    expect(none.closest(".mf-empty")?.parentElement).toHaveClass("mf-card");
  });

  it("keeps what it has when the older ones can't be read, and reads them again", async () => {
    let fails = true;
    const sent = open(PAGE, {
      [LIST]: (request) => {
        if (!new URL(request.url).searchParams.get("cursor")) return ok({ items: [row()], next_cursor: "c1" });
        return fails ? refused(500, "kernel.failed", "Something broke.") : list(row({ id: "d2", money: "$9.99" }));
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The older ones couldn't be loaded.")).toBeVisible();
    expect(screen.getByRole("link", { name: "$32.00" })).toBeVisible();
    fails = false;
    await userEvent.click(button("Try again"));
    expect(await screen.findByRole("link", { name: "$9.99" })).toBeVisible();
    expect(asks(sent, LIST).at(-1)?.search).toBe("?cursor=c1");
  });

  it("says when it can't be read, and reads it again", async () => {
    let fails = true;
    open(PAGE, { [LIST]: () => (fails ? refused(500, "kernel.failed", "Something broke.") : list(row())) });
    expect(await screen.findByText("The chargebacks couldn't be loaded.")).toBeVisible();
    fails = false;
    await userEvent.click(button("Try again"));
    expect(await screen.findByRole("link", { name: "$32.00" })).toBeVisible();
  });
});

describe("whether Stripe tells the site", () => {
  it("is asked once as the page opens, and names what's missing", async () => {
    const missing = ["charge.dispute.created", "charge.dispute.closed"];
    let answer = telling(missing);
    const sent = open(PAGE, { [TELLING]: ok(telling([], null)), [CHECK]: () => ok(answer) });
    expect(await screen.findByRole("heading", { name: "Stripe has to tell this site first" })).toBeVisible();
    for (const each of missing) expect(screen.getByText(each)).toBeVisible();
    expect(asks(sent, CHECK)).toHaveLength(1);
    await userEvent.click(button("Check again"));
    expect(await screen.findByText("Stripe still doesn't send them all.")).toBeVisible();
    answer = telling([]);
    await userEvent.click(button("Check again"));
    expect(await screen.findByText("Stripe tells this site about chargebacks now.")).toBeVisible();
    expect(screen.queryByText("Stripe has to tell this site first")).toBeNull();
  });

  it("says when it can't be told, and where to look", async () => {
    open(PAGE, { [TELLING]: ok(telling(null)), [CHECK]: ok(telling(null)) });
    expect(await screen.findByText("This site can't see whether Stripe tells it about chargebacks")).toBeVisible();
    expect(screen.getByRole("link", { name: "Open Payments" })).toHaveAttribute("href", "/admin/payments");
  });

  it("says why a check didn't go through", async () => {
    let checks = 0;
    open(PAGE, {
      [TELLING]: ok(telling(["charge.dispute.created"])),
      [CHECK]: () => {
        checks += 1;
        return checks === 1 ? ok(telling(["charge.dispute.created"])) : refused(429, "kernel.rate_limited", "Too many tries. Wait a minute.");
      },
    });
    await waitFor(() => {
      expect(checks).toBe(1);
    });
    await userEvent.click(await screen.findByRole("button", { name: "Check again" }));
    expect(await screen.findByText("Too many tries. Wait a minute.")).toBeVisible();
  });
});

describe("one opened", () => {
  it("says what the bank wants, until when, and shows the proof", async () => {
    open(`${PAGE}/d1`, { [ONE]: ok(opened({ gaps: ["The parcel hasn't been sent"], failed: ["stripe"] })) });
    expect(await screen.findByRole("heading", { level: 1, name: "$32.00" })).toBeVisible();
    expect(screen.getByText(/The bank waits until Dec 14, 2029/)).toBeVisible();
    expect(screen.getByText("Proof that it did: the parcel's tracking.")).toBeVisible();
    expect(screen.getByText("The parcel hasn't been sent")).toBeVisible();
    expect(screen.getByText("Stripe couldn't be asked")).toBeVisible();
    expect(screen.getByRole("link", { name: "See the sale" })).toHaveAttribute("href", "/admin/shop/orders/12");
    expect(screen.getByRole("link", { name: "Open it in Stripe" })).toHaveAttribute("href", "https://dashboard.stripe.com/payments/pi_1");
  });

  it("saves the owner's words, then puts them in Stripe with the proof", async () => {
    let kept = opened();
    const sent = open(`${PAGE}/d1`, {
      [ONE]: () => ok(kept),
      [WORDS]: async (request) => {
        const { words, version } = (await request.clone().json()) as { words: string; version: number };
        kept = { ...kept, words, version: version + 1 };
        return ok(kept);
      },
      [STAGE]: () => {
        kept = { ...kept, staged_at: "2029-12-06T15:00:00+00:00", changed: false };
        return ok(kept);
      },
    });
    const save = async () => userEvent.click(button("Save"));
    await userEvent.type(await field(), "They thanked us.");
    await save();
    expect(await screen.findByText("Your words are saved.")).toBeVisible();
    expect(asks(sent, WORDS)[0]?.body).toEqual({ words: "They thanked us.", version: 0 });
    expect(button("Save")).toBeDisabled();
    // Typed on and put straight in Stripe: saved first, so what goes is what's on the screen.
    await userEvent.type(await field(), " Twice.");
    await userEvent.click(button("Put this in Stripe"));
    expect(await screen.findByText("It's in Stripe. Read it there, then send it.")).toBeVisible();
    expect(asks(sent, WORDS)[1]?.body).toEqual({ words: "They thanked us. Twice.", version: 1 });
    expect(asks(sent, STAGE)[0]?.body).toEqual({ version: 2 });
    expect(screen.getByText(/It's in Stripe since .*nobody has sent it yet/)).toBeVisible();
    await userEvent.type(await field(), " And again.");
    expect(screen.getByText("What's in Stripe is older than your words. Put it in again.")).toBeVisible();
    expect(button("Put it in Stripe again")).toBeEnabled();
  });

  it("asks whose words to keep when someone saved others meanwhile", async () => {
    let first = true;
    const sent = open(`${PAGE}/d1`, {
      [ONE]: () => ok(first ? opened() : opened({ words: "Theirs", version: 4 })),
      [WORDS]: () => {
        if (!first) return ok(opened({ words: "Mine", version: 5 }));
        first = false;
        return CHANGED;
      },
    });
    await userEvent.type(await field(), "Mine");
    await userEvent.click(button("Save"));
    const asked = await screen.findByRole("alert");
    expect(asked).toHaveTextContent("Someone saved other words since you opened this");
    expect(asked).toHaveTextContent("Theirs");
    expect(button("Put this in Stripe")).toBeDisabled();
    await userEvent.click(button("Keep mine"));
    expect(await field()).toHaveValue("Mine");
    await userEvent.click(button("Save"));
    expect(await screen.findByText("Your words are saved.")).toBeVisible();
    expect(asks(sent, WORDS)[1]?.body).toEqual({ words: "Mine", version: 4 });
  });

  it("takes theirs when asked to", async () => {
    let first = true;
    open(`${PAGE}/d1`, {
      [ONE]: () => ok(first ? opened() : opened({ words: "", version: 4 })),
      [WORDS]: () => {
        first = false;
        return CHANGED;
      },
    });
    await userEvent.type(await field(), "Mine");
    await userEvent.click(button("Save"));
    expect(await screen.findByText("They left it blank.")).toBeVisible();
    await userEvent.click(button("Use theirs"));
    expect(await field()).toHaveValue("");
    expect(button("Put this in Stripe")).toBeEnabled();
  });

  it("goes on when the words saved meanwhile are the same", async () => {
    let first = true;
    open(`${PAGE}/d1`, {
      [ONE]: () => ok(first ? opened() : opened({ words: "Mine", version: 4 })),
      [WORDS]: () => {
        first = false;
        return CHANGED;
      },
    });
    await userEvent.type(await field(), "Mine");
    await userEvent.click(button("Save"));
    await waitFor(() => {
      expect(button("Save")).toBeDisabled();
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says why Stripe didn't take it", async () => {
    open(`${PAGE}/d1`, { [STAGE]: refused(409, "payments.key_lacks_disputes", "The Stripe key can't write disputes.") });
    await userEvent.click(await screen.findByRole("button", { name: "Put this in Stripe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The Stripe key can't write disputes.");
  });

  it("opens what was bought again only once that's been asked", async () => {
    let kept = opened();
    const sent = open(`${PAGE}/d1`, {
      [ONE]: () => ok(kept),
      [REOPEN]: () => {
        kept = opened({ held: false, let_go_at: "2029-12-06T15:00:00+00:00" });
        return ok(kept);
      },
    });
    expect(await screen.findByText("Closed to the buyer")).toBeVisible();
    await userEvent.click(button("Open it again"));
    const dialog = screen.getByRole("dialog", { name: "Open it to the buyer again?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Keep it closed" }));
    expect(asks(sent, REOPEN)).toHaveLength(0);
    await userEvent.click(button("Open it again"));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Open it again" }));
    expect(await screen.findByText("Open to the buyer")).toBeVisible();
    expect(screen.getByText(/Someone opened it again Dec 6, 2029/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Open it again" })).toBeNull();
    // Its button is gone, so the focus goes to what it changed.
    await waitFor(() => {
      expect(screen.getByText("Open to the buyer").closest("p")).toHaveFocus();
    });
  });

  it("keeps what was written, and asks nothing, once the bank has decided", async () => {
    open(`${PAGE}/d1`, { [ONE]: ok(opened({ state: "lost", answerable: false, words: "They thanked us.", version: 1 })) });
    expect(await screen.findByText("They thanked us.")).toBeVisible();
    expect(screen.getByText(/stay closed and nothing ships/)).toBeVisible();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: /in Stripe/ })).toBeNull();
  });

  it("copies the proof as text", async () => {
    const user = userEvent.setup();
    open(`${PAGE}/d1`);
    await user.click(await screen.findByRole("button", { name: "Copy it all" }));
    expect(await screen.findByText("The proof is copied.")).toBeVisible();
    expect(await navigator.clipboard.readText()).toContain("What was sold:\n1 x Night Drive, Vinyl");
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValueOnce(new Error("no"));
    await user.click(button("Copy it all"));
    expect(await screen.findByText(/Your browser didn't copy it/)).toBeVisible();
  });

  it("asks before leaving words behind", async () => {
    const sent = open(`${PAGE}/d1`, { [WORDS]: ok(opened({ words: "Mine", version: 1 })) });
    await userEvent.type(await field(), "Mine");
    await userEvent.click(screen.getByRole("link", { name: "All chargebacks" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Save and leave" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Chargebacks" })).toBeVisible();
    expect(asks(sent, WORDS)).toHaveLength(1);
  });

  it("says when there's no such one, and when it can't be read", async () => {
    open(`${PAGE}/d1`, { [ONE]: refused(404, "payments.dispute_not_found", "There's no such dispute.") });
    expect(await screen.findByText("There's no such chargeback")).toBeVisible();
  });

  it("reads it again when it couldn't be", async () => {
    let fails = true;
    open(`${PAGE}/d1`, { [ONE]: () => (fails ? refused(500, "kernel.failed", "Something broke.") : ok(opened())) });
    expect(await screen.findByText("The chargeback couldn't be loaded.")).toBeVisible();
    fails = false;
    await userEvent.click(button("Try again"));
    expect(await screen.findByRole("heading", { level: 1, name: "$32.00" })).toBeVisible();
  });
});
