/**
 * The blog's web (`dev plans/contracts/blog.md`): the blog and a live post on
 * the site, the admin's board with its Categories card, and the editor. Every
 * answer comes from a fetch that answers by method and path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { defineModule } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import type { Card, Full, Listed, LivePost } from "../../web/api";
import { slugFor } from "../../web/editing";
import blog from "../../web/module.web";

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const LIST = "GET /api/blog/admin/posts";
const ID = "11111111-1111-4111-8111-111111111111";
const ONE = `/api/blog/admin/posts/${ID}`;
const ME = "00000000-0000-4000-8000-000000000001";
const CATEGORIES = {
  items: [
    { id: "21111111-1111-4111-8111-111111111111", slug: "news", label: "News", position: 0, posts: 4 },
    { id: "31111111-1111-4111-8111-111111111111", slug: "poetry", label: "Poetry", position: 1, posts: 1 },
  ],
};
const AUTHORS = { items: [{ id: ME, name: "Pat Writer" }, { id: "41111111-1111-4111-8111-111111111111", name: "Sam" }] };

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = {
        "GET /api/blog/admin/categories": { status: 200, body: CATEGORIES },
        "GET /api/blog/admin/authors": { status: 200, body: AUTHORS },
        "GET /api/blog/categories": { status: 200, body: { items: [] } },
        ...answers,
      };
      const found = all[`${request.method} ${new URL(request.url).pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), {
        status: answer.status,
        headers: { "content-type": type },
      });
    }),
  );
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Refused.", code, ...extra } };
}

function full(overrides: Partial<Full> = {}): Full {
  return {
    id: ID,
    title: "Ten years",
    slug: "ten-years",
    status: "draft",
    category: { slug: "news", label: "News" },
    author: { id: ME, name: "Pat Writer" },
    publish_at: null,
    published_at: null,
    updated_at: "2026-11-22T12:00:00+00:00",
    has_cover: false,
    summary: "A decade of shows.",
    body: "We booked a room.",
    cover_id: null,
    cover: null,
    search_title: null,
    search_description: null,
    allow_comments: true,
    post_to_community: false,
    email_subscribers: false,
    version: 1,
    moves: [],
    related: [],
    ...overrides,
  };
}

function listed(post: Full): Listed {
  const { id, title, slug, status, category, author, publish_at, published_at, updated_at, has_cover } = post;
  return { id, title, slug, status, category, author, publish_at, published_at, updated_at, has_cover };
}

function card(overrides: Partial<Card> = {}): Card {
  return {
    title: "Ten years",
    slug: "ten-years",
    summary: "A decade of shows.",
    cover: null,
    category: { slug: "news", label: "News" },
    author: "Pat Writer",
    published_at: "2026-11-20T12:00:00+00:00",
    reading_minutes: 3,
    ...overrides,
  };
}

const editor = testUser({
  roles: ["member", "editor"],
  second_factor: true,
  permissions: ["blog.post.write", "blog.post.publish", "kernel.taxonomy.manage", "media.image.upload"],
});

async function json(request: Request): Promise<Record<string, unknown>> {
  return (await request.json()) as Record<string, unknown>;
}

describe("the blog", () => {
  it("shows the latest post larger, then the rest, and Older posts loads the next page", async () => {
    const sent = routed({
      "GET /api/blog/posts": (request) =>
        new URL(request.url).searchParams.get("cursor")
          ? { status: 200, body: { items: [card({ title: "An old one", slug: "an-old-one" })], next_cursor: null } }
          : { status: 200, body: { items: [card(), card({ title: "Salt", slug: "salt", category: { slug: "poetry", label: "Poetry" }, author: null })], next_cursor: "c1" } },
    });
    renderApp({ path: "/blog", modules: [blog] });

    expect(await screen.findByRole("heading", { level: 2, name: "Ten years" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Salt" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ten years" })).toHaveAttribute("href", "/blog/ten-years");
    expect(screen.getAllByText("3 min read").length).toBe(2);
    await userEvent.click(screen.getByRole("button", { name: "Older posts" }));
    expect(await screen.findByRole("heading", { level: 3, name: "An old one" })).toBeInTheDocument();
    expect(sent.some((each) => new URL(each.url).searchParams.get("cursor") === "c1")).toBe(true);
    await waitFor(() => {
      expect(document.title).toBe("Blog · Test Site");
    });
  });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    routed({
      "GET /api/blog/posts": (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [card()], next_cursor: "c1" } } : up ? { status: 200, body: { items: [card({ title: "An old one", slug: "an-old-one" })], next_cursor: null } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: "/blog", modules: [blog] });

    await userEvent.click(await screen.findByRole("button", { name: "Older posts" }));
    expect(await screen.findByText("The older posts couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Ten years" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Older posts" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 3, name: "An old one" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Ten years" })).toBeInTheDocument();
    expect(screen.queryByText("The older posts couldn't be loaded.")).toBeNull();
  });

  it("filters by category, and says when there's nothing", async () => {
    const sent = routed({
      "GET /api/blog/categories": {
        status: 200,
        body: { items: [{ slug: "news", label: "News", posts: 2 }, { slug: "poetry", label: "Poetry", posts: 1 }, { slug: "empty", label: "Empty", posts: 0 }] },
      },
      "GET /api/blog/posts": (request) =>
        new URL(request.url).searchParams.get("category") === "poetry"
          ? { status: 200, body: { items: [], next_cursor: null } }
          : { status: 200, body: { items: [card()], next_cursor: null } },
    });
    const { router } = renderApp({ path: "/blog", modules: [blog] });

    expect(await screen.findByRole("button", { name: "All posts", pressed: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Empty" })).toBeNull(); // a category with no posts isn't offered
    await userEvent.click(screen.getByRole("button", { name: "Poetry" }));
    expect(await screen.findByText("Nothing's posted in Poetry yet.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Blog: Poetry" })).toBeInTheDocument();
    expect(router.state.location.search).toBe("?category=poetry");
    expect(sent.some((each) => new URL(each.url).searchParams.get("category") === "poetry")).toBe(true);
  });

  // Each read held back on its own and let go in turn, either one first (cubic and CodeRabbit on #161).
  for (const first of ["posts", "categories"] as const) {
    it(`draws nothing until its posts and categories answer, the ${first} first, then stays while a category's read runs (decision 0066)`, async () => {
      const held = { posts: deferred(), categories: deferred(), poetry: deferred() };
      routed({
        "GET /api/blog/categories": async () => {
          await held.categories.done;
          return { status: 200, body: { items: [{ slug: "news", label: "News", posts: 1 }, { slug: "poetry", label: "Poetry", posts: 1 }] } };
        },
        "GET /api/blog/posts": async (request) => {
          if (new URL(request.url).searchParams.get("category") === "poetry") {
            await held.poetry.done;
            return { status: 200, body: { items: [card({ title: "Salt", slug: "salt", category: { slug: "poetry", label: "Poetry" } })], next_cursor: null } };
          }
          await held.posts.done;
          return { status: 200, body: { items: [card()], next_cursor: null } };
        },
      });
      const { queryClient } = renderApp({ path: "/blog", modules: [blog] });
      const answered = (path: string) =>
        queryClient
          .getQueryCache()
          .findAll({ queryKey: ["get", path] })
          .some((query) => query.state.status === "success");

      // One read is in and the other isn't: nothing's drawn, so the frame holds its footer back.
      held[first].release();
      await waitFor(() => {
        expect(answered(`/api/blog/${first}`)).toBe(true);
      });
      await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 0)); // the query's news reaches the page
      });
      expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
      expect(screen.queryByRole("heading", { level: 2, name: "Ten years" })).toBeNull();

      held[first === "posts" ? "categories" : "posts"].release();
      expect(await screen.findByRole("heading", { level: 2, name: "Ten years" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { level: 1, name: "Blog" })).toBeInTheDocument();

      // A category's read doesn't take the page away, nor the focus off its chip.
      await userEvent.click(screen.getByRole("button", { name: "Poetry" }));
      expect(screen.getByRole("heading", { level: 1, name: "Blog: Poetry" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Poetry", pressed: true })).toHaveFocus();
      held.poetry.release();
      expect(await screen.findByRole("heading", { level: 2, name: "Salt" })).toBeInTheDocument();
    });
  }
});

/** A promise and the call that settles it, so a test lets each answer go when it chooses. */
function deferred(): { done: Promise<void>; release: () => void } {
  let release: () => void = () => undefined;
  const done = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { done, release };
}

describe("a live post", () => {
  const live: LivePost = {
    ...card(),
    id: "00000000-0000-4000-8000-0000000000b1",
    html: "<h2>Then</h2><p>A <strong>room</strong>.</p>",
    updated_at: "2026-11-21T12:00:00+00:00",
    search_title: "Ten years · Test Site",
    search_description: "A decade of shows.",
    related: [{ title: "Salt", slug: "salt" }],
    allow_comments: true,
    cover: { id: "51111111-1111-4111-8111-111111111111", url: "https://files.test/c.png", srcset: "https://files.test/c.png 1200w", width: 1200, height: 630, alt: "The crowd", decorative: false },
  };

  it("draws its category, title, byline, cover, body and related posts", async () => {
    routed({ "GET /api/blog/posts/ten-years": { status: 200, body: live } });
    renderApp({ path: "/blog/ten-years", modules: [blog] });

    expect(await screen.findByRole("heading", { level: 1, name: "Ten years" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "News" })).toHaveAttribute("href", "/blog?category=news");
    expect(screen.getByText("Pat Writer")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "The crowd" })).toHaveAttribute("src", "https://files.test/c.png");
    expect(screen.getByRole("heading", { level: 2, name: "Then" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Salt" })).toHaveAttribute("href", "/blog/salt");
    await waitFor(() => {
      expect(document.title).toBe("Ten years · Test Site");
    });
    expect(document.querySelector('meta[property="og:image"]')).toHaveAttribute("content", "https://files.test/c.png");
  });

  it("draws the reactions a module fills content.reactions with, after the body, and none with it off", async () => {
    function Row({ type, id }: { type: string; id: string }) {
      return <output>{`reactions to ${type} ${id}`}</output>;
    }
    const reacting = defineModule({
      id: "reactions",
      routes: { public: [], member: [], admin: [] },
      slots: { "content.reactions": [{ id: "row", lazy: () => Promise.resolve({ default: Row }) }] },
    });
    routed({ "GET /api/blog/posts/ten-years": { status: 200, body: live } });
    const on = renderApp({ path: "/blog/ten-years", modules: [blog, reacting] });
    const row = await screen.findByRole("status");
    expect(row).toHaveTextContent(`reactions to blog.post ${live.id}`);
    const body = screen.getByRole("heading", { level: 2, name: "Then" });
    const related = screen.getByRole("link", { name: "Salt" });
    expect(body.compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(row.compareDocumentPosition(related) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    on.unmount();

    renderApp({ path: "/blog/ten-years", modules: [blog, reacting], on: ["blog"] });
    expect(await screen.findByRole("heading", { level: 1, name: "Ten years" })).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("is the 404 page where there's none, and moves on from a slug a post left", async () => {
    routed({
      "GET /api/blog/posts/gone": problem(404, "blog.post_not_found"),
      "GET /api/blog/posts/old": { status: 200, body: { moved: "/blog/ten-years" } },
      "GET /api/blog/posts/ten-years": { status: 200, body: live },
    });
    const missing = renderApp({ path: "/blog/gone", modules: [blog] });
    expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    missing.unmount();

    const { router } = renderApp({ path: "/blog/old?from=mail", modules: [blog] });
    expect(await screen.findByRole("heading", { level: 1, name: "Ten years" })).toBeInTheDocument();
    expect(`${router.state.location.pathname}${router.state.location.search}`).toBe("/blog/ten-years?from=mail");
  });
});

describe("the board", () => {
  it("lists posts with their category, author, state and when, and the note for a coverless scheduled one", async () => {
    routed({
      [LIST]: {
        status: 200,
        body: {
          items: [
            listed(full()),
            listed(full({ id: "2", title: "Spring tour", status: "scheduled", publish_at: "2026-12-01T12:00:00+00:00", author: null })),
            listed(full({ id: "3", title: "Salt", status: "published", published_at: "2026-11-20T12:00:00+00:00" })),
          ],
          next_cursor: null,
          needs_cover: { id: "2", title: "Spring tour", publish_at: "2026-12-01T12:00:00+00:00" },
        },
      },
    });
    renderApp({ path: "/admin/blog", modules: [blog], session: editor });

    const table = await screen.findByRole("table", { name: "Posts" });
    expect(within(table).getByText("Not published")).toBeInTheDocument();
    expect(within(table).getByText("No one named")).toBeInTheDocument();
    expect(within(table).getAllByText("Pat Writer").length).toBe(2);
    expect(within(table).getByText("Live")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit Salt" })).toHaveAttribute("href", "/admin/blog/3");
    expect(screen.getByText("A scheduled post has no cover image")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add a cover" })).toHaveAttribute("href", "/admin/blog/2");
    expect(screen.getByRole("link", { name: "New post" })).toHaveAttribute("href", "/admin/blog/new");
    expect(screen.getByText("4 posts")).toBeInTheDocument();
    expect(screen.getByText("1 post")).toBeInTheDocument();
  });

  it("asks for one state and for words", async () => {
    const sent = routed({ [LIST]: { status: 200, body: { items: [], next_cursor: null, needs_cover: null } } });
    renderApp({ path: "/admin/blog", modules: [blog], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Drafts" }));
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("status") === "draft")).toBe(true);
    });
    await userEvent.type(screen.getByRole("searchbox", { name: "Search posts" }), "tour");
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("q") === "tour")).toBe(true);
    });
    expect(await screen.findByText("No posts match. Try other words, or show all.")).toBeInTheDocument();
  });

  it("adds, renames and deletes categories through the kernel's terms", async () => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [], next_cursor: null, needs_cover: null } },
      "POST /api/kernel/admin/terms": { status: 201, body: { id: "6", vocabulary: "blog_category", slug: "rap-battles", label: "Rap battles", parent_id: null, position: 2 } },
      [`PATCH /api/kernel/admin/terms/${CATEGORIES.items[0]?.id ?? ""}`]: { status: 200, body: {} },
      [`DELETE /api/kernel/admin/terms/${CATEGORIES.items[1]?.id ?? ""}`]: { status: 204 },
    });
    renderApp({ path: "/admin/blog", modules: [blog], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Edit categories" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit categories" });
    await userEvent.type(within(dialog).getByRole("textbox", { name: "New category" }), "Rap battles");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "POST")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "POST") as Request)).toEqual({ vocabulary: "blog_category", slug: "rap-battles", label: "Rap battles", position: 2 });

    const news = within(dialog).getByRole("textbox", { name: "Name of News" });
    await userEvent.clear(news);
    await userEvent.type(news, "Updates");
    await userEvent.click(within(dialog).getAllByRole("button", { name: "Rename" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ label: "Updates" });

    await userEvent.click(within(dialog).getAllByRole("button", { name: "Delete" })[1] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "DELETE")).toBe(true);
    });
  });

  it("offers no Edit to someone who can't manage the terms", async () => {
    routed({ [LIST]: { status: 200, body: { items: [], next_cursor: null, needs_cover: null } } });
    const writer = testUser({ roles: ["member", "writer"], second_factor: true, permissions: ["blog.post.write"] });
    renderApp({ path: "/admin/blog", modules: [blog], session: writer });
    expect(await screen.findByText("4 posts")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit categories" })).toBeNull();
  });
});

describe("the editor", () => {
  it("saves only what changed, with the version it read", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: async (request) => {
        const body = await json(request);
        return { status: 200, body: full({ category: { slug: "poetry", label: "Poetry" }, summary: String(body.summary), version: 2 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const summary = await screen.findByRole("textbox", { name: "Summary" });
    await userEvent.clear(summary);
    await userEvent.type(summary, "Ten years of shows.");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "poetry");
    expect(screen.getByText("2 changes not saved")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);

    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, summary: "Ten years of shows.", category: "poetry" });
    await waitFor(() => {
      expect(screen.queryByText(/not saved/)).toBeNull();
    });
  });

  it("has nothing to save on a new post until something's typed, its author filled in for the writer (blog 0.1.17)", async () => {
    routed({});
    const { router } = renderApp({ path: "/admin/blog/new", modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await waitFor(() => {
      expect(screen.getByRole("combobox", { name: "Author" })).toHaveValue(ME);
    });
    expect(screen.queryByText(/not saved/)).toBeNull();
    await userEvent.type(title, "D");
    // The title, and the address that follows it.
    expect(screen.getByText("2 changes not saved")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(title).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "Author" })).toHaveValue(ME);
    expect(screen.queryByText(/not saved/)).toBeNull();
    // And it's left without a question.
    await act(() => router.navigate("/admin/blog"));
    expect(router.state.location.pathname).toBe("/admin/blog");
  });

  it("writes a new post, its address from its title and its author the writer", async () => {
    const sent = routed({
      "POST /api/blog/admin/posts": async (request) => {
        const body = await json(request);
        return { status: 201, body: full({ title: String(body.title), slug: String(body.slug) }) };
      },
      [`GET ${ONE}`]: { status: 200, body: full({ title: "Don't stop", slug: "dont-stop" }) },
    });
    const { router } = renderApp({ path: "/admin/blog/new", modules: [blog], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Don't stop");
    expect(screen.getByRole("textbox", { name: "Address" })).toHaveValue("dont-stop");
    expect(screen.getByRole("combobox", { name: "Author" })).toHaveValue(ME);
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);

    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/blog/${ID}`);
    });
    const made = sent.find((each) => each.method === "POST" && each.url.endsWith("/admin/posts")) as Request;
    const sentBody = await json(made);
    expect(sentBody).toMatchObject({ title: "Don't stop", author_id: ME, category: null, cover_id: null, related: [] });
    // An address that followed the title is the server's to make, numbered when taken (CodeRabbit on #123).
    expect(sentBody).not.toHaveProperty("slug");
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Edit post" })).toBeInTheDocument();
    });
  });

  it("places a cover from the library, and Remove takes it off", async () => {
    const image = {
      id: "51111111-1111-4111-8111-111111111111",
      url: "https://files.test/media/c.png",
      srcset: "https://files.test/media/c.png 1000w",
      width: 1000,
      height: 600,
      bytes: 1000,
      content_type: "image/png",
      filename: "crowd.png",
      alt: "The crowd",
      decorative: false,
      uploaded_by: "Pat",
      created_at: "2026-11-21T12:00:00+00:00",
      version: 1,
    };
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      "GET /api/media/admin/images": { status: 200, body: { items: [image], next_cursor: null, missing_alt: 0 } },
      [`PATCH ${ONE}`]: { status: 200, body: full({ version: 2 }) },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Choose a cover" }));
    const dialog = await screen.findByRole("dialog", { name: "Choose a cover image" });
    await userEvent.click(await within(dialog).findByRole("button", { name: "The crowd, 1000 × 600" }));
    expect(await screen.findByRole("img", { name: "The crowd" })).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, cover_id: image.id });
  });

  it("adds a live post to the related posts, and sends them in order", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full({ related: [{ id: "7", title: "Salt", slug: "salt" }] }) },
      [LIST]: (request) => ({
        status: 200,
        body: {
          items: new URL(request.url).searchParams.get("status") === "published" ? [listed(full({ id: "8", title: "Spring tour", slug: "spring-tour", status: "published" }))] : [],
          next_cursor: null,
          needs_cover: null,
        },
      }),
      [`PATCH ${ONE}`]: { status: 200, body: full({ version: 2 }) },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Add a post" }));
    const picker = within(await screen.findByRole("dialog", { name: "Add a related post" }));
    await userEvent.type(picker.getByRole("searchbox", { name: "Search live posts" }), "spring");
    await userEvent.click(await picker.findByRole("button", { name: "Add Spring tour" }));
    await userEvent.click(picker.getByRole("button", { name: "Done" }));
    await userEvent.click(screen.getByRole("button", { name: "Move Spring tour up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, related: ["8", "7"] });
  });

  it("says what After publishing waits for while the modules are off", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    expect(await screen.findByText("Kept for when the site has comments.")).toBeInTheDocument();
    expect(screen.getByText("Kept for when the site has Community.")).toBeInTheDocument();
    expect(screen.getByText("Kept for when the site has a newsletter.")).toBeInTheDocument();
  });

  it("draws the site's Share card for the post, with social on, and none without it", async () => {
    const given: string[] = [];
    const social = defineModule({
      id: "social",
      routes: { public: [], member: [], admin: [] },
      slots: {
        "content.share": [
          {
            id: "buffer",
            lazy: () =>
              Promise.resolve({
                default: ({ type, id, live, adminPath }: { type: string; id: string; live: boolean; adminPath: string }) => {
                  given.push(`${type} ${id} ${String(live)} ${adminPath}`);
                  return <p>The Share card</p>;
                },
              }),
          },
        ],
      },
    });
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ status: "published", published_at: "2026-11-20T12:00:00+00:00" }) } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog, social], session: editor });
    expect(await screen.findByText("The Share card")).toBeInTheDocument();
    expect(given.at(-1)).toBe(`blog.post ${ID} true /admin/blog/${ID}`);
  });

  it("draws no Share card while social is off", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ status: "published", published_at: "2026-11-20T12:00:00+00:00" }) } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    expect(await screen.findByText("Live. Saving changes the post on the site at once.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Share" })).toBeNull();
  });

  it("says Live and Update for a live post, and Unpublish takes it down", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full({ status: "published", published_at: "2026-11-20T12:00:00+00:00" }) },
      [`POST ${ONE}/unpublish`]: { status: 200, body: full() },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    expect(await screen.findByText("Live. Saving changes the post on the site at once.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View on the site" })).toHaveAttribute("href", "/blog/ten-years");
    await userEvent.click(screen.getByRole("button", { name: "Unpublish" }));
    expect(await screen.findByText("Saved as a draft. Nothing changes on the site until you publish.")).toBeInTheDocument();
    expect(sent.some((each) => each.method === "POST" && each.url.endsWith("/unpublish"))).toBe(true);
  });

  it("asks field by field when someone saved first, and saves again with the choice", async () => {
    let patches = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: async (request) => {
        patches += 1;
        if (patches === 1) return problem(409, "blog.changed", { post: full({ title: "Their title", body: "Their words.", version: 2 }) });
        const body = await json(request);
        return { status: 200, body: full({ title: typeof body.title === "string" ? body.title : "Their title", body: "Their words.", version: 3 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);

    expect(await screen.findByText("Their title")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: /Save with these choices/ }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    const second = sent.filter((each) => each.method === "PATCH")[1] as Request;
    expect(await json(second)).toEqual({ version: 2, title: "My title" });
  });

  it("closes the question once the words typed are the ones they saved, with nothing left to send", async () => {
    let patches = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        return problem(409, "blog.changed", { post: full({ title: "Their title", version: 2 }) });
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    expect(await screen.findByRole("radio", { name: "Use theirs" })).toBeInTheDocument();

    // Their words typed in the form instead, and its own Save.
    await userEvent.clear(title);
    await userEvent.type(title, "Their title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(screen.queryByRole("radio", { name: "Use theirs" })).toBeNull();
    });
    expect(title).toHaveValue("Their title");
    expect(patches).toBe(2);
  });

  it("refuses an address out of the rule before anything is sent", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    const address = await screen.findByRole("textbox", { name: "Address" });
    await userEvent.clear(address);
    await userEvent.type(address, "Ten Years");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    expect(await screen.findByText(/An address is lowercase letters, digits and single hyphens/)).toBeInTheDocument();
    expect(sent.some((each) => each.method === "PATCH")).toBe(false);
  });
});

describe("the editor's Write with AI (blog 0.1.2, decision 0058)", () => {
  const writer = testUser({ ...editor, permissions: [...editor.permissions, "kernel.ai.write"] });

  it("fills the post's title and search words from what the AI suggests", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      "GET /api/kernel/ai": { status: 200, body: { ready: true, unreadable: false, styles: [] } },
      "POST /api/kernel/ai/titles": { status: 200, body: { titles: ["Ten years on stage"] } },
      "POST /api/kernel/ai/search": { status: 200, body: { title: "Ten years on stage", description: "Our shows, year by year." } },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: writer });

    await userEvent.click(await screen.findByRole("button", { name: "Write with AI" }));
    let dialog = within(await screen.findByRole("dialog", { name: "Write with AI" }));
    expect(dialog.getAllByRole("button").map((button) => button.textContent)).toEqual(
      expect.arrayContaining(["Draft", "Rewrite", "Titles", "Summary", "Search words"]),
    );
    await userEvent.click(dialog.getByRole("button", { name: "Titles" }));
    await userEvent.click(dialog.getByRole("button", { name: "Suggest titles" }));
    await userEvent.click(await dialog.findByRole("button", { name: "Use" }));
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Ten years on stage");

    await userEvent.click(screen.getByRole("button", { name: "Write with AI" }));
    dialog = within(await screen.findByRole("dialog", { name: "Write with AI" }));
    await userEvent.click(dialog.getByRole("button", { name: "Search words" }));
    await userEvent.click(dialog.getByRole("button", { name: "Write search words" }));
    await userEvent.click(await dialog.findByRole("button", { name: "Use these" }));
    expect(screen.getByRole("textbox", { name: "Title in search results" })).toHaveValue("Ten years on stage");
    expect(screen.getByRole("textbox", { name: "Description" })).toHaveValue("Our shows, year by year.");
  });
});

describe("the review on #123 (CodeRabbit)", () => {
  it("sends a new post's address once the writer has typed it", async () => {
    const sent = routed({
      "POST /api/blog/admin/posts": { status: 201, body: full({ slug: "my-own" }) },
      [`GET ${ONE}`]: { status: 200, body: full({ slug: "my-own" }) },
    });
    renderApp({ path: "/admin/blog/new", modules: [blog], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "Ten years");
    const address = screen.getByRole("textbox", { name: "Address" });
    await userEvent.clear(address);
    await userEvent.type(address, "my-own");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "POST")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "POST") as Request)).toMatchObject({ slug: "my-own" });
  });

  it("keeps a field typed back to its saved value while the save waits, and asks about it", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full({ title: "A" }) },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        return patches === 1
          ? new Promise<Answer>((resolve) => {
              answer = resolve;
            })
          : { status: 200, body: full({ title: "A", version: 3 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(patches).toBe(1);
    });
    await userEvent.clear(title);
    await userEvent.type(title, "A");
    answer(problem(409, "blog.changed", { post: full({ title: "B", version: 2 }) }));

    // Theirs is B and yours is A again: that's a choice, not theirs by default.
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(title).toHaveValue("A");
  });

  it("keeps what's typed while the save waits through the conflict's choice", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        return patches === 1
          ? new Promise<Answer>((resolve) => {
              answer = resolve;
            })
          : { status: 200, body: full({ title: "My title", summary: "Typed while it waited.", version: 3 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(patches).toBe(1);
    });
    const summary = screen.getByRole("textbox", { name: "Summary" });
    await userEvent.clear(summary);
    await userEvent.type(summary, "Typed while it waited.");
    answer(problem(409, "blog.changed", { post: full({ title: "Their title", version: 2 }) }));

    await userEvent.click(await screen.findByRole("radio", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: /Save with these choices/ }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    const second = sent.filter((each) => each.method === "PATCH")[1] as Request;
    expect(await json(second)).toEqual({ version: 2, title: "My title", summary: "Typed while it waited." });
  });

  it("shows a post as live once its publish lands, even while it asks about a field", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/publish`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.click(screen.getByRole("button", { name: "Publish" }));
    // Typed while the publish is on its way, and someone else saved the title too.
    await userEvent.type(title, "!");
    answer({ status: 200, body: full({ title: "Their title", status: "published", published_at: "2026-11-22T12:00:00+00:00", version: 2 }) });
    expect(await screen.findByText("Their title")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back to the form" }));
    expect(await screen.findByText("Live. Saving changes the post on the site at once.")).toBeInTheDocument();
  });

  it("keeps All posts while a filter is on, with one category or none", async () => {
    routed({
      "GET /api/blog/categories": { status: 200, body: { items: [{ slug: "news", label: "News", posts: 2 }] } },
      "GET /api/blog/posts": { status: 200, body: { items: [card()], next_cursor: null } },
    });
    const { router } = renderApp({ path: "/blog?category=news", modules: [blog] });
    await userEvent.click(await screen.findByRole("button", { name: "All posts", pressed: false }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("");
    });
  });

  it("fixes the announcement's switches once a post has gone live", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ status: "published", published_at: "2026-11-20T12:00:00+00:00" }) } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    expect(await screen.findByRole("switch", { name: "Post it in Community" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Email it to subscribers" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Allow comments" })).toBeEnabled();
    expect(screen.getAllByText("Sent when it first went live.").length).toBe(2);
  });
});

// Pages closed these in 0.1.1 (CodeRabbit on #138); blog's editor had them too.
describe("the crossed saves pages closed (blog 0.1.3)", () => {
  it("still asks about a field typed back to its saved value when a retry meets another save", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full({ title: "A" }) },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        if (patches === 1) {
          return new Promise<Answer>((resolve) => {
            answer = resolve;
          });
        }
        // The retry meets a third save, which changed the title.
        if (patches === 2) return problem(409, "blog.changed", { post: full({ title: "C", allow_comments: false, version: 3 }) });
        return { status: 200, body: full({ title: "C", allow_comments: false, summary: "A decade of shows. More.", version: 4 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.type(screen.getByRole("textbox", { name: "Summary" }), " More.");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(patches).toBe(1);
    });
    await userEvent.clear(title);
    await userEvent.type(title, "A");
    // Someone else changed only Allow comments: no question, so the save goes again with the summary.
    answer(problem(409, "blog.changed", { post: full({ title: "A", allow_comments: false, version: 2 }) }));

    // Your A is still yours when the retry meets their C: a choice, not theirs by default.
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(title).toHaveValue("A");
    expect(patches).toBe(2);
  });

  it("still asks about a field typed back to its saved value after a choice, when the save meets another", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        if (patches === 1) {
          return new Promise<Answer>((resolve) => {
            answer = resolve;
          });
        }
        // The save with the choice meets a third save, which changed the summary.
        if (patches === 2) return problem(409, "blog.changed", { post: full({ title: "Their title", summary: "Their line.", version: 3 }) });
        return { status: 200, body: full({ title: "My title", summary: "Their line.", version: 4 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    const summary = screen.getByRole("textbox", { name: "Summary" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.type(summary, " More.");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);
    await waitFor(() => {
      expect(patches).toBe(1);
    });
    await userEvent.clear(summary);
    await userEvent.type(summary, "A decade of shows.");
    answer(problem(409, "blog.changed", { post: full({ title: "Their title", version: 2 }) }));

    await userEvent.click(await screen.findByRole("radio", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: /Save with these choices/ }));

    // Your summary, typed back, is still yours when theirs changes: asked, not taken.
    const asked = await screen.findByRole("group", { name: "Summary" });
    expect(within(asked).getByText("Their line.")).toBeInTheDocument();
    expect(patches).toBe(2);
    expect(summary).toHaveValue("A decade of shows.");
  });

  it("sends only your fields when a retry meets another save at once", async () => {
    let patches = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        // Someone turned comments off; then someone else changed the summary.
        if (patches === 1) return problem(409, "blog.changed", { post: full({ allow_comments: false, version: 2 }) });
        if (patches === 2) return problem(409, "blog.changed", { post: full({ allow_comments: false, summary: "Their line.", version: 3 }) });
        return { status: 200, body: full({ title: "My title", allow_comments: false, summary: "Their line.", version: 4 }) };
      },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save draft" })[0] as HTMLElement);

    await waitFor(() => {
      expect(patches).toBe(3);
    });
    const third = sent.filter((each) => each.method === "PATCH")[2] as Request;
    // Their Allow comments and their summary stay theirs: only the title, at the newest version.
    expect(await json(third)).toEqual({ version: 3, title: "My title" });
  });
});

describe("a slug from a title", () => {
  it.each([
    ["Don't stop the music!", "dont-stop-the-music"],
    ["Café Ñandú", "cafe-nandu"],
    ["Ga\u20d7ther a\u1dc4round", "gather-around"], // marks past the common ones, as the server drops them
    ["  --  ", ""],
  ])("spells %s as the server does", (title, made) => {
    expect(slugFor(title)).toBe(made);
  });
});

describe("versions and the trash (hook 15, decision 0134)", () => {
  const live = { status: "published", published_at: "2026-11-20T12:00:00+00:00" } as const;
  const VERSION = "51111111-1111-4111-8111-111111111111";
  const versions = {
    items: [
      { id: "52222222-2222-4222-8222-222222222222", number: 2, at: "2026-11-22T12:00:00+00:00", by: "Sam", too_big: false, now: true },
      { id: VERSION, number: 1, at: "2026-11-21T12:00:00+00:00", by: "Pat", too_big: false, now: false },
    ],
    live: true,
    next_cursor: null,
  };
  const older = {
    ...versions.items[1],
    live: true,
    changes: [{ key: "title", label: "Title", then: "Before", now: "Ten years" }],
  };

  it("offers a saved post's History, and none for a new one", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    const { router } = renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    expect(await screen.findByRole("button", { name: "History" })).toBeInTheDocument();
    await act(() => router.navigate("/admin/blog/new"));
    await screen.findByRole("heading", { level: 1, name: "New post" });
    expect(screen.queryByRole("button", { name: "History" })).toBeNull();
  });

  it("reads the post again once a version is back, the changes not saved gone", async () => {
    let back = false;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: full(back ? { ...live, title: "Before", version: 4 } : { ...live, version: 3 }) }),
      "GET /api/kernel/admin/revisions": { status: 200, body: versions },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: { status: 200, body: older },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        back = true;
        return { status: 200, body: { version: 4, left_out: ["the address /old"] } };
      },
      [`PATCH ${ONE}`]: { status: 200, body: full({ ...live, title: "After", version: 5 }) },
    });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.type(title, " and more");
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    expect(await within(one).findByText("You have changes that aren't saved")).toBeInTheDocument();
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));

    expect(await screen.findByText(/is back\. It came back without the address \/old\.$/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Before");
    });
    expect(screen.queryByText(/not saved$/)).toBeNull();
    const restore = sent.find((each) => each.url.endsWith("/restore")) as Request;
    expect(await json(restore)).toEqual({ version: 3 });

    // The next save goes from the version that came back.
    await userEvent.clear(screen.getByRole("textbox", { name: "Title" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "After");
    await userEvent.click(screen.getAllByRole("button", { name: "Update" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 4, title: "After" });
  });

  it("says a delete goes to Trash, what stops working, and undoes it from the note", async () => {
    const TRASHED = "61111111-1111-4111-8111-111111111111";
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full({ ...live, moves: ["a-decade"] }) },
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      [`DELETE ${ONE}`]: { status: 204 },
      "GET /api/kernel/admin/trash": { status: 200, body: { items: [{ id: TRASHED, type: "blog.post", label: "Post", title: "Ten years", by: "Pat", at: "2026-11-22T12:00:00+00:00", until: "2026-12-22T12:00:00+00:00" }], next_cursor: null } },
      [`POST /api/kernel/admin/trash/${TRASHED}/restore`]: { status: 200, body: { title: "Ten years", left_out: [], link: `/admin/blog/${ID}` } },
    });
    const { router } = renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Delete post" }));
    const asked = screen.getByRole("dialog", { name: "Delete Ten years?" });
    expect(within(asked).getByText("/blog/ten-years stops working at once, and so do the addresses it moved from. The post goes to Trash for 30 days, and can be brought back from there.")).toBeInTheDocument();
    await userEvent.click(within(asked).getByRole("button", { name: "Delete post" }));

    expect(await screen.findByText("“Ten years” moved to Trash.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/admin/blog");
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("“Ten years” is back, as a draft.")).toBeInTheDocument();
    const asks = new URL((sent.find((each) => each.url.includes("/api/kernel/admin/trash?")) as Request).url).searchParams;
    expect([asks.get("type"), asks.get("thing")]).toEqual(["blog.post", ID]);
    await userEvent.click(screen.getByRole("button", { name: "Open" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/blog/${ID}`);
    });
  });

  it("says nothing stops working for a draft", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ moves: ["a-decade"] }) } });
    renderApp({ path: `/admin/blog/${ID}`, modules: [blog], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Delete post" }));
    expect(screen.getByText("The post goes to Trash for 30 days, and can be brought back from there.")).toBeInTheDocument();
  });
});
