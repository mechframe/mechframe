/**
 * download-codes' web half (`dev plans/contracts/download-codes.md` §2 and §6): the page a code
 * is typed on, what this browser keeps of it, and the admin's codes made, changed, got, looked
 * up and stopped. Every answer comes from a fetch that answers by method and address.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderApp, testUser } from "@/kernel/testing";

import { browser } from "../../../downloads/web/api";
import { BATCHES, FILES, FIND, LINK, MANAGE, MORE, OPEN, PAGE, type BatchView, type FoundCode, type Opened } from "../../web/api";
import { pictureOf } from "../../web/components/GetDialog";
import { becameOf } from "../../web/components/LookUp";
import codes from "../../web/module.web";

type Sent = { method: string; path: string; body: Record<string, unknown> };
type Answer = { status: number; body?: unknown };

const CODE = "K7TM-2XWP-9BHQ";
const SONG = "0190a000-0000-7000-8000-0000000000a1";
const ART = "0190a000-0000-7000-8000-0000000000a2";
const opened = (more: Partial<Opened> = {}): Opened => ({
  code: CODE,
  name: "Night Drive, the CD",
  note: "Thanks for coming out.",
  files: [
    { file_id: SONG, title: "Night Drive (WAV)", kind: "audio", bytes: 48 * 1024 ** 2, uses: 0, uses_left: 5, revoked: false },
    { file_id: ART, title: "Artwork", kind: "document", bytes: 2048, uses: 5, uses_left: 0, revoked: false },
  ],
  key: null,
  in_account: false,
  ...more,
});
const batch = (more: Partial<BatchView> = {}): BatchView => ({
  id: "0190a000-0000-7000-8000-0000000000b1",
  version: 3,
  name: "Night Drive, the CD",
  note: "",
  files: [{ id: SONG, title: "Night Drive (WAV)", line: "Audio, 48 MB" }],
  shared: false,
  uses: 5,
  ends_at: null,
  state: "on",
  count: 100,
  opened: 12,
  code: null,
  link: null,
  prints: true,
  created_at: "2030-01-07T15:00:00+00:00",
  ...more,
});
const SHARED = batch({ id: "0190a000-0000-7000-8000-0000000000b2", name: "Shirts", shared: true, count: 300, opened: 1, code: CODE, link: `https://site.test/code#${CODE}` });
const found = (more: Partial<FoundCode> = {}): FoundCode => ({
  code: CODE,
  batch_id: batch().id,
  name: "Night Drive, the CD",
  shared: false,
  state: "used",
  count: 1,
  opened: 1,
  opened_at: "2030-01-08T15:00:00+00:00",
  files: opened().files,
  ...more,
});
const refused = (status: number, code: string, detail: string, errors?: Record<string, string[]>): Answer => ({
  status,
  body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...(errors ? { errors } : {}) },
});

/** A site that answers with what `answer` says; every request but a page's list is kept in `sent`. */
function site(answer: (sent: Sent) => Answer | undefined, items: BatchView[] = []) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname: path } = new URL(request.url);
      let said: Answer | undefined;
      if (request.method === "GET" && path === BATCHES) said = { status: 200, body: { items, next_cursor: null } };
      else if (path.startsWith("/api/download-codes/")) {
        const text = await request.clone().text();
        const ask = { method: request.method, path, body: (text ? JSON.parse(text) : {}) as Record<string, unknown> };
        sent.push(ask);
        said = answer(ask);
      }
      if (!said) throw new TypeError("Failed to fetch");
      return new Response(said.body === undefined ? null : JSON.stringify(said.body), {
        status: said.status,
        headers: { "content-type": said.status >= 400 ? "application/problem+json" : "application/json" },
      });
    }),
  );
  return sent;
}
const visit = (path = "/code") => renderApp({ path, modules: [codes] });
function admin(items: BatchView[], answer: (sent: Sent) => Answer | undefined = () => undefined) {
  const sent = site(answer, items);
  renderApp({ path: PAGE, modules: [codes], session: testUser({ roles: ["member", "admin"], second_factor: true, permissions: [MANAGE] }) });
  return sent;
}
const press = async (name: string | RegExp) => {
  await userEvent.click(await screen.findByRole("button", { name }));
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the page a code is typed on", () => {
  it("has a scanned code in its box, and opens it with one press", async () => {
    const sent = site(({ path }) => (path === OPEN ? { status: 200, body: opened() } : undefined));
    visit(`/code#${CODE}`);
    expect(await screen.findByLabelText("Your code")).toHaveValue(CODE);
    // Nothing is opened by looking at the page.
    expect(sent).toEqual([]);
    await press("Open it");
    expect(await screen.findByRole("heading", { name: "Night Drive, the CD" })).toHaveFocus();
    expect(sent).toEqual([{ method: "POST", path: OPEN, body: { code: CODE, key: null } }]);
    const files = screen.getByRole("list", { name: "What your code opens" });
    const [song, art] = within(files).getAllByRole("listitem");
    expect(song).toHaveTextContent("Audio, 48 MB5 of 5 downloads left");
    expect(art).toHaveTextContent("No downloads left");
    expect(within(files).getAllByRole("button")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "sign in" })).toHaveAttribute("href", "/sign-in?next=%2Fcode");
  });

  it("downloads a file, and says what's left or why it didn't", async () => {
    const go = vi.spyOn(browser, "go").mockImplementation(() => undefined);
    let answer: Answer = { status: 200, body: { url: "https://files.test/x", expires_at: "2030-01-07T15:05:00+00:00", uses_left: 4 } };
    const sent = site(({ path }) => (path === OPEN ? { status: 200, body: opened() } : path === LINK ? answer : undefined));
    visit(`/code#${CODE}`);
    await press("Open it");
    await press("Download Night Drive (WAV)");
    expect(await screen.findByText("4 of 5 downloads left")).toBeInTheDocument();
    expect(go).toHaveBeenCalledWith("https://files.test/x");
    expect(sent.at(-1)?.body).toEqual({ code: CODE, key: null, file_id: SONG });
    answer = refused(409, "downloads.used_up", "Used up.");
    await press("Download Night Drive (WAV)");
    expect(await screen.findByRole("alert")).toHaveTextContent("Ask whoever gave you the code for more.");
  });

  it("keeps a shared code's key, and opens it by itself after a reload", async () => {
    const sent = site(({ body }) => ({ status: 200, body: opened({ key: body.key ? null : "the-key" }) }));
    const first = visit();
    await userEvent.type(await screen.findByLabelText("Your code"), "k7tm 2xwp 9bhq");
    await press("Open it");
    await screen.findByRole("heading", { name: "Night Drive, the CD" });
    first.unmount();
    visit();
    await screen.findByRole("heading", { name: "Night Drive, the CD" });
    expect(sent.map(({ body }) => body)).toEqual([
      { code: "k7tm 2xwp 9bhq", key: null },
      { code: CODE, key: "the-key" },
    ]);
    // Another code: the box is empty, and the last one is forgotten.
    await press("Use another code");
    expect(screen.getByLabelText("Your code")).toHaveValue("");
    expect(sessionStorage).toHaveLength(0);
  });

  it("says why a code didn't open, by its box", async () => {
    site(() => refused(410, "download-codes.ended", "This code's last day has gone by."));
    visit(`/code#${CODE}`);
    await press("Open it");
    const box = await screen.findByLabelText("Your code");
    await waitFor(() => {
      expect(box).toHaveAccessibleDescription(expect.stringContaining("This code's last day has gone by."));
    });
    expect(box).toHaveFocus();
  });

  it("works where the browser keeps nothing", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("full");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("off");
    });
    site(() => ({ status: 200, body: opened({ key: "the-key", in_account: true }) }));
    visit(`/code#${CODE}`);
    await press("Open it");
    expect(await screen.findByText("They're in your account's Downloads too.")).toBeInTheDocument();
  });
});

describe("the admin page", () => {
  it("lists them, with how many are opened and how they stand", async () => {
    admin([batch({ ends_at: "2031-01-05T18:00:00+00:00" }), batch({ ...SHARED, state: "stopped" })]);
    const row = await screen.findByRole("row", { name: /Night Drive, the CD/ });
    expect(row).toHaveTextContent("12 of 100 codes");
    expect(row).toHaveTextContent("Until January 5, 2031");
    const shirts = screen.getByRole("row", { name: /Shirts/ });
    expect(shirts).toHaveTextContent("1 of 300 people");
    expect(shirts).toHaveTextContent("Stopped");
  });

  it("makes them, from the file picked to the cards", async () => {
    const page = { items: [{ id: SONG, title: "Night Drive (WAV)", line: "Audio, 48 MB", image: null, live: true }], next_cursor: null };
    const sent = admin([], ({ method, path }) => (path === FILES ? { status: 200, body: page } : method === "POST" ? { status: 201, body: batch({ opened: 0 }) } : undefined));
    await press("Make codes");
    await press("Make them");
    expect(screen.getByText("Say what they're for.")).toBeInTheDocument();
    expect(screen.getByText("Add at least one file.")).toBeInTheDocument();
    expect(screen.getByText("A number from 1 to 5,000.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("What they're for"), "Night Drive, the CD");
    await userEvent.type(screen.getByLabelText("How many codes"), "100");
    await press("Add a file");
    const picker = await screen.findByRole("dialog", { name: "Add a file" });
    await userEvent.click(await within(picker).findByRole("button", { name: /Add.*Night Drive/ }));
    await userEvent.click(within(picker).getByRole("button", { name: /Close|Done/ }));
    await press("Make them");
    expect(sent.filter(({ method }) => method === "POST")).toEqual([
      { method: "POST", path: BATCHES, body: { name: "Night Drive, the CD", note: "", files: [SONG], uses: 5, ends_at: null, shared: false, count: 100 } },
    ]);
    const got = await screen.findByRole("dialog", { name: "Get the codes" });
    expect(within(got).getByRole("button", { name: "Get the cards" })).toBeEnabled();
  });

  it("changes them at the version it read, and leaves how many there are alone", async () => {
    const held = batch({ ends_at: "2031-01-05T18:00:00+00:00" });
    let answer: Answer = refused(409, "download-codes.changed", "Someone else changed these codes just now.");
    const sent = admin([held], () => answer);
    await press("Change Night Drive, the CD");
    expect(screen.queryByLabelText("How many codes")).not.toBeInTheDocument();
    // Somebody has opened one, so they can't be deleted.
    expect(screen.queryByRole("button", { name: "Delete them" })).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Downloads each"));
    await userEvent.type(screen.getByLabelText("Downloads each"), "9");
    await press("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent("Someone else changed these codes just now.");
    answer = { status: 200, body: held };
    await press("Save");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    // Its last day wasn't touched, so it's to the minute what it was.
    expect(sent.at(-1)?.body).toEqual({ version: 3, name: held.name, note: "", files: [SONG], uses: 9, ends_at: held.ends_at, count: null });
  });

  it("deletes ones nobody has opened", async () => {
    const sent = admin([batch({ opened: 0 })], () => ({ status: 204 }));
    await press("Change Night Drive, the CD");
    await press("Delete them");
    expect(await screen.findByText("They're deleted.")).toBeInTheDocument();
    expect(sent).toEqual([{ method: "DELETE", path: `${BATCHES}/${batch().id}`, body: {} }]);
  });

  it("stops them, and starts them again", async () => {
    const sent = admin([batch(), batch({ ...SHARED, state: "stopped" })], () => ({ status: 200, body: batch() }));
    await press("Stop Night Drive, the CD");
    expect(await screen.findByText("Stopped. What somebody opened already stays theirs.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Start Shirts" })).toBeEnabled();
    });
    await press("Start Shirts");
    expect(await screen.findByText("They open again.")).toBeInTheDocument();
    expect(sent.map(({ path }) => path)).toEqual([`${BATCHES}/${batch().id}/stop`, `${BATCHES}/${SHARED.id}/start`]);
  });

  it("gives a shared code its QR code, and says when there are too many to print", async () => {
    admin([SHARED, batch({ prints: false, count: 5000 })]);
    await press("Get the codes for Shirts");
    const got = screen.getByRole("dialog", { name: "Get the codes" });
    expect(within(got).getByText(CODE)).toBeInTheDocument();
    const drawn = within(got).getByRole("img", { name: `A QR code for ${CODE}` });
    const saved = pictureOf(drawn as unknown as SVGSVGElement);
    expect(saved).toMatch(/^<svg [^>]*xmlns="http:\/\/www.w3.org\/2000\/svg"[^>]*><rect [^>]*fill="white"/);
    expect(saved).not.toContain("currentColor");
    // One code needs no list.
    expect(within(got).queryByRole("button", { name: "Get the list" })).not.toBeInTheDocument();
    await press("Done");
    await press("Get the codes for Night Drive, the CD");
    expect(screen.queryByRole("button", { name: "Get the cards" })).not.toBeInTheDocument();
    expect(screen.getByText(/For 500 codes or fewer/)).toBeInTheDocument();
  });

  it("saves the cards and the list, and says why when it can't", async () => {
    const saved: { name: string; words: Promise<string> }[] = [];
    let last = new Blob();
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: (content: Blob) => ((last = content), "blob:it"), revokeObjectURL: () => undefined }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      saved.push({ name: this.download, words: last.text() });
    });
    const sent = admin([batch()], ({ path }) =>
      path.endsWith("/list") ? { status: 200, body: { filename: "download-codes.csv", content_type: "text/csv", base64: btoa(`code\n${CODE}`) } } : refused(409, "download-codes.too_many", "That's too many."),
    );
    await press("Get the codes for Night Drive, the CD");
    await press("Get the list");
    await waitFor(() => {
      expect(saved).toHaveLength(1);
    });
    expect([saved[0]?.name, await saved[0]?.words]).toEqual(["download-codes.csv", `code\n${CODE}`]);
    await press("Get the cards");
    expect(await screen.findByRole("alert")).toHaveTextContent("That's too many.");
    expect(sent.map(({ method, path }) => [method, path])).toEqual([
      ["POST", `${BATCHES}/${batch().id}/list`],
      ["POST", `${BATCHES}/${batch().id}/cards`],
    ]);
  });

  it("looks a code up, and allows more", async () => {
    const sent = admin([batch()], ({ path }) => (path === FIND ? { status: 200, body: found() } : path === MORE ? { status: 200, body: found({ files: opened().files.map((each) => ({ ...each, uses_left: 8 })) }) } : undefined));
    await userEvent.type(await screen.findByLabelText("The code"), CODE.toLowerCase());
    await press("Look it up");
    expect(await screen.findByText(/Opened January 8, 2030/)).toBeInTheDocument();
    expect(screen.getByText("Artwork: no downloads left")).toBeInTheDocument();
    await press("Allow more downloads");
    expect(await screen.findByText("Artwork: 8 of 13 downloads left")).toBeInTheDocument();
    expect(sent.map(({ path, body }) => [path, body.code])).toEqual([
      [FIND, CODE.toLowerCase()],
      [MORE, CODE],
    ]);
  });

  it("says what became of any code", () => {
    expect(becameOf(found({ state: "on", opened: 0, opened_at: null, files: [] }))).toBe("Nobody has opened it yet. It works.");
    expect(becameOf(found({ state: "stopped", opened: 0, opened_at: null }))).toBe("Nobody has opened it yet. These codes are stopped, so nobody new can open one.");
    expect(becameOf(found({ shared: true, state: "ended", count: 1000, opened: 1, opened_at: null }))).toBe(
      "One code for everyone: 1 person has opened it, of 1,000. Its last day has gone by, so nobody new can open one.",
    );
  });
});
