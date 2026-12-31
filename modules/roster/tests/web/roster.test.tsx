/**
 * roster's web (`dev plans/contracts/roster.md` §2, §7): Collective › Members with
 * its notes and its order, a profile's editor for staff and for a member, the work
 * picker, the Collective page with its filter, a member's page with its tabs, and
 * the Settings section. Every answer comes from a fetch that answers by method
 * and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { dragRow, renderApp, testUser } from "@/kernel/testing";

import { initialsOf, type AdminProfile, type Member, type MemberCard } from "../../web/api";
import { body, changed, formOf, problems, slugFor } from "../../web/editing";
import roster from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const LIST = "GET /api/roster/admin/profiles";
const ID = "11111111-1111-4111-8111-111111111111";
const OTHER = "22222222-2222-4222-8222-222222222222";
const ONE = `/api/roster/admin/profiles/${ID}`;
const MEMBER_ID = "71111111-1111-4111-8111-111111111111";
const PHOTO = {
  id: "51111111-1111-4111-8111-111111111111",
  url: "https://files.test/media/j-tone.png",
  srcset: "https://files.test/media/j-tone.png 1200w",
  width: 1200,
  height: 1200,
  alt: "J Tone",
  decorative: false,
};
const DISCIPLINES = {
  items: [
    { id: "31111111-1111-4111-8111-111111111111", slug: "music", label: "Music", position: 0, members: 3 },
    { id: "41111111-1111-4111-8111-111111111111", slug: "poetry", label: "Poetry", position: 1, members: 1 },
  ],
};
const KINDS = { items: [{ type: "blog.post", label: "Posts" }, { type: "discography.release", label: "Albums" }] };

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = {
        "GET /api/roster/admin/disciplines": { status: 200, body: DISCIPLINES },
        "GET /api/roster/admin/kinds": { status: 200, body: KINDS },
        "GET /api/roster/admin/accounts": { status: 200, body: { items: [{ id: MEMBER_ID, name: "J Tone", profile_id: ID }] } },
        "GET /api/roster/page": { status: 200, body: { title: "The collective", lead: "Seven artists, one vibration.", booking_link: "/contact" } },
        "GET /api/roster/disciplines": { status: 200, body: { items: [] } },
        ...answers,
      };
      const found = all[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

/** The pick's answer for posts, and nothing of the other kind. */
const posts =
  (answer: Answer) =>
  (request: Request): Answer =>
    new URL(request.url).searchParams.get("type") === "blog.post" ? answer : { status: 200, body: { items: [], next_cursor: null } };

afterEach(() => {
  vi.unstubAllGlobals();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Someone saved this profile since you opened it. Here is how it reads now.", code, ...extra } };
}

function profile(overrides: Partial<AdminProfile> = {}): AdminProfile {
  return {
    id: ID,
    slug: "j-tone",
    name: "J Tone",
    line: "MC and producer",
    disciplines: [{ slug: "music", label: "Music" }],
    bio: "In my own words.",
    badge: "Solo work",
    photo_id: null,
    picture: null,
    links: [{ url: "https://soundcloud.com/j-tone", service: "SoundCloud" }],
    work: [{ type: "discography.release", id: "61111111-1111-4111-8111-111111111111", title: "Catalyst", line: "Album, 2026", image: null, live: true, gone: false }],
    account: { id: MEMBER_ID, name: "J Tone", may_edit: true },
    shown: true,
    on_ring: true,
    position: 0,
    version: 1,
    updated_at: "2026-11-29T12:00:00+00:00",
    path: "/collective/j-tone",
    ...overrides,
  };
}

function card(overrides: Partial<MemberCard> = {}): MemberCard {
  return { id: ID, slug: "j-tone", name: "J Tone", line: "MC and producer", badge: "Solo work", disciplines: [], photo: null, on_ring: true, path: "/collective/j-tone", ...overrides };
}

const staff = testUser({
  name: "Big Haas",
  roles: ["member", "editor"],
  second_factor: true,
  permissions: ["roster.profile.edit", "roster.profile.manage", "kernel.taxonomy.manage", "media.image.upload"],
});
const member = testUser({
  id: MEMBER_ID,
  name: "J Tone",
  roles: ["member", "artist"],
  second_factor: true,
  permissions: ["roster.profile.edit", "media.image.upload"],
});

async function json(request: Request): Promise<Record<string, unknown>> {
  return (await request.json()) as Record<string, unknown>;
}

describe("the form's rules", () => {
  it("spells a slug as the server does, and initials for a card with no photo", () => {
    expect(slugFor("Lil' Ma")).toBe("lil-ma");
    expect(slugFor("petroTHAdestroyer")).toBe("petrothadestroyer");
    expect(initialsOf("J Tone")).toBe("JT");
    expect(initialsOf("N33kNow")).toBe("N3");
  });

  it("sends only what changed, the work as references and empty links left out", () => {
    const saved = profile();
    const form = { ...formOf(saved), line: "Poet", links: ["https://x.com/jtone", " "], work: [] };
    expect(changed(form, formOf(saved))).toEqual(["line", "links", "work"]);
    expect(body(form, changed(form, formOf(saved)))).toEqual({ line: "Poet", links: ["https://x.com/jtone"], work: [] });
  });

  it("marks a name, an address and a link that won't do", () => {
    const form = { ...formOf(profile()), name: " ", slug: "Not A Slug", links: ["http://soundcloud.com/j"] };
    expect(Object.keys(problems(form)).sort()).toEqual(["links", "name", "slug"]);
  });
});

describe("Collective › Members", () => {
  it("lists the members in order with their notes, and saves a move", async () => {
    const order: unknown[] = [];
    const listed = {
      items: [profile(), profile({ id: OTHER, slug: "moya-brown", name: "Moya Brown", line: "", bio: "", account: null, shown: false })],
      no_photo: 2,
      no_words: 1,
    };
    routed({
      [LIST]: { status: 200, body: listed },
      "PUT /api/roster/admin/order": async (request) => {
        order.push(await json(request));
        return { status: 200, body: { ...listed, items: [...listed.items].reverse() } };
      },
    });
    renderApp({ path: "/admin/roster", modules: [roster], session: staff });

    expect(await screen.findByText("No member has a photo yet")).toBeInTheDocument();
    expect(screen.getByText("1 member has no line or bio")).toBeInTheDocument();
    const rows = within(screen.getByRole("list", { name: "Members, in order" })).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("J Tone");
    expect(rows[0]).toHaveTextContent("Shown");
    expect(rows[1]).toHaveTextContent("No account");
    expect(rows[1]).toHaveTextContent("Hidden");
    expect(screen.getByRole("button", { name: "Move J Tone up" })).toHaveAttribute("aria-disabled", "true");

    await userEvent.click(screen.getByRole("button", { name: "Move Moya Brown up" }));
    expect(await screen.findByText("The new order is saved.")).toBeInTheDocument();
    expect(order).toEqual([{ ids: [OTHER, ID] }]);
    dragRow(screen.getByRole("button", { name: "Move Moya Brown" }), 1, { pointerType: "touch" });
    await waitFor(() => {
      expect(order[1]).toEqual({ ids: [ID, OTHER] });
    });
  });

  it("takes a member holding edit alone straight to their own profile", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: null, no_words: null } },
      [`GET ${ONE}`]: { status: 200, body: profile() },
    });
    renderApp({ path: "/admin/roster", modules: [roster], session: member });
    expect(await screen.findByRole("heading", { level: 1, name: "J Tone" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add a member" })).not.toBeInTheDocument();
  });

  it("tells a member with no profile linked to ask an admin", async () => {
    routed({ [LIST]: { status: 200, body: { items: [], no_photo: null, no_words: null } } });
    renderApp({ path: "/admin/roster", modules: [roster], session: member });
    expect(await screen.findByText("No profile is linked to your account yet. Ask an admin to link one.")).toBeInTheDocument();
  });
});

describe("a profile's editor", () => {
  it("lets staff change everything and saves what changed", async () => {
    const saves: unknown[] = [];
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 1, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile() },
      [`PATCH ${ONE}`]: async (request) => {
        saves.push(await json(request));
        return { status: 200, body: profile({ version: 2, badge: "", on_ring: false }) };
      },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });

    const badge = await screen.findByRole("textbox", { name: "Badge" });
    await userEvent.clear(badge);
    await userEvent.click(screen.getByRole("switch", { name: "Show on the homepage ring" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toEqual([{ version: 1, badge: "", on_ring: false }]);
    });
    expect(screen.getByRole("combobox", { name: "Account" })).toBeInTheDocument();
  });

  it("shows a member what only staff change, without letting them change it", async () => {
    const saves: unknown[] = [];
    routed({
      [`GET ${ONE}`]: { status: 200, body: profile() },
      [`PATCH ${ONE}`]: async (request) => {
        saves.push(await json(request));
        return { status: 200, body: profile({ version: 2, disciplines: [{ slug: "music", label: "Music" }, { slug: "poetry", label: "Poetry" }] }) };
      },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: member });

    expect(await screen.findByRole("textbox", { name: "Name" })).toHaveAttribute("readonly");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveAttribute("readonly");
    expect(screen.getByRole("textbox", { name: "Badge" })).toHaveAttribute("readonly");
    expect(screen.queryByRole("switch", { name: "Show on the Collective page" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Account" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Poetry" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toEqual([{ version: 1, disciplines: ["music", "poetry"] }]);
    });
  });

  it("asks which to keep when someone else saved the same field first", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile() },
      [`PATCH ${ONE}`]: problem(409, "roster.changed", { profile: profile({ version: 2, line: "Theirs" }) }),
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    const line = await screen.findByRole("textbox", { name: "What they do" });
    await userEvent.clear(line);
    await userEvent.type(line, "Mine");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Theirs")).toBeInTheDocument();
  });

  it("adds work through the picker and moves and removes it", async () => {
    const saves: unknown[] = [];
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile() },
      "GET /api/roster/admin/pick": posts({ status: 200, body: { items: [{ type: "blog.post", id: "81111111-1111-4111-8111-111111111111", title: "Unknown road", line: "A post", image: null, live: true, gone: false }], next_cursor: null } }),
      [`PATCH ${ONE}`]: async (request) => {
        const sent = await json(request);
        saves.push(sent);
        const kept = (sent.work as { type: string; id: string }[]).map((each) => ({ ...each, title: each.type === "blog.post" ? "Unknown road" : "Catalyst", line: "", image: null, live: true, gone: false }));
        return { status: 200, body: profile({ version: saves.length + 1, work: kept }) };
      },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    const work = await screen.findByRole("list", { name: "On this page" });
    expect(within(work).getByText("Catalyst")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await userEvent.click(await screen.findByRole("button", { name: "Add Unknown road" }));
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Move Unknown road up" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves).toEqual([
        {
          version: 1,
          work: [
            { type: "blog.post", id: "81111111-1111-4111-8111-111111111111" },
            { type: "discography.release", id: "61111111-1111-4111-8111-111111111111" },
          ],
        },
      ]);
    });
    // And Remove takes one off what the next save sends (cubic on #177).
    await userEvent.click(screen.getByRole("button", { name: "Remove Catalyst" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(saves[1]).toEqual({ version: 2, work: [{ type: "blog.post", id: "81111111-1111-4111-8111-111111111111" }] });
    });
  });
});

describe("versions and the trash (hook 15, decision 0134)", () => {
  const VERSION = "91111111-1111-4111-8111-111111111111";
  const older = { id: VERSION, number: 1, at: "2026-11-21T12:00:00+00:00", by: "Pat", too_big: false, now: false };

  it("reads the profile again once a member's own version is back, the changes not saved gone", async () => {
    let back = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: profile(back ? { bio: "Before.", version: 4 } : { version: 3 }) }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "92222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: true, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: {
        status: 200,
        body: { ...older, live: true, changes: [{ key: "bio", label: "Bio", then: "Before.", now: "In my own words." }] },
      },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["the badge"] } };
      },
      [`PATCH ${ONE}`]: { status: 200, body: profile({ bio: "After.", version: 5 }) },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: member });
    await userEvent.type(await screen.findByRole("textbox", { name: "What they do" }), " and poet");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without the badge\.$/)).toBeInTheDocument();
    const bio = screen.getByRole("textbox", { name: "Bio" });
    await waitFor(() => {
      expect(bio).toHaveValue("Before.");
    });
    expect(screen.getByRole("textbox", { name: "What they do" })).toHaveValue("MC and producer");

    await userEvent.clear(bio);
    await userEvent.type(bio, "After.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 4, bio: "After." });
  });

  it.each([
    [true, "Their page goes from the site at once. The profile goes to Trash for 30 days, and can be brought back from there."],
    [false, "The profile goes to Trash for 30 days, and can be brought back from there."],
  ])("says a delete goes to Trash, and has Undo after it (shown: %s)", async (shown, words) => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile({ shown, path: shown ? "/collective/j-tone" : null }) },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    await userEvent.click(await screen.findByRole("button", { name: "Delete this profile" }));
    const asked = screen.getByRole("dialog", { name: "Delete J Tone?" });
    expect(within(asked).getByText(words)).toBeInTheDocument();
    await userEvent.click(within(asked).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("“J Tone” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(sent.some((each) => each.method === "DELETE")).toBe(true);
    expect(router.state.location.pathname).toBe("/admin/roster");
  });
});

describe("the work picker", () => {
  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    const thing = (id: string, title: string) => ({ type: "blog.post", id, title, line: "", image: null, live: true, gone: false });
    let up = false;
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile({ work: [] }) },
      "GET /api/roster/admin/pick": (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [thing("81111111-1111-4111-8111-111111111111", "Newer post")], next_cursor: "page-2" } } : up ? { status: 200, body: { items: [thing("82222222-2222-4222-8222-222222222222", "Older post")], next_cursor: null } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    await userEvent.click(await screen.findByRole("button", { name: "Add" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Add to this page" }));
    await userEvent.click(dialog.getByRole("button", { name: "Posts" }));

    await userEvent.click(await dialog.findByRole("button", { name: "Load more" }));
    expect(await dialog.findByText("The next ones couldn't be loaded.")).toBeInTheDocument();
    expect(dialog.getByText("Newer post")).toBeInTheDocument();
    expect(dialog.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(dialog.getByRole("button", { name: "Try again" }));
    expect(await dialog.findByText("Older post")).toBeInTheDocument();
    expect(dialog.getByText("Newer post")).toBeInTheDocument();
    expect(dialog.queryByText("The next ones couldn't be loaded.")).toBeNull();
  });

  it("follows its cursor with Load more (Codex on #177)", async () => {
    const thing = (id: string, title: string) => ({ type: "blog.post", id, title, line: "", image: null, live: true, gone: false });
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile({ work: [] }) },
      "GET /api/roster/admin/pick": (request) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        return cursor === "page-2"
          ? { status: 200, body: { items: [thing("82222222-2222-4222-8222-222222222222", "Older post")], next_cursor: null } }
          : { status: 200, body: { items: [thing("81111111-1111-4111-8111-111111111111", "Newer post")], next_cursor: "page-2" } };
      },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    await userEvent.click(await screen.findByRole("button", { name: "Add" }));
    const dialog = await screen.findByRole("dialog", { name: "Add to this page" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Posts" }));
    expect(await within(dialog).findByText("Newer post")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Load more" }));
    expect(await within(dialog).findByText("Older post")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });
});

describe("a read that fails", () => {
  it("says the disciplines didn't load on a profile, with Try again (cubic on #177)", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: profile() },
      "GET /api/roster/admin/disciplines": { status: 500, body: { type: "about:blank", title: "Broken", status: 500, detail: "Broken.", code: "kernel.internal" } },
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: member });
    expect(await screen.findByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});

describe("the work picker at the page's limit", () => {
  it("stops adding at 48 while it stays open (CodeRabbit on #177)", async () => {
    const at = (n: number) => `9${String(n).padStart(7, "0")}-1111-4111-8111-111111111111`;
    const held = Array.from({ length: 47 }, (_, n) => ({ type: "blog.post", id: at(n), title: `Post ${String(n)}`, line: "", image: null, live: true, gone: false }));
    const offered = [0, 1].map((n) => ({ type: "blog.post", id: at(100 + n), title: `New ${String(n)}`, line: "", image: null, live: true, gone: false }));
    routed({
      [LIST]: { status: 200, body: { items: [profile()], no_photo: 0, no_words: 0 } },
      [`GET ${ONE}`]: { status: 200, body: profile({ work: held }) },
      "GET /api/roster/admin/pick": posts({ status: 200, body: { items: offered, next_cursor: null } }),
    });
    renderApp({ path: `/admin/roster/${ID}`, modules: [roster], session: staff });
    await userEvent.click(await screen.findByRole("button", { name: "Add" }));
    const dialog = await screen.findByRole("dialog", { name: "Add to this page" });
    await userEvent.click(await within(dialog).findByRole("button", { name: "Add New 0" }));
    // The 48th is in: the next can't be added, and the picker says why.
    expect(within(dialog).getByRole("button", { name: "Add New 1" })).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add New 1" }));
    expect(within(dialog).getByText("The page holds 48: remove something to add more.")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(within(screen.getByRole("list", { name: "On this page" })).getAllByRole("listitem")).toHaveLength(48);
  });
});

describe("the Collective page", () => {
  it("shows the members and a filter that is an address", async () => {
    const sent = routed({
      "GET /api/roster/profiles": { status: 200, body: { items: [card({ photo: PHOTO }), card({ id: OTHER, slug: "moya-brown", path: "/collective/moya-brown", name: "Moya Brown", badge: "", line: "" })] } },
      "GET /api/roster/disciplines": { status: 200, body: { items: [{ slug: "poetry", label: "Poetry" }] } },
    });
    renderApp({ path: "/collective", modules: [roster] });
    expect(await screen.findByRole("heading", { level: 1, name: "The collective" })).toBeInTheDocument();
    expect(screen.getByText("Seven artists, one vibration.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /J Tone/ })).toHaveAttribute("href", "/collective/j-tone");
    expect(screen.getByRole("link", { name: "Poetry" })).toHaveAttribute("href", "/collective?discipline=poetry");
    expect(screen.getByRole("link", { name: "All" })).toHaveAttribute("aria-current", "page");
    // Following the filter asks for that discipline's members (cubic on #177).
    await userEvent.click(screen.getByRole("link", { name: "Poetry" }));
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("discipline") === "poetry")).toBe(true);
    });
    expect(await screen.findByRole("link", { name: "Poetry" })).toHaveAttribute("aria-current", "page");
    // A photo when there is one, decoration inside a link its words name; initials, hidden, when there isn't.
    expect(screen.getByRole("link", { name: /J Tone/ }).querySelector("img")).toHaveAttribute("alt", "");
    expect(screen.getByText("MB")).toHaveAttribute("aria-hidden", "true");
  });

  it("says when nobody is shown yet", async () => {
    routed({ "GET /api/roster/profiles": { status: 200, body: { items: [] } } });
    renderApp({ path: "/collective", modules: [roster] });
    expect(await screen.findByText("Nothing here yet.")).toBeInTheDocument();
  });
});

describe("a member's page", () => {
  const page: Member = {
    ...card(),
    bio: "In my own words.\n\nA second thought.",
    links: [{ url: "https://soundcloud.com/j-tone", service: "SoundCloud" }],
    tabs: [
      { label: "Music", items: [{ type: "discography.release", id: "61111111-1111-4111-8111-111111111111", title: "Catalyst", line: "Album, 2026", image: null, path: "/music/catalyst" }] },
      { label: "Posts", items: [{ type: "blog.post", id: "81111111-1111-4111-8111-111111111111", title: "Unknown road", line: "", image: null, path: "/blog/unknown-road" }] },
    ],
  };

  it("draws the member, Book, their links, their work in tabs and the others", async () => {
    routed({
      "GET /api/roster/profiles/j-tone": { status: 200, body: page },
      "GET /api/roster/profiles": { status: 200, body: { items: [card(), card({ id: OTHER, slug: "moya-brown", path: "/collective/moya-brown", name: "Moya Brown" })] } },
    });
    renderApp({ path: "/collective/j-tone", modules: [roster] });
    expect(await screen.findByRole("heading", { level: 1, name: "J Tone" })).toBeInTheDocument();
    expect(screen.getByText("A second thought.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Book J Tone" })).toHaveAttribute("href", "/contact");
    expect(screen.getByRole("link", { name: "SoundCloud" })).toHaveAttribute("href", "https://soundcloud.com/j-tone");
    const tabs = screen.getByRole("tablist", { name: "J Tone's work" });
    expect(within(tabs).getAllByRole("tab").map((each) => each.textContent)).toEqual(["Music", "Posts"]);
    expect(screen.getByRole("link", { name: /Catalyst/ })).toHaveAttribute("href", "/music/catalyst");
    await userEvent.click(within(tabs).getByRole("tab", { name: "Music" }));
    await userEvent.keyboard("{ArrowRight}");
    expect(within(tabs).getByRole("tab", { name: "Posts" })).toHaveAttribute("aria-selected", "true");
    const also = screen.getByRole("region", { name: "Also in the collective" });
    expect(within(also).getByRole("link", { name: /Moya Brown/ })).toHaveAttribute("href", "/collective/moya-brown");
    expect(within(also).queryByRole("link", { name: /J Tone/ })).not.toBeInTheDocument();
  });

  it("hides Book without a booking link, and moves on from an old address", async () => {
    routed({
      "GET /api/roster/page": { status: 200, body: { title: "Members", lead: "", booking_link: "" } },
      "GET /api/roster/profiles/jtone": { status: 200, body: { moved_to: "/collective/j-tone" } },
      "GET /api/roster/profiles/j-tone": { status: 200, body: { ...page, tabs: [] } },
      "GET /api/roster/profiles": { status: 200, body: { items: [card()] } },
    });
    renderApp({ path: "/collective/jtone", modules: [roster] });
    expect(await screen.findByRole("heading", { level: 1, name: "J Tone" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Book J Tone" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
  });

  it("is not found for a hidden member", async () => {
    routed({
      "GET /api/roster/profiles/hidden": problem(404, "roster.profile_not_found"),
      "GET /api/roster/profiles": { status: 200, body: { items: [] } },
    });
    renderApp({ path: "/collective/hidden", modules: [roster] });
    expect(await screen.findByRole("heading", { level: 1, name: /not found|isn't here|no page/i })).toBeInTheDocument();
  });
});

describe("the Settings section", () => {
  it("is the module's own section of Settings", () => {
    const sections = roster.slots?.["admin.settings.section"] ?? [];
    expect(sections.map((each) => ("title" in each ? each.title : ""))).toEqual(["Collective"]);
  });

  it("asks which to keep when someone else saved first, the tabs by their kinds' names, and saves the choice", async () => {
    const reader = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["kernel.settings.manage"] });
    const form = (version: number, values: Record<string, unknown>): Answer => ({ status: 200, body: { version, values } });
    const empty = { status: 200, body: { items: [], next_cursor: null, people: {} } };
    const sent = routed({
      "GET /api/kernel/admin/settings/kernel.site": form(1, { description: "", kind: "Organization", logo: "", card_image: "", same_as: [], llms_summary: "", ai_crawlers: "allow" }),
      "GET /api/kernel/admin/settings/kernel.auth": form(0, { sign_up_mode: "closed" }),
      "GET /api/kernel/admin/settings/kernel.site/history": empty,
      "GET /api/kernel/admin/settings/kernel.auth/history": empty,
      "GET /api/kernel/admin/settings/roster": form(2, { title: "Members", lead: "", booking_link: "", tab_names: {} }),
      "PUT /api/kernel/admin/settings/roster": problem(409, "kernel.settings_conflict", {
        version: 3,
        at: null,
        conflicts: [{ field: "tab_names", yours: { "blog.post": "Writing" }, theirs: { "blog.post": "Words", "discography.release": "Music" } }],
      }),
    });
    renderApp({ path: "/admin/settings", modules: [roster], session: reader });
    await userEvent.type(await screen.findByRole("textbox", { name: "Posts" }), "Writing");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    const asked = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    const field = within(asked).getByRole("group", { name: "Tabs on a member\u2019s page" });
    expect(within(field).getAllByRole("listitem").map((each) => each.textContent)).toEqual(["Posts: Words", "Albums: Music", "Posts: Writing"]);
    await userEvent.click(within(field).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(asked).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(sent.filter((request) => request.method === "PUT")).toHaveLength(2);
    });
    expect(await json(sent.filter((request) => request.method === "PUT")[1] as Request)).toEqual({ version: 3, changes: { tab_names: { "blog.post": "Writing" } } });
  });
});
