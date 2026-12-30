/**
 * episodes' web (`dev plans/contracts/episodes.md` §2, §6): the list, an
 * episode's page with a player that waits for Play whatever was allowed before,
 * the reads another page draws on, and Content › Episodes with its editor. Every
 * answer comes from a fetch that answers by method and path.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderApp, renderWithKernel, testUser } from "@/kernel/testing";

import type { AdminEpisode, LiveEpisode } from "../../web/api";
import { aboutWords, blank, body, changed, created, formOf, linkWords, problems, slugFor } from "../../web/editing";
import episodes from "../../web/module.web";
import { EpisodeCard, dayWords, useEpisodes } from "../../web/public";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const LIST = "GET /api/episodes/admin/episodes";
const PUBLIC = "GET /api/episodes/episodes";
const ABOUT = "GET /api/episodes/admin/about";
const ID = "11111111-1111-4111-8111-111111111111";
const ONE = `/api/episodes/admin/episodes/${ID}`;
const WATCH = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";
const PICTURE = {
  id: "51111111-1111-4111-8111-111111111111",
  url: "https://files.test/media/loaf.png",
  srcset: "https://files.test/media/loaf.png 1200w",
  width: 1200,
  height: 675,
  alt: "A loaf on a board",
  decorative: false,
};
const NOTE = { type: "probe.note", id: "91111111-1111-4111-8111-111111111111", title: "Banana bread", line: "Baked in an hour.", live: true };
const OFF = { status: 200, body: { types: [], items: [], next_cursor: null } };

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = { [ABOUT]: OFF, ...answers };
      const found = all[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Someone saved this episode since you opened it. Here is how it reads now.", code, ...extra } };
}

function live(overrides: Partial<LiveEpisode> = {}): LiveEpisode {
  return {
    id: ID,
    title: "Banana bread, start to finish",
    slug: "banana-bread",
    path: "/episodes/banana-bread",
    date: "2026-12-14",
    summary: "One bowl, one pan.\n\nThe whole thing.",
    video: { url: WATCH, video_id: "dQw4w9WgXcQ" },
    picture: PICTURE,
    about: { type: "probe.note", id: "91111111-1111-4111-8111-111111111111", title: "Banana bread", path: "/probe/notes/banana-bread" },
    ...overrides,
  };
}

function episode(overrides: Partial<AdminEpisode> = {}): AdminEpisode {
  return {
    id: ID,
    title: "Banana bread, start to finish",
    slug: "banana-bread",
    date: "2026-12-14",
    summary: "One bowl, one pan.",
    video: { url: WATCH, video_id: "dQw4w9WgXcQ" },
    image_id: null,
    picture: null,
    about: null,
    status: "draft",
    publish_at: null,
    published_at: null,
    version: 1,
    updated_at: "2026-12-14T12:00:00+00:00",
    path: null,
    ...overrides,
  };
}

const editor = testUser({
  name: "A. Baker",
  roles: ["member", "editor"],
  second_factor: true,
  permissions: ["episodes.episode.manage", "media.image.upload"],
});

async function json(request: Request | undefined): Promise<Record<string, unknown>> {
  if (!request) throw new Error("That request was never sent.");
  return (await request.json()) as Record<string, unknown>;
}

function called(sent: readonly Request[], method: string, path: string): Request | undefined {
  return sent.find((each) => each.method === method && new URL(each.url).pathname === path);
}

describe("the helpers", () => {
  it("says a day in US order, the day it is whatever the visitor's zone", () => {
    expect(dayWords("2026-12-14")).toBe("December 14, 2026");
    expect(dayWords("soon")).toBe("soon");
  });

  it("knows a YouTube link from anything else", () => {
    expect(linkWords("")).toBe("Paste the video's link from YouTube.");
    expect(linkWords("https://youtu.be/dQw4w9WgXcQ?t=30")).toBe("A video on YouTube.");
    expect(linkWords("https://example.com/video")).toBe("That isn't a link to one YouTube video.");
  });

  it("spells an address from a title, and checks a save as the server would", () => {
    expect(slugFor("Don't knead it: a loaf")).toBe("dont-knead-it-a-loaf");
    const empty = blank(new Date("2026-12-14T12:00:00"));
    expect(Object.keys(problems(empty, true)).sort()).toEqual(["title", "video_url"]);
    expect(problems({ ...empty, title: "A loaf", video_url: WATCH }, true)).toEqual({});
    expect(problems({ ...empty, title: "A loaf", video_url: WATCH, slug: "A loaf", date: "" }, true)).toHaveProperty("slug");
    expect(problems({ ...empty, title: "A loaf", video_url: WATCH, date: "" }, true)).toHaveProperty("date");
  });

  it("sends the watch address however the video was linked, and only a typed address", () => {
    const form = { ...blank(new Date("2026-12-14T12:00:00")), title: " A loaf ", video_url: "https://youtu.be/dQw4w9WgXcQ", slug: "a-loaf" };
    expect(created(form, false)).toEqual({ title: "A loaf", video_url: WATCH, date: "2026-12-14", summary: "", about: null, image_id: null });
    expect(created(form, true)).toHaveProperty("slug", "a-loaf");
    expect(body({ ...form, about: { type: NOTE.type, id: NOTE.id, title: NOTE.title, state: "live" } }, ["about"])).toEqual({ about: { type: NOTE.type, id: NOTE.id } });
  });

  it("calls two links to one video the same link", () => {
    const base = formOf(episode());
    expect(changed({ ...base, video_url: "https://youtu.be/dQw4w9WgXcQ" }, base)).toEqual([]);
    expect(changed({ ...base, video_url: "https://youtu.be/9bZkp7q19f0" }, base)).toEqual(["video_url"]);
  });

  it("says why the site doesn't show what an episode is about", () => {
    expect(aboutWords({ title: "Banana bread", state: "live" })).toBe("Banana bread");
    expect(aboutWords({ title: "Banana bread", state: "hidden" })).toBe("Banana bread (not on the site yet)");
    expect(aboutWords({ title: null, state: "gone" })).toBe("Something that's been deleted");
    expect(aboutWords({ title: null, state: "hidden" })).toBe("Something from a feature that's off");
  });
});

describe("the list on the site", () => {
  it("shows each episode as one link to its page, and more when asked", async () => {
    const sent = routed({
      [PUBLIC]: (request) =>
        new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { items: [live({ id: "2", title: "Shortbread", path: "/episodes/shortbread", picture: null })], next_cursor: null } }
          : { status: 200, body: { items: [live()], next_cursor: "more" } },
    });
    renderApp({ path: "/episodes", modules: [episodes] });

    const list = await screen.findByRole("list", { name: "Episodes" });
    expect(within(list).getByRole("link", { name: "Banana bread, start to finish December 14, 2026" })).toHaveAttribute("href", "/episodes/banana-bread");
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await within(list).findByRole("link", { name: "Shortbread December 14, 2026" })).toHaveAttribute("href", "/episodes/shortbread");
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(sent.some((each) => new URL(each.url).searchParams.get("cursor") === "more")).toBe(true);
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    routed({
      [PUBLIC]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [live()], next_cursor: "more" } } : up ? { status: 200, body: { items: [live({ id: "2", title: "Shortbread", path: "/episodes/shortbread" })], next_cursor: null } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: "/episodes", modules: [episodes] });

    await userEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByText("The next episodes couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Banana bread/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: /^Shortbread/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Banana bread/ })).toBeInTheDocument();
    expect(screen.queryByText("The next episodes couldn't be loaded.")).toBeNull();
  });

  it("says when there's nothing yet, and when the site can't say", async () => {
    routed({ [PUBLIC]: { status: 200, body: { items: [], next_cursor: null } } });
    const first = renderApp({ path: "/episodes", modules: [episodes] });
    expect(await screen.findByText("Nothing here yet.")).toBeInTheDocument();
    first.unmount();

    routed({ [PUBLIC]: problem(400, "kernel.refused") });
    renderApp({ path: "/episodes", modules: [episodes] });
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("lists one thing's episodes for a page of its own, and asks nothing before it knows the thing", async () => {
    const sent = routed({ [PUBLIC]: { status: 200, body: { items: [live()], next_cursor: null } } });
    function About({ id }: { id: string }) {
      const pages = useEpisodes({ about: { type: "probe.note", id }, limit: 3 });
      return <>{pages.data?.pages.flatMap((page) => page.items).map((each) => <EpisodeCard key={each.id} episode={each} level={3} />)}</>;
    }
    const first = renderWithKernel(<About id="" />);
    await new Promise((done) => setTimeout(done, 20));
    expect(sent).toHaveLength(0);
    first.unmount();

    renderWithKernel(<About id={NOTE.id} />);
    expect(await screen.findByRole("heading", { level: 3, name: "Banana bread, start to finish" })).toBeInTheDocument();
    expect(Object.fromEntries(new URL(sent[0]?.url ?? "").searchParams)).toEqual({ about_type: "probe.note", about_id: NOTE.id, limit: "3" });
  });
});

describe("an episode's page", () => {
  it("shows its day, summary and what it's about, with nothing of YouTube's until Play", async () => {
    // A site that asks no consent, where embeds' player elsewhere would load at once.
    routed({ "GET /api/episodes/episodes/banana-bread": { status: 200, body: live() } });
    renderApp({ path: "/episodes/banana-bread", modules: [episodes], site: { consent: { mode: "off", categories: [] } } });

    expect(await screen.findByRole("heading", { level: 1, name: "Banana bread, start to finish" })).toBeInTheDocument();
    expect(screen.getByText("December 14, 2026")).toHaveAttribute("datetime", "2026-12-14");
    expect(screen.getByText("One bowl, one pan.")).toBeInTheDocument();
    expect(screen.getByText("The whole thing.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Banana bread" })).toHaveAttribute("href", "/probe/notes/banana-bread");
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.body.innerHTML).not.toMatch(/ytimg|youtube-nocookie/);

    await userEvent.click(screen.getByRole("button", { name: /play/i }));
    await waitFor(() => {
      expect(document.querySelector("iframe")?.getAttribute("src")).toContain("dQw4w9WgXcQ");
    });
  });

  it("is not found at any other address", async () => {
    routed({ "GET /api/episodes/episodes/nothing": problem(404, "episodes.episode_not_found") });
    renderApp({ path: "/episodes/nothing", modules: [episodes] });
    expect(await screen.findByRole("heading", { name: /not found|find/i })).toBeInTheDocument();
  });
});

describe("Content › Episodes", () => {
  it("lists each with its state and what it's about, and searches by title", async () => {
    const sent = routed({
      [LIST]: {
        status: 200,
        body: {
          items: [
            episode({ about: { type: NOTE.type, id: NOTE.id, title: NOTE.title, line: "", state: "hidden", path: null } }),
            episode({ id: "2", title: "Shortbread", status: "published", path: "/episodes/shortbread", picture: PICTURE, image_id: PICTURE.id }),
          ],
          next_cursor: null,
        },
      },
    });
    renderApp({ path: "/admin/episodes", modules: [episodes], session: editor });

    const first = await screen.findByRole("row", { name: /Banana bread, start to finish/ });
    expect(first).toHaveTextContent("Draft");
    expect(first).toHaveTextContent("Banana bread (not on the site yet)");
    expect(within(first).getByRole("link", { name: "Edit Banana bread, start to finish" })).toHaveAttribute("href", `/admin/episodes/${ID}`);
    expect(screen.getByRole("row", { name: /Shortbread/ })).toHaveTextContent("Live");

    await userEvent.type(screen.getByRole("searchbox", { name: "Search episodes" }), "short{Enter}");
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("q") === "short")).toBe(true);
    });
  });

  it("says when there are none", async () => {
    routed({ [LIST]: { status: 200, body: { items: [], next_cursor: null } } });
    renderApp({ path: "/admin/episodes", modules: [episodes], session: editor });
    expect(await screen.findByText("No episodes yet. Add an episode puts up the first.")).toBeInTheDocument();
  });
});

describe("the editor", () => {
  it("sends a deleted episode to the trash, with Undo in the note (hook 15)", async () => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      [`GET ${ONE}`]: { status: 200, body: episode({ status: "published", path: "/episodes/banana-bread" }) },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete Banana bread, start to finish?" });
    expect(
      within(dialog).getByText("Its page goes from the site at once. The episode goes to Trash for 30 days, and can be brought back from there. The video stays on YouTube."),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("“Banana bread, start to finish” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(called(sent, "DELETE", ONE)).toBeDefined();
    expect(router.state.location.pathname).toBe("/admin/episodes");
  });

  it("reads the episode again once a version is back, the edits not saved gone (hook 15)", async () => {
    const VERSION = "81111111-1111-4111-8111-111111111111";
    const older = { id: VERSION, number: 1, at: "2026-11-21T12:00:00+00:00", by: "Pat", too_big: false, now: false };
    let back = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: episode(back ? { summary: "Before.", version: 4 } : { version: 3 }) }),
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "82222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live: false, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: {
        status: 200,
        body: { ...older, live: false, changes: [{ key: "summary", label: "Summary", then: "Before.", now: "One bowl, one pan." }] },
      },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["what it's about"] } };
      },
      [`PATCH ${ONE}`]: { status: 200, body: episode({ summary: "After.", version: 5 }) },
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " and more");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without what it's about\.$/)).toBeInTheDocument();
    const summary = screen.getByRole("textbox", { name: "Summary" });
    await waitFor(() => {
      expect(summary).toHaveValue("Before.");
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Banana bread, start to finish");
    expect(called(sent, "PATCH", ONE), "History's buttons never send the form").toBeUndefined();

    await userEvent.clear(summary);
    await userEvent.type(summary, "After.");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toBeDefined();
    });
    expect(await json(called(sent, "PATCH", ONE))).toEqual({ version: 4, summary: "After." });
  });

  it("adds an episode from a pasted link, and publishes it in one go", async () => {
    const published = episode({ status: "published", path: "/episodes/banana-bread", version: 2 });
    let up = false;
    const sent = routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      "POST /api/episodes/admin/episodes": { status: 201, body: episode() },
      [`POST ${ONE}/publish`]: () => {
        up = true;
        return { status: 200, body: published };
      },
      [`GET ${ONE}`]: () => ({ status: 200, body: up ? published : episode() }),
    });
    const { router } = renderApp({ path: "/admin/episodes/new", modules: [episodes], session: editor });

    const link = await screen.findByRole("textbox", { name: "YouTube link" });
    expect(link).toHaveAccessibleDescription("Paste the video's link from YouTube.");
    await userEvent.type(link, "https://youtu.be/dQw4w9WgXcQ");
    expect(link).toHaveAccessibleDescription("A video on YouTube.");
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "Banana bread");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveValue("banana-bread");
    // Nothing on this site can be pointed at, so the editor doesn't ask what it's about.
    expect(screen.queryByRole("group", { name: "About" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/episodes/${ID}`);
    });
    expect(await screen.findByRole("link", { name: "View on the site" })).toHaveAttribute("href", "/episodes/banana-bread");
    const made = await json(called(sent, "POST", "/api/episodes/admin/episodes"));
    expect(made).toMatchObject({ title: "Banana bread", video_url: WATCH, about: null, image_id: null });
    expect(made).not.toHaveProperty("slug");
    expect(await json(called(sent, "POST", `${ONE}/publish`))).toEqual({});
  });

  it("holds the fields while a new episode is being made, since its page is drawn afresh from the answer", async () => {
    let answer = () => {};
    const made = new Promise<void>((resolve) => {
      answer = resolve;
    });
    routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      "POST /api/episodes/admin/episodes": async () => {
        await made;
        return { status: 201, body: episode() };
      },
      [`POST ${ONE}/publish`]: { status: 500, body: { type: "urn:mechframe:problem:kernel.internal", title: "Broken", status: 500, code: "kernel.internal" } },
      [`GET ${ONE}`]: { status: 200, body: episode() },
    });
    const { router } = renderApp({ path: "/admin/episodes/new", modules: [episodes], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "YouTube link" }), WATCH);
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "Banana bread");
    expect(screen.getByRole("textbox", { name: "Summary" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("textbox", { name: "Summary" })).toBeDisabled();
    answer();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/episodes/${ID}`);
    });
    expect(await screen.findByRole("textbox", { name: "Summary" })).toBeEnabled();
  });

  it("gives the fields back when a new episode couldn't be made", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      "POST /api/episodes/admin/episodes": { status: 422, body: { type: "urn:mechframe:problem:episodes.slug_taken", title: "Refused", status: 422, code: "episodes.slug_taken", errors: { slug: ["Another episode has this address."] } } },
    });
    renderApp({ path: "/admin/episodes/new", modules: [episodes], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "YouTube link" }), WATCH);
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "Banana bread");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Another episode has this address.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toBeEnabled();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Banana bread");
  });

  it("marks what's missing before anything is sent", async () => {
    const sent = routed({ [LIST]: { status: 200, body: { items: [], next_cursor: null } } });
    renderApp({ path: "/admin/episodes/new", modules: [episodes], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "YouTube link" }), "https://example.com/video");
    await userEvent.click(screen.getByRole("button", { name: "Publish" }));
    expect(await screen.findByText("An episode needs a title.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "YouTube link" })).toBeInvalid();
    expect(sent.some((each) => each.method === "POST")).toBe(false);
  });

  it("shows the server's word on a field beside it", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`PATCH ${ONE}`]: problem(422, "episodes.episode_invalid", { errors: { slug: ["Another episode has that address."] } }),
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    const address = await screen.findByRole("textbox", { name: "Address" });
    await userEvent.clear(address);
    await userEvent.type(address, "shortbread");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Another episode has that address.")).toBeInTheDocument();
    expect(address).toBeInvalid();
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    const types = [{ type: "probe.note", label: "Notes" }];
    let up = false;
    routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [ABOUT]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { types, items: [NOTE], next_cursor: "next" } } : up ? { status: 200, body: { types, items: [{ ...NOTE, id: "2", title: "A plan" }], next_cursor: null } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Choose what it's about" }));
    const picker = within(await screen.findByRole("dialog", { name: "What's it about?" }));

    await userEvent.click(await picker.findByRole("button", { name: "Load more" }));
    expect(await picker.findByText("The next ones couldn't be loaded.")).toBeInTheDocument();
    expect(picker.getByRole("button", { name: "Choose Banana bread" })).toBeInTheDocument();
    expect(picker.queryByRole("button", { name: "Load more" })).toBeNull();

    up = true;
    await userEvent.click(picker.getByRole("button", { name: "Try again" }));
    expect(await picker.findByRole("button", { name: "Choose A plan" })).toBeInTheDocument();
    expect(picker.getByRole("button", { name: "Choose Banana bread" })).toBeInTheDocument();
    expect(picker.queryByText("The next ones couldn't be loaded.")).toBeNull();
  });

  it("picks what it's about from the site's own things, and sends its id alone", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [ABOUT]: (request) =>
        new URL(request.url).searchParams.get("type")
          ? { status: 200, body: { types: [{ type: "probe.note", label: "Notes" }], items: [NOTE, { ...NOTE, id: "2", title: "A plan", line: "", live: false }], next_cursor: null } }
          : { status: 200, body: { types: [{ type: "probe.note", label: "Notes" }], items: [], next_cursor: null } },
      [`PATCH ${ONE}`]: { status: 200, body: episode({ version: 2, about: { type: NOTE.type, id: NOTE.id, title: NOTE.title, line: NOTE.line, state: "live", path: "/probe/notes/banana-bread" } }) },
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Choose what it's about" }));
    const picker = await screen.findByRole("dialog", { name: "What's it about?" });
    expect(await within(picker).findByText("Not on the site yet: the link shows once it's live.")).toBeInTheDocument();
    await userEvent.click(within(picker).getByRole("button", { name: "Choose Banana bread" }));
    expect(within(screen.getByRole("group", { name: "About" })).getByText("Banana bread")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(called(sent, "PATCH", ONE)).toBeDefined();
    });
    expect(await json(called(sent, "PATCH", ONE))).toEqual({ version: 1, about: { type: "probe.note", id: NOTE.id } });
  });

  it("searches in the picker without saving the episode behind it", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`PATCH ${ONE}`]: { status: 200, body: episode({ version: 2 }) },
      [ABOUT]: { status: 200, body: { types: [{ type: "probe.note", label: "Notes" }], items: [NOTE], next_cursor: null } },
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    await userEvent.click(await screen.findByRole("button", { name: "Choose what it's about" }));
    const picker = await screen.findByRole("dialog", { name: "What's it about?" });
    expect(picker.closest("form")).toBeNull();
    await userEvent.type(within(picker).getByRole("searchbox", { name: "Search notes" }), "bread{Enter}");
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("q") === "bread")).toBe(true);
    });
    expect(called(sent, "PATCH", ONE)).toBeUndefined();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Banana bread, start to finish!");
  });

  it("asks which to keep when someone saved the same field first, and saves the choice", async () => {
    let calls = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "episodes.changed", { episode: episode({ version: 2, title: "Theirs" }) }) : { status: 200, body: episode({ version: 3, title: "Mine" }) };
      },
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Mine");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asking = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    expect(within(asking).getByText("Theirs")).toBeInTheDocument();
    // What it asks about is what the fields said, so they hold still until it's answered.
    expect(screen.getByRole("textbox", { name: "Summary" })).toBeDisabled();
    await userEvent.click(within(asking).getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(within(asking).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1])).toEqual({ version: 2, title: "Mine" });
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Summary" })).toBeEnabled();
    });
  });

  it("puts the question away and lets the fields go when theirs is kept and there's nothing left to save", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`PATCH ${ONE}`]: problem(409, "episodes.changed", { episode: episode({ version: 2, title: "Theirs" }) }),
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Mine");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const asking = await screen.findByRole("group", { name: "Saved by someone else since you opened it" });
    await userEvent.click(within(asking).getByRole("radio", { name: "Use theirs" }));
    await userEvent.click(within(asking).getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(screen.queryByRole("group", { name: "Saved by someone else since you opened it" })).toBeNull();
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Theirs");
    expect(screen.getByRole("textbox", { name: "Title" })).toBeEnabled();
    expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
  });

  it("saves yours on top of theirs with nothing to ask when you changed different fields", async () => {
    let calls = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`PATCH ${ONE}`]: () => {
        calls += 1;
        return calls === 1 ? problem(409, "episodes.changed", { episode: episode({ version: 2, summary: "Theirs." }) }) : { status: 200, body: episode({ version: 3, title: "Mine", summary: "Theirs." }) };
      },
    });
    renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Mine");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Summary" })).toHaveValue("Theirs.");
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1])).toEqual({ version: 2, title: "Mine" });
  });

  it("schedules, cancels the schedule, and deletes after asking", async () => {
    const scheduled = episode({ status: "scheduled", publish_at: "2027-01-02T15:00:00+00:00" });
    const sent = routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      [`GET ${ONE}`]: { status: 200, body: episode() },
      [`POST ${ONE}/publish`]: { status: 200, body: scheduled },
      [`POST ${ONE}/unpublish`]: { status: 200, body: episode() },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = renderApp({ path: `/admin/episodes/${ID}`, modules: [episodes], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Schedule" }));
    const at = screen.getByLabelText("Goes live at");
    await userEvent.type(at, "2027-01-02T09:00");
    await userEvent.click(screen.getByRole("button", { name: "Schedule it" }));
    expect(await screen.findByText(/^Scheduled for .*Saving changes what goes live then\.$/)).toBeInTheDocument();
    expect(await json(called(sent, "POST", `${ONE}/publish`))).toEqual({ at: new Date("2027-01-02T09:00").toISOString() });

    await userEvent.click(screen.getByRole("button", { name: "Cancel the schedule" }));
    expect(await screen.findByText("A draft. Nothing shows on the site until you publish it.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    const asking = await screen.findByRole("dialog", { name: "Delete Banana bread, start to finish?" });
    await userEvent.click(within(asking).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/episodes");
    });
    expect(called(sent, "DELETE", ONE)).toBeDefined();
  });
});
