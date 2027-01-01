/**
 * licensing 0.1.1's other staff pages (`dev plans/contracts/licensing.md` §2 and §4):
 * the license types and their agreements, the licenses sold, the requests, and the
 * line in Settings. Every answer comes from a fetch that answers by path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp } from "@/kernel/testing";

import { browser } from "../../web/api";
import { REQUEST } from "../../web/admin";
import { heldWords, replyTo } from "../../web/components/RequestPanel";
import licensing from "../../web/module.web";
import { agreementRows, newestOf } from "../../web/pages/AgreementsAdmin";
import { waitingWords } from "../../web/pages/RequestsAdmin";
import { tierForm, tierProblems } from "../../web/pages/TiersAdmin";
import { L, R, agreement, artist, calls, held, json, license, owner, problem, request, routed, store, tier } from "./support";

const TIERS = "/api/licensing/admin/tiers";
const TEMPLATES = "/api/licensing/admin/templates";
const LICENSES = "/api/licensing/admin/licenses";
const REQUESTS = "/api/licensing/admin/requests";
const FIELDS = [{ name: "licensee_name", what: "The buyer's legal name" }];
const SKELETON = "For {{ licensee_name }}.\n[LAWYER: the term.]\n[LAWYER: the governing law.]";

function open(path: string, session = owner) {
  return renderApp({ path, modules: [licensing], session });
}

const templates = (items = [agreement()]) => ({ status: 200, body: { items, fields: FIELDS } });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("who sees which page", () => {
  it("lists every page for the owner, and only Beats for an artist", async () => {
    routed({ "GET /api/licensing/admin/works": { status: 200, body: { items: [], next_cursor: null } } });
    const first = open("/admin/licensing/beats");
    for (const name of ["Beats", "License types", "Agreements", "Licenses sold", "Requests"]) {
      expect((await screen.findAllByRole("link", { name }))[0]).toBeInTheDocument();
    }
    first.unmount();
    open("/admin/licensing/beats", artist);
    expect((await screen.findAllByRole("link", { name: "Beats" }))[0]).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Licenses sold" })).not.toBeInTheDocument();
  });
});

// --- license types -----------------------------------------------------------------------------

describe("License types", () => {
  const listed = (items = [tier(), tier({ key: "exclusive", name: "Exclusive", price: 49900, per_work: true, files: ["wav", "stems", "mp3"], exclusive: true, template: "exclusive", position: 2 })]) => ({
    status: 200,
    body: { items },
  });

  it("says each one's price, files and agreement, and which agreement isn't in use", async () => {
    routed({ [`GET ${TIERS}`]: listed(), [`GET ${TEMPLATES}`]: templates([agreement(), agreement({ key: "exclusive", active: false, unfinished: true })]) });
    open("/admin/licensing/tiers");
    const row = await screen.findByRole("row", { name: /Exclusive, sold once/ });
    expect(within(row).getByText("Set per beat, from $499.00")).toBeInTheDocument();
    expect(within(row).getByText("WAV, stems and MP3")).toBeInTheDocument();
    expect(await within(row).findByText("Not in use yet")).toBeInTheDocument();
    const basic = screen.getByRole("row", { name: /Basic/ });
    expect(within(basic).getByText("$49.99")).toBeInTheDocument();
    expect(within(basic).queryByText("Not in use yet")).not.toBeInTheDocument();
  });

  it("saves the next version from the one it read", async () => {
    const sent = routed({ [`GET ${TIERS}`]: listed(), [`GET ${TEMPLATES}`]: templates(), [`PUT ${TIERS}/basic`]: { status: 200, body: tier({ version: 3, price: 5999 }) } });
    open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    const price = within(dialog).getByRole("textbox", { name: "Price" });
    await userEvent.clear(price);
    await userEvent.type(price, "59.99");
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "MP3" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(await json(calls(sent, "PUT", `${TIERS}/basic`)[0])).toEqual({
      version: 2,
      name: "Basic",
      price: 5999,
      per_work: false,
      files: ["wav", "mp3"],
      exclusive: false,
      buyer_share: 50,
      template: "lease",
      position: 0,
    });
  });

  it("adds one under a key made from its name", async () => {
    const sent = routed({ [`GET ${TIERS}`]: listed([]), [`GET ${TEMPLATES}`]: templates(), [`PUT ${TIERS}/premium-plus`]: { status: 200, body: tier({ key: "premium-plus", version: 1 }) } });
    open("/admin/licensing/tiers");
    expect(await screen.findByText("No licenses yet")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Add license" })).toBeEnabled();
    });
    await userEvent.click(screen.getByRole("button", { name: "Add license" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a license" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(within(dialog).getByText("A license needs a name.")).toBeInTheDocument();
    expect(within(dialog).getByText("Pick the agreement it's sold under.")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Name" }), "Premium Plus");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Price" }), "99.99");
    await userEvent.selectOptions(within(dialog).getByRole("combobox", { name: "Agreement" }), "Lease");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PUT", `${TIERS}/premium-plus`)).toHaveLength(1);
    });
    expect(await json(calls(sent, "PUT", `${TIERS}/premium-plus`)[0])).toMatchObject({ version: 0, name: "Premium Plus", price: 9999 });
  });

  it("says what someone else saved meanwhile before it replaces it", async () => {
    let saves = 0;
    const theirs = tier({ version: 3, price: 7900 });
    const sent = routed({
      [`GET ${TIERS}`]: () => listed([saves > 0 ? theirs : tier()]),
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TIERS}/basic`]: () => ((saves += 1) === 1 ? problem(409, "licensing.changed", "Someone saved this license.") : { status: 200, body: tier({ version: 4 }) }),
    });
    open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText(/it's Basic now, \$79\.00, with WAV\. Save again to replace that/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PUT", `${TIERS}/basic`)).toHaveLength(2);
    });
    expect(await json(calls(sent, "PUT", `${TIERS}/basic`)[1])).toMatchObject({ version: 3, price: 4999 });
  });

  it("asks before it takes one off offer", async () => {
    const sent = routed({ [`GET ${TIERS}`]: listed(), [`GET ${TEMPLATES}`]: templates(), [`DELETE ${TIERS}/basic`]: { status: 204 } });
    open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Take off offer: Basic" }));
    expect(calls(sent, "DELETE", `${TIERS}/basic`)).toHaveLength(0);
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Take Basic off offer?" })).getByRole("button", { name: "Take off offer" }));
    expect(await screen.findByText("Basic is off offer.")).toBeInTheDocument();
  });

  it("keeps what's typed while a save is on its way, for the next one", async () => {
    const saving = held({ status: 200, body: tier({ version: 3, price: 5999 }) });
    let saves = 0;
    const sent = routed({
      [`GET ${TIERS}`]: listed(),
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TIERS}/basic`]: () => ((saves += 1) === 1 ? saving.when() : { status: 200, body: tier({ version: 4 }) }),
    });
    open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    const name = within(dialog).getByRole("textbox", { name: "Name" });
    await userEvent.type(name, " Plus");
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Basic is on offer. Save again to keep what you've changed since.")).toBeInTheDocument();
    expect(name).toHaveValue("Basic Plus");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(await json(calls(sent, "PUT", `${TIERS}/basic`)[1])).toMatchObject({ version: 3, name: "Basic Plus" });
  });

  it("leaves the dialog opened since alone when an older one's answer comes", async () => {
    const saving = held({ status: 200, body: tier({ version: 3 }) });
    const retiring = held({ status: 204 });
    routed({
      [`GET ${TIERS}`]: listed(),
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TIERS}/basic`]: saving.when,
      [`DELETE ${TIERS}/basic`]: retiring.when,
    });
    open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const first = await screen.findByRole("dialog", { name: "Edit Basic" });
    await userEvent.click(within(first).getByRole("button", { name: "Save" }));
    await userEvent.click(within(first).getByRole("button", { name: "Cancel" }));
    await userEvent.click(screen.getByRole("button", { name: "Edit Exclusive" }));
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Basic is on offer.")).toBeInTheDocument();
    await userEvent.click(within(screen.getByRole("dialog", { name: "Edit Exclusive" })).getByRole("button", { name: "Cancel" }));

    await userEvent.click(screen.getByRole("button", { name: "Take off offer: Basic" }));
    const second = await screen.findByRole("dialog", { name: "Take Basic off offer?" });
    await userEvent.click(within(second).getByRole("button", { name: "Take off offer" }));
    await userEvent.click(within(second).getByRole("button", { name: "Keep it" }));
    await userEvent.click(screen.getByRole("button", { name: "Take off offer: Exclusive" }));
    act(() => {
      retiring.go();
    });
    expect(await screen.findByText("Basic is off offer.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Take Exclusive off offer?" })).toBeInTheDocument();
  });

  it("sets a price in yen as it's typed", async () => {
    // CodeRabbit on #327: 500 yen was saved as 50,000, and 4,999 shown as 49.99.
    const sent = routed({
      "GET /api/licensing/admin/store": { status: 200, body: store({ currency: "jpy" }) },
      [`GET ${TIERS}`]: listed([tier()]),
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TIERS}/basic`]: { status: 200, body: tier({ version: 3, price: 500 }) },
    });
    open("/admin/licensing/tiers");
    expect(await screen.findByText("¥4,999")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    const price = within(dialog).getByRole("textbox", { name: "Price" });
    expect(price).toHaveValue("4999");
    expect(price).toHaveAccessibleDescription("In JPY, such as 5000.");
    await userEvent.clear(price);
    await userEvent.type(price, "500");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(calls(sent, "PUT", `${TIERS}/basic`)).toHaveLength(1);
    });
    expect(await json(calls(sent, "PUT", `${TIERS}/basic`)[0])).toMatchObject({ price: 500 });
  });

  it("sets no price until it knows the currency", async () => {
    let up = false;
    routed({
      "GET /api/licensing/admin/store": () => (up ? { status: 200, body: store({ currency: "eur" }) } : problem(503, "kernel.unavailable", "The site is busy.")),
      [`GET ${TIERS}`]: listed(),
      [`GET ${TEMPLATES}`]: templates(),
    });
    open("/admin/licensing/tiers");
    const again = await screen.findByRole("button", { name: "Try again" }, { timeout: 5000 });
    expect(screen.getByRole("button", { name: "Add license" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Edit Basic" })).not.toBeInTheDocument();
    up = true;
    await userEvent.click(again);
    expect(await screen.findByText("€49.99")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add license" })).toBeEnabled();
  });

  it("asks before a license being edited is left, by a link or by closing the tab", async () => {
    const saving = held({ status: 200, body: tier({ version: 3, name: "Basic Plus" }) });
    const sent = routed({ [`GET ${TIERS}`]: listed(), [`GET ${TEMPLATES}`]: templates(), [`PUT ${TIERS}/basic`]: saving.when });
    const { router } = open("/admin/licensing/tiers");
    const closing = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    expect(closing()).toBe(false);
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Name" }), " Plus");
    expect(closing()).toBe(true);

    const away = async (then: string) => {
      act(() => {
        void router.navigate("/admin/licensing/agreements");
      });
      const asked = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
      await userEvent.click(within(asked).getByRole("button", { name: then }));
    };
    await away("Stay");
    expect(within(dialog).getByRole("textbox", { name: "Name" })).toHaveValue("Basic Plus");
    // Its Save on its way already, the leave waits for that one and sends no second.
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await away("Save and leave");
    act(() => {
      saving.go();
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/agreements");
    });
    expect(calls(sent, "PUT", `${TIERS}/basic`)).toHaveLength(1);
  });

  it("replaces nobody's save unseen when a leave was waiting on the one that was refused", async () => {
    const theirs = tier({ version: 3, price: 7900 });
    const saving = held(problem(409, "licensing.changed", "Someone saved this license."));
    let refused = false;
    const sent = routed({
      [`GET ${TIERS}`]: () => listed([refused ? theirs : tier()]),
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TIERS}/basic`]: async () => {
        const answer = await saving.when();
        refused = true;
        return answer;
      },
    });
    const { router } = open("/admin/licensing/tiers");
    await userEvent.click(await screen.findByRole("button", { name: "Edit Basic" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Basic" });
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Name" }), " Plus");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    act(() => {
      void router.navigate("/admin/licensing/agreements");
    });
    const asked = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    await userEvent.click(within(asked).getByRole("button", { name: "Save and leave" }));
    act(() => {
      saving.go();
    });
    expect(await within(asked).findByText(/it's Basic now, \$79\.00, with WAV\. Save again to replace that/)).toBeInTheDocument();
    expect(calls(sent, "PUT", `${TIERS}/basic`)).toHaveLength(1);
    expect(router.state.location.pathname).toBe("/admin/licensing/tiers");
  });

  it("checks a license before it's sent", () => {
    const form = tierForm(tier(), 0, "usd");
    expect(tierProblems(form, false, new Set(["basic"]), "usd")).toEqual({});
    expect(tierProblems({ ...form, files: [], buyer_share: "101", position: "x", price: "free" }, false, new Set(), "usd")).toEqual({
      files: "It comes with one file at least.",
      buyer_share: "A whole number from 0 to 100.",
      position: "A whole number from 0 to 100.",
      price: "A price such as 50 or 49.99.",
    });
    expect(tierProblems({ ...form, name: "BASIC" }, true, new Set(["basic"]), "usd").name).toMatch(/already/);
    expect(tierProblems({ ...form, name: "99" }, true, new Set(), "usd").name).toBe("Its name needs a letter from A to Z.");
    expect(tierProblems(form, false, new Set(), "jpy").price).toBe("A whole number, such as 5000.");
  });
});

// --- agreements --------------------------------------------------------------------------------

describe("Agreements", () => {
  it("makes one row of an agreement's version in use and its newest", () => {
    const rows = agreementRows([agreement({ version: 3, active: false, unfinished: true, body: SKELETON }), agreement({ version: 2 }), agreement({ key: "exclusive", active: false })]);
    expect(rows.map((each) => [each.key, each.active?.version ?? null, each.newest.version])).toEqual([
      ["exclusive", null, 1],
      ["lease", 2, 3],
    ]);
    expect(rows.map(newestOf)).toEqual(["Version 1 is ready to put in use", "Version 3 needs a lawyer in 2 places"]);
    expect(agreementRows([agreement({ version: 2 }), agreement({ version: 3, active: false })])[0]).toMatchObject({ active: { version: 2 }, newest: { version: 3 } });
  });

  it("lists who uses each", async () => {
    routed({ [`GET ${TEMPLATES}`]: templates(), [`GET ${TIERS}`]: { status: 200, body: { items: [tier(), tier({ key: "premium", name: "Premium" }), tier({ key: "old", name: "Old", active: false })] } } });
    open("/admin/licensing/agreements");
    const row = await screen.findByRole("row", { name: /Lease/ });
    expect(await within(row).findByText("Basic and Premium")).toBeInTheDocument();
    expect(within(row).getByText("Version 1 in use")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add agreement" })).toHaveAttribute("href", "/admin/licensing/agreements/new");
  });

  it("calls no agreement unused while the licenses can't be read", async () => {
    let down = true;
    routed({
      [`GET ${TEMPLATES}`]: templates(),
      [`GET ${TIERS}`]: () => (down ? problem(503, "kernel.unavailable", "The site is busy.") : { status: 200, body: { items: [tier()] } }),
    });
    open("/admin/licensing/agreements");
    const row = await screen.findByRole("row", { name: /Lease/ });
    expect(await within(row).findByText("Not known")).toBeInTheDocument();
    expect(screen.queryByText("No license on offer")).not.toBeInTheDocument();
    down = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await within(row).findByText("Basic")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("puts in use the version that was read, whatever is saved while it asks", async () => {
    let items = [agreement({ version: 2, body: "Read.", active: false })];
    const sent = routed({
      [`GET ${TEMPLATES}`]: () => templates(items),
      [`POST ${TEMPLATES}/lease/2/activate`]: { status: 200, body: agreement({ version: 2, body: "Read." }) },
      [`POST ${TEMPLATES}/lease/3/activate`]: { status: 200, body: agreement({ version: 3, body: "Not read." }) },
    });
    const { queryClient } = open("/admin/licensing/agreements/lease");
    await userEvent.click(await screen.findByRole("button", { name: "Put version 2 in use" }));
    const asked = await screen.findByRole("dialog", { name: "Put version 2 in use?" });
    items = [agreement({ version: 3, body: "Not read.", active: false }), ...items];
    await act(() => queryClient.invalidateQueries({ queryKey: ["get", TEMPLATES] }));
    expect(await screen.findByDisplayValue("Not read.")).toBeInTheDocument();
    expect(asked).toHaveAccessibleName("Put version 2 in use?");
    await userEvent.click(within(asked).getByRole("button", { name: "Put it in use" }));
    expect(await screen.findByText("Version 2 is in use.")).toBeInTheDocument();
    expect(calls(sent, "POST", `${TEMPLATES}/lease/2/activate`)).toHaveLength(1);
    expect(calls(sent, "POST", `${TEMPLATES}/lease/3/activate`)).toHaveLength(0);
  });

  it("keeps an agreement out of use while a lawyer has words to write, then puts it in use when asked", async () => {
    let items = [agreement({ body: SKELETON, active: false, unfinished: true })];
    const sent = routed({
      [`GET ${TEMPLATES}`]: () => templates(items),
      [`PUT ${TEMPLATES}/lease`]: () => {
        items = [agreement({ version: 2, body: "All written.", active: false })];
        return { status: 200, body: items[0] };
      },
      [`POST ${TEMPLATES}/lease/2/activate`]: () => {
        items = [agreement({ version: 2, body: "All written." })];
        return { status: 200, body: items[0] };
      },
    });
    open("/admin/licensing/agreements/lease");
    expect(await screen.findByText("the governing law.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Put version 1 in use" })).toBeDisabled();
    expect(screen.getByText("{{ licensee_name }}")).toBeInTheDocument();
    const words = screen.getByRole("textbox", { name: "The agreement's words" });
    await userEvent.clear(words);
    await userEvent.type(words, "All written.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const use = await screen.findByRole("button", { name: "Put version 2 in use" });
    expect(await json(calls(sent, "PUT", `${TEMPLATES}/lease`)[0])).toEqual({ version: 1, body: "All written." });
    await waitFor(() => {
      expect(use).toBeEnabled();
    });
    await userEvent.click(use);
    expect(calls(sent, "POST", `${TEMPLATES}/lease/2/activate`)).toHaveLength(0);
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Put version 2 in use?" })).getByRole("button", { name: "Put it in use" }));
    expect(await screen.findByText("Version 2 in use")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Put version/ })).not.toBeInTheDocument();
  });

  it("adds one and moves to its own address", async () => {
    let items = [agreement()];
    const sent = routed({
      [`GET ${TEMPLATES}`]: () => templates(items),
      [`PUT ${TEMPLATES}/film-use`]: () => {
        const made = agreement({ key: "film-use", active: false, body: "Words." });
        items = [...items, made];
        return { status: 200, body: made };
      },
    });
    const { router } = open("/admin/licensing/agreements/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "The agreement's words" }), "Words.");
    const name = screen.getByRole("textbox", { name: "Name" });
    await userEvent.type(name, "Lease");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("There's an agreement with that name already. Pick another.")).toBeInTheDocument();
    await userEvent.clear(name);
    await userEvent.type(name, "Film use");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/agreements/film-use");
    });
    expect(await json(calls(sent, "PUT", `${TEMPLATES}/film-use`)[0])).toEqual({ version: 0, body: "Words." });
    expect(await screen.findByRole("button", { name: "Put version 1 in use" })).toBeInTheDocument();
  });

  /** A new agreement written, its Save pressed and not yet answered. */
  async function madeMeanwhile() {
    let items = [agreement()];
    const saving = held({ status: 200, body: agreement({ key: "film-use", active: false, body: "Words." }) });
    const sent = routed({
      [`GET ${TEMPLATES}`]: () => templates(items),
      [`PUT ${TEMPLATES}/film-use`]: async () => {
        const answer = await saving.when();
        items = [...items, agreement({ key: "film-use", active: false, body: "Words." })];
        return answer;
      },
    });
    const { router } = open("/admin/licensing/agreements/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Film use");
    await userEvent.type(screen.getByRole("textbox", { name: "The agreement's words" }), "Words.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const leave = async (then: string) => {
      await userEvent.click(screen.getByRole("link", { name: "All agreements" }));
      await userEvent.click(within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" })).getByRole("button", { name: then }));
    };
    return { saving, sent, router, leave };
  }

  it("saves once when a leave is saved while the first save is on its way", async () => {
    const { saving, sent, router, leave } = await madeMeanwhile();
    await leave("Save and leave");
    act(() => {
      saving.go();
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/agreements");
    });
    expect(calls(sent, "PUT", `${TEMPLATES}/film-use`)).toHaveLength(1);
  });

  it("stays where the person went when a save they left behind is answered", async () => {
    const { saving, router, leave } = await madeMeanwhile();
    await leave("Leave without saving");
    expect(await screen.findByRole("heading", { name: "Agreements", level: 1 })).toBeInTheDocument();
    act(() => {
      saving.go();
    });
    expect(await screen.findByText("Saved as the next version.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/agreements");
  });

  it("holds a new agreement's name still while it's being made", async () => {
    const { saving, router } = await madeMeanwhile();
    expect(screen.getByRole("textbox", { name: "Name" })).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: "The agreement's words" }), " More.");
    act(() => {
      saving.go();
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/licensing/agreements/film-use");
    });
    // Its words may be typed on: they're the next version's.
    expect(screen.getByRole("textbox", { name: "The agreement's words" })).toHaveValue("Words. More.");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("keeps what's typed since when the list can't be read again after a new one is made", async () => {
    let made = false;
    const saving = held({ status: 200, body: agreement({ key: "film-use", active: false, body: "Words." }) });
    routed({
      [`GET ${TEMPLATES}`]: () => (made ? problem(503, "kernel.unavailable", "The site is busy.") : templates()),
      [`PUT ${TEMPLATES}/film-use`]: async () => {
        const answer = await saving.when();
        made = true;
        return answer;
      },
    });
    const { router } = open("/admin/licensing/agreements/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Film use");
    const words = screen.getByRole("textbox", { name: "The agreement's words" });
    await userEvent.type(words, "Words.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await userEvent.type(words, " More.");
    act(() => {
      saving.go();
    });
    // Said only once the page is drawn at its own address, from the list.
    expect(await screen.findByText("Not in use", undefined, { timeout: 10_000 })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/licensing/agreements/film-use");
    expect(screen.getByRole("textbox", { name: "The agreement's words" })).toHaveValue("Words. More.");
  }, 20_000);

  it("offers to put the newest in use again when someone went back to an older one", async () => {
    let back = false;
    routed({ [`GET ${TEMPLATES}`]: () => templates([agreement({ active: back }), agreement({ version: 2, active: !back })]) });
    const { queryClient } = open("/admin/licensing/agreements/lease");
    expect(await screen.findByText("Version 2 in use")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Put version 2 in use" })).not.toBeInTheDocument();
    back = true;
    await act(() => queryClient.invalidateQueries({ queryKey: ["get", TEMPLATES] }));
    expect(await screen.findByText("Version 1 in use")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Put version 2 in use" })).toBeEnabled();
  });

  it("keeps yours beside someone else's version until you choose", async () => {
    let saves = 0;
    const theirs = agreement({ version: 2, active: false, body: "Theirs." });
    const sent = routed({
      [`GET ${TEMPLATES}`]: () => templates(saves > 0 ? [agreement(), theirs] : [agreement()]),
      [`PUT ${TEMPLATES}/lease`]: () => ((saves += 1) === 1 ? problem(409, "licensing.changed", "Someone saved this agreement.") : { status: 200, body: agreement({ version: 3, active: false, body: "Mine." }) }),
    });
    open("/admin/licensing/agreements/lease");
    const words = await screen.findByRole("textbox", { name: "The agreement's words" });
    await userEvent.clear(words);
    await userEvent.type(words, "Mine.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Someone saved version 2 since you opened this")).toBeInTheDocument();
    expect(words).toHaveValue("Mine.");
    await userEvent.click(screen.getByRole("button", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toBe(2);
    });
    expect(await json(calls(sent, "PUT", `${TEMPLATES}/lease`)[1])).toEqual({ version: 2, body: "Mine." });
  });

  it("marks what the server refuses, and says so when there's no such agreement", async () => {
    routed({
      [`GET ${TEMPLATES}`]: templates(),
      [`PUT ${TEMPLATES}/lease`]: problem(422, "licensing.bad_template", "There's no field called buyer.", { errors: { body: ["There's no field called buyer."] } }),
    });
    const first = open("/admin/licensing/agreements/lease");
    await userEvent.type(await screen.findByRole("textbox", { name: "The agreement's words" }), " more");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "The agreement's words" })).toHaveAccessibleDescription(/There's no field called buyer\./);
    });
    first.unmount();
    open("/admin/licensing/agreements/nothing");
    expect(await screen.findByText("There's no such agreement")).toBeInTheDocument();
  });
});

// --- licenses sold -----------------------------------------------------------------------------

describe("Licenses sold", () => {
  const list = { status: 200, body: { items: [license()], next_cursor: null } };

  it("opens one beside the list, and leaves for a file by its signed link", async () => {
    const go = vi.spyOn(browser, "go").mockImplementation(() => undefined);
    routed({
      [`GET ${LICENSES}`]: list,
      [`GET ${LICENSES}/${L}`]: { status: 200, body: license() },
      [`POST /api/licensing/licenses/${L}/files/wav/link`]: { status: 200, body: { url: "https://bucket.test/wav?signed", expires_at: "2026-12-29T00:00:00+00:00" } },
    });
    const { router } = open("/admin/licensing/licenses?q=night");
    await userEvent.click(await screen.findByRole("button", { name: "Night Drive, Basic" }));
    expect(router.state.location.pathname + router.state.location.search).toBe(`/admin/licensing/licenses/${L}?q=night`);
    const panel = await screen.findByRole("region", { name: "Night Drive, Basic" });
    for (const words of ["Ada Lovelace", "ada@example.test", "$49.99", "LIC-ABCD-EFGH-JKLM-NPQR"]) expect(within(panel).getByText(words)).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole("button", { name: "Download the WAV" }));
    await waitFor(() => {
      expect(go).toHaveBeenCalledWith("https://bucket.test/wav?signed");
    });
  });

  it("refunds, ends and resends only when asked, saying what each does", async () => {
    let now = license();
    const sent = routed({
      [`GET ${LICENSES}`]: () => ({ status: 200, body: { items: [now], next_cursor: null } }),
      [`GET ${LICENSES}/${L}`]: () => ({ status: 200, body: now }),
      [`POST ${LICENSES}/${L}/resend`]: { status: 200, body: { sent: true } },
      [`POST ${LICENSES}/${L}/refund`]: { status: 200, body: { started: true } },
      [`POST ${LICENSES}/${L}/revoke`]: () => {
        now = license({ status: "revoked", files: [], revoked_at: "2026-12-29T12:00:00+00:00" });
        return { status: 200, body: now };
      },
    });
    open(`/admin/licensing/licenses/${L}`);
    await userEvent.click(await screen.findByRole("button", { name: "Resend its link" }));
    expect(await screen.findByText("Its link is on its way again. The old one has stopped working.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Refund" }));
    expect(calls(sent, "POST", `${LICENSES}/${L}/refund`)).toHaveLength(0);
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Refund this license?" })).getByRole("button", { name: "Refund $49.99" }));
    expect(await screen.findByText("The refund is on its way. The license ends once Stripe confirms it.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "End license" }));
    const dialog = await screen.findByRole("dialog", { name: "End this license?" });
    expect(within(dialog).getByText(/their money isn't sent back/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "End license" }));
    expect(await screen.findByText(/It opens nothing now/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Refund" })).not.toBeInTheDocument();
  });

  it("says a refund didn't go through, and leaves it to be asked again", async () => {
    routed({
      [`GET ${LICENSES}`]: list,
      [`GET ${LICENSES}/${L}`]: { status: 200, body: license() },
      [`POST ${LICENSES}/${L}/refund`]: problem(502, "licensing.refund_failed", "Stripe couldn't send the money back. Try again, or refund it in Stripe."),
    });
    open(`/admin/licensing/licenses/${L}`);
    await userEvent.click(await screen.findByRole("button", { name: "Refund" }));
    await userEvent.click(within(await screen.findByRole("dialog", { name: "Refund this license?" })).getByRole("button", { name: "Refund $49.99" }));
    expect(await screen.findByText(/Stripe couldn't send the money back/)).toBeInTheDocument();
    expect(screen.queryByText(/The refund is on its way/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refund" })).toBeEnabled();
  });

  it("sends and refunds nothing while the buyer's bank has the payment, and says so", async () => {
    const held_at = "2026-12-29T12:00:00+00:00";
    routed({ [`GET ${LICENSES}`]: { status: 200, body: { items: [license({ held_at })], next_cursor: null } }, [`GET ${LICENSES}/${L}`]: { status: 200, body: license({ held_at }) } });
    open(`/admin/licensing/licenses/${L}`);
    const panel = await screen.findByRole("region", { name: "Night Drive, Basic" });
    expect(within(panel).getByText("On hold")).toBeInTheDocument();
    expect(within(panel).getByText(/The buyer’s bank took this payment back/)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /Refund|Resend/ })).not.toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "End license" })).toBeInTheDocument();
    // Staff may still open what was sold: the bank may ask to see it.
    expect(within(panel).getByRole("button", { name: "Download the WAV" })).toBeInTheDocument();
  });

  it("says a chargeback was lost, and how to sell an exclusive's beat again", async () => {
    const lost = { held_at: "2026-12-29T12:00:00+00:00", lost: true };
    for (const exclusive of [false, true]) {
      const shown = license({ ...lost, exclusive });
      routed({ [`GET ${LICENSES}`]: { status: 200, body: { items: [shown], next_cursor: null } }, [`GET ${LICENSES}/${L}`]: { status: 200, body: shown } });
      const { unmount } = open(`/admin/licensing/licenses/${L}`);
      const panel = await screen.findByRole("region", { name: "Night Drive, Basic" });
      // In the list and in the panel, as Orders says it.
      expect(screen.getAllByText("Chargeback lost")).toHaveLength(2);
      expect(screen.queryByText("On hold")).toBeNull();
      expect(within(panel).getByText(/The buyer’s bank gave them this payment back/)).toBeInTheDocument();
      expect(within(panel).queryByText(/looks into it/)).toBeNull();
      expect(within(panel).queryAllByText(/End the license if you want to sell the beat again/)).toHaveLength(exclusive ? 1 : 0);
      expect(within(panel).queryByRole("button", { name: /Refund|Resend/ })).not.toBeInTheDocument();
      expect(within(panel).getByRole("button", { name: "End license" })).toBeInTheDocument();
      unmount();
    }
  });

  it("offers no action to someone who may only read them", async () => {
    routed({ [`GET ${LICENSES}`]: list, [`GET ${LICENSES}/${L}`]: { status: 200, body: license({ exclusive: true, test: true, artist_name: null }) } });
    open(`/admin/licensing/licenses/${L}`, { ...owner, permissions: ["licensing.license.read"] });
    expect(await screen.findByText("Test mode")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Refund|End license|Resend/ })).not.toBeInTheDocument();
  });
});

// --- requests ----------------------------------------------------------------------------------

describe("Requests", () => {
  it("shows the new ones by chip, reads one, and marks it answered", async () => {
    let now = request();
    const sent = routed({
      [`GET ${REQUESTS}`]: () => ({ status: 200, body: { items: [now], next_cursor: null, waiting: now.status === "new" ? 1 : 0 } }),
      [`GET ${REQUESTS}/${R}`]: () => ({ status: 200, body: now }),
      [`POST ${REQUESTS}/${R}/status`]: () => {
        now = request({ status: "answered" });
        return { status: 200, body: now };
      },
    });
    open("/admin/licensing/requests");
    expect(await screen.findByText(/1 request is waiting for an answer\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New" }));
    await waitFor(() => {
      expect(new URL(calls(sent, "GET", REQUESTS).at(-1)?.url ?? "http://none").search).toBe("?status=new");
    });
    await userEvent.click(await screen.findByRole("button", { name: "Low Tide" }));
    const panel = await screen.findByRole("region", { name: "Low Tide" });
    expect(within(panel).getByText("We'd like it for the end titles.")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Reply by email" })).toHaveAttribute("href", "mailto:grace%40example.test?subject=Your%20request%20for%20Night%20Drive");
    await userEvent.click(within(panel).getByRole("button", { name: "Mark answered" }));
    expect(await screen.findByText("Marked answered.")).toBeInTheDocument();
    expect(await json(calls(sent, "POST", `${REQUESTS}/${R}/status`)[0])).toEqual({ status: "answered" });
    expect(await within(panel).findByRole("button", { name: "Mark new" })).toBeInTheDocument();
  });

  it("keeps an answer over a read that began before it", async () => {
    const old = held({ status: 200, body: request() });
    let reads = 0;
    routed({
      [`GET ${REQUESTS}`]: { status: 200, body: { items: [request()], next_cursor: null, waiting: 1 } },
      [`GET ${REQUESTS}/${R}`]: () => ((reads += 1) === 1 ? { status: 200, body: request() } : old.when()),
      [`POST ${REQUESTS}/${R}/status`]: { status: 200, body: request({ status: "answered" }) },
    });
    const { queryClient } = open(`/admin/licensing/requests/${R}`);
    const panel = await screen.findByRole("region", { name: "Low Tide" });
    void queryClient.refetchQueries({ queryKey: ["get", REQUEST] });
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    await userEvent.click(within(panel).getByRole("button", { name: "Mark answered" }));
    expect(await within(panel).findByRole("button", { name: "Mark new" })).toBeInTheDocument();
    old.go();
    await waitFor(() => {
      expect(queryClient.isFetching()).toBe(0);
    });
    expect(within(panel).getByRole("button", { name: "Mark new" })).toBeInTheDocument();
  });

  it("says why one may be spam, and keeps a deleted beat's name without a link", async () => {
    const held = request({ held: "too_fast", work_id: null, company: "", budget: "", status: "closed" });
    routed({ [`GET ${REQUESTS}`]: { status: 200, body: { items: [held], next_cursor: null, waiting: 0 } }, [`GET ${REQUESTS}/${R}`]: { status: 200, body: held } });
    open(`/admin/licensing/requests/${R}`);
    const panel = await screen.findByRole("region", { name: "Low Tide" });
    expect(within(panel).getByText("It was sent faster than a person types.")).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: "Night Drive" })).not.toBeInTheDocument();
    expect(within(panel).getByText("Not said")).toBeInTheDocument();
  });

  it("writes its words", () => {
    expect([waitingWords(0), waitingWords(2)]).toEqual(["Nobody is waiting for an answer.", "2 requests are waiting for an answer."]);
    expect(heldWords("other")).toBe("Held by the bot check (other)");
    // An address can't add a header of its own to the mail.
    expect(replyTo({ email: "a@b.test?bcc=x@y.test", beat: "A & B" })).toBe("mailto:a%40b.test%3Fbcc%3Dx%40y.test?subject=Your%20request%20for%20A%20%26%20B");
  });
});

// --- the line in Settings ----------------------------------------------------------------------

describe("the credit line in Settings", () => {
  const SETTINGS = "/api/kernel/admin/settings";
  const none = { status: 200, body: { items: [], next_cursor: null, people: {} } };

  it("asks which to keep when someone else saved it meanwhile", async () => {
    let saves = 0;
    const sent = routed({
      [`GET ${SETTINGS}/kernel.site`]: { status: 200, body: { version: 1, values: { description: "", kind: "Organization", logo: "", card_image: "", same_as: [], llms_summary: "", ai_crawlers: "allow" } } },
      [`GET ${SETTINGS}/kernel.auth`]: { status: 200, body: { version: 0, values: { sign_up_mode: "open" } } },
      [`GET ${SETTINGS}/kernel.site/history`]: none,
      [`GET ${SETTINGS}/kernel.auth/history`]: none,
      [`GET ${SETTINGS}/licensing`]: { status: 200, body: { version: 1, values: { credit_line: "" } } },
      [`PUT ${SETTINGS}/licensing`]: () =>
        (saves += 1) === 1
          ? problem(409, "kernel.settings_conflict", "These settings changed since you opened them.", {
              version: 2,
              conflicts: [{ field: "credit_line", yours: "Prod. by me", theirs: "Produced by them" }],
              by: null,
              at: null,
            })
          : { status: 200, body: { version: 3, changed: ["credit_line"], merged: [] } },
    });
    open("/admin/settings", { ...owner, permissions: [...owner.permissions, "kernel.settings.manage", "kernel.module.manage"] });
    await userEvent.type(await screen.findByRole("textbox", { name: "Credit line" }), "Prod. by me");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const field = await screen.findByRole("group", { name: "Credit line" });
    expect(field).toHaveTextContent("Produced by them");
    await userEvent.click(within(field).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: "Save with these choices" }));
    expect(await screen.findByText("The credit line is saved.")).toBeInTheDocument();
    expect(await json(calls(sent, "PUT", `${SETTINGS}/licensing`)[1])).toEqual({ version: 2, changes: { credit_line: "Prod. by me" } });
    expect(screen.queryByRole("button", { name: "Save with these choices" })).not.toBeInTheDocument();
  });
});
