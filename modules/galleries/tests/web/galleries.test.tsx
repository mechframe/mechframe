/**
 * galleries' web (`dev plans/contracts/galleries.md` §2, §7): the list and an
 * album, a photo full screen by button, key, swipe, link and Back, and the
 * editor: eighty files in the order of their names, photos moved, captioned and
 * removed, and the words saved apart from them. Every answer comes from a fetch
 * that answers by method and path; the album's photos are kept by a small
 * stand-in for the server.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, SESSION_KEY } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";
import { uploadImage } from "@/modules/media/public";

import { countWords, dayWords, photoName, saidOf, type AdminAlbumPage, type AdminPhoto, type GalleryPhoto, type LiveAlbumPage } from "../../web/api";
import { body, changed, conflictOf, formOf, inOrder, merged, moved, problems, sameOrder, today } from "../../web/editing";
import galleries from "../../web/module.web";

// jsdom's form holds no file a request can read, so the library's upload is answered here by the file itself.
vi.mock(import("@/modules/media/public"), async (original) => ({ ...(await original()), uploadImage: vi.fn() }));

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request, path: string) => Answer | Promise<Answer>)>;

const ID = "11111111-1111-4111-8111-111111111111";
const LIST = "GET /api/galleries/admin/albums";
const ONE = `/api/galleries/admin/albums/${ID}`;
const PUBLIC = "GET /api/galleries/albums";
const LIBRARY = "/api/media/admin/images";

const uuid = (kind: number, number: number) => `${String(kind)}0000000-0000-4000-8000-${String(number).padStart(12, "0")}`;

function picture(number: number, alt: string | null = null) {
  const url = `https://files.test/media/${String(number)}.jpg`;
  return { id: uuid(5, number), url, srcset: `${url} 1200w`, width: number % 2 ? 1200 : 800, height: number % 2 ? 800 : 1200, alt, decorative: false };
}

function shown(number: number, over: Partial<GalleryPhoto> = {}): GalleryPhoto {
  return { id: uuid(2, number), number, caption: "", picture: picture(number), ...over };
}

function live(photos: GalleryPhoto[], over: Partial<LiveAlbumPage> = {}): LiveAlbumPage {
  return {
    id: ID,
    slug: "summer-show",
    title: "Summer show",
    date: "2026-07-04",
    place: "The barn",
    count: photos.length,
    cover: photos[0]?.picture ?? null,
    path: "/photos/summer-show",
    about: "Doors at seven.\n\nEverybody stayed.",
    credit: "Sam",
    photos: { items: photos, next_cursor: null },
    ...over,
  };
}

function admin(photos: AdminPhoto[], over: Partial<AdminAlbumPage> = {}): AdminAlbumPage {
  return {
    id: ID,
    slug: "summer-show",
    title: "Summer show",
    date: "2026-07-04",
    place: "",
    credit: "",
    about: "",
    count: photos.length,
    cover: photos[0]?.picture ?? null,
    cover_id: null,
    status: "draft",
    publish_at: null,
    published_at: null,
    version: 1,
    updated_at: "2026-07-05T12:00:00+00:00",
    path: null,
    photos,
    ...over,
  };
}

function photo(number: number, over: Partial<AdminPhoto> = {}): AdminPhoto {
  return { id: uuid(2, number), image_id: uuid(5, number), number, caption: "", picture: picture(number), ...over };
}

function problem(status: number, code: string, detail: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail, code, ...extra } };
}

function routed(answers: Answers) {
  const sent: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const json = request.headers.get("content-type")?.includes("json") ? ((await request.clone().json()) as unknown) : undefined;
      sent.push({ method: request.method, path: `${url.pathname}${url.search}`, body: json });
      const found = answers[`${request.method} ${url.pathname}`];
      if (!found) throw new TypeError("Failed to fetch");
      const answer = typeof found === "function" ? await found(request, url.pathname) : found;
      const type = answer.status >= 400 ? "application/problem+json" : "application/json";
      return new Response(answer.body === undefined ? null : JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": type } });
    }),
  );
  return sent;
}

/** An album's photos as the server keeps them, answering what the editor asks of them. */
function album(photos: AdminPhoto[], over: Partial<AdminAlbumPage> = {}) {
  const kept = { photos, cover: null as string | null };
  const numbered = () => {
    kept.photos = kept.photos.map((each, index) => ({ ...each, number: index + 1 }));
  };
  const answer = (already = 0): Answer => ({ status: 200, body: { photos: kept.photos, cover_id: kept.cover, updated_at: "2026-07-05T13:00:00+00:00", already } });
  const answers: Answers = {
    [`GET ${ONE}`]: () => ({ status: 200, body: admin(kept.photos, { cover_id: kept.cover, ...over }) }),
    [`POST ${ONE}/photos`]: async (request) => {
      const { image_ids: ids } = (await request.json()) as { image_ids: string[] };
      const fresh = ids.filter((id) => !kept.photos.some((each) => each.image_id === id));
      kept.photos = [...kept.photos, ...fresh.map((id) => ({ ...photo(Number(id.slice(-12))), id: uuid(3, Number(id.slice(-12))), image_id: id }))];
      numbered();
      return answer(ids.length - fresh.length);
    },
    [`POST ${ONE}/photos/move`]: async (request) => {
      const { ids, before } = (await request.json()) as { ids: string[]; before: string | null };
      kept.photos = moved(kept.photos, new Set(ids), before);
      return answer();
    },
    [`POST ${ONE}/photos/remove`]: async (request) => {
      const { ids } = (await request.json()) as { ids: string[] };
      kept.photos = kept.photos.filter((each) => !ids.includes(each.id));
      numbered();
      return answer();
    },
    [`PUT ${ONE}/cover`]: async (request) => {
      kept.cover = ((await request.json()) as { photo_id: string | null }).photo_id;
      return answer();
    },
  };
  for (const each of photos) {
    answers[`PATCH ${ONE}/photos/${each.id}`] = async (request) => {
      const { caption } = (await request.json()) as { caption: string };
      kept.photos = kept.photos.map((one) => (one.id === each.id ? { ...one, caption } : one));
      return answer();
    };
  }
  return { kept, answers };
}

const editor = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["galleries.album.manage", "media.image.upload", "media.image.manage"] });
const modules = [galleries];
const open = () => renderApp({ path: `/admin/galleries/${ID}`, session: editor, modules });
const names = () => within(screen.getByRole("list", { name: "Photos, in order" })).getAllByRole("button").map((each) => each.getAttribute("aria-label"));
const file = (name: string, size = 10) => new File([new Uint8Array(size)], name, { type: "image/jpeg" });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the helpers", () => {
  it("says a day, a count and a photo in words, never a file's name", () => {
    expect(dayWords("2026-07-04")).toBe("July 4, 2026");
    expect(dayWords("soon")).toBe("soon");
    expect([countWords(1), countWords(80)]).toEqual(["1 photo", "80 photos"]);
    expect(photoName(shown(12), 80)).toBe("Photo 12 of 80");
    expect(photoName(shown(12, { caption: "The crowd" }), 80)).toBe("The crowd");
    expect(photoName(shown(12, { caption: "The crowd", picture: picture(12, "Hands up in a dark room") }), 80)).toBe("Hands up in a dark room");
    expect(saidOf({ caption: "", picture: { ...picture(1, "Kept"), decorative: true } })).toBe("");
  });

  it("puts files in the order a camera numbers them", () => {
    expect(inOrder([file("IMG_10.jpg"), file("img_9.jpg"), file("IMG_100.jpg")]).map((each) => each.name)).toEqual(["img_9.jpg", "IMG_10.jpg", "IMG_100.jpg"]);
  });

  it("moves photos together, before another or to the end", () => {
    const four = [1, 2, 3, 4].map((number) => photo(number));
    const order = (photos: AdminPhoto[]) => photos.map((each) => Number(each.id.slice(-12)));
    expect(order(moved(four, new Set([uuid(2, 4), uuid(2, 2)]), uuid(2, 1)))).toEqual([2, 4, 1, 3]);
    expect(order(moved(four, new Set([uuid(2, 1)]), null))).toEqual([2, 3, 4, 1]);
    expect(moved(four, new Set([uuid(2, 1)]), null).map((each) => each.number)).toEqual([1, 2, 3, 4]);
    expect(sameOrder(moved(four, new Set([uuid(2, 1)]), "gone"), four)).toBe(true);
  });

  it("checks the words, sends what changed and merges what someone else saved", () => {
    const base = formOf(admin([]));
    expect(today(new Date("2026-07-04T23:30:00"))).toBe("2026-07-04");
    expect(problems(base)).toEqual({});
    expect(Object.keys(problems({ ...base, title: " ", date: "", slug: "Summer Show" }))).toEqual(["title", "date", "slug"]);
    const mine = { ...base, title: "Summer show, night one ", place: "The barn" };
    expect(changed(mine, base)).toEqual(["title", "place"]);
    expect(body(mine, changed(mine, base))).toEqual({ title: "Summer show, night one", place: "The barn" });
    const theirs = admin([], { title: "The summer show", credit: "Sam", version: 2 });
    expect(conflictOf("Someone saved it.", base, mine, theirs).conflicts.map((each) => each.field)).toEqual(["title"]);
    expect(merged(base, mine, theirs, new Set(["title"]))).toMatchObject({ title: "The summer show", place: "The barn", credit: "Sam" });
  });
});

describe("the site's pages", () => {
  it("lists the albums, each with its day, place and count, and more of them", async () => {
    const card = { ...live([shown(1)]), count: 80 };
    let page = 0;
    routed({ [PUBLIC]: () => ((page += 1) === 1 ? { status: 200, body: { items: [card], next_cursor: "a" } } : { status: 200, body: { items: [{ ...card, id: uuid(1, 2), title: "The workshop", place: "", count: 1 }], next_cursor: null } }) });
    renderApp({ path: "/photos", modules });
    const link = await screen.findByRole("link", { name: /Summer show/ });
    expect(link).toHaveAttribute("href", "/photos/summer-show");
    expect(link).toHaveTextContent("July 4, 2026 · The barn · 80 photos");
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: /The workshop/ })).toHaveTextContent("July 4, 2026 · 1 photo");
  });

  it("says when there's nothing yet, and when the list can't be read", async () => {
    routed({ [PUBLIC]: { status: 200, body: { items: [], next_cursor: null } } });
    const { unmount } = renderApp({ path: "/photos", modules });
    expect(await screen.findByText("Nothing here yet.")).toBeInTheDocument();
    unmount();
    routed({});
    renderApp({ path: "/photos", modules });
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("draws an album's words and its photos, each a button in words", async () => {
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1, { caption: "Doors" }), shown(2)]) } });
    renderApp({ path: "/photos/summer-show", modules });
    expect(await screen.findByRole("heading", { level: 1, name: "Summer show" })).toBeInTheDocument();
    expect(screen.getByText("Everybody stayed.")).toBeInTheDocument();
    expect(screen.getByText("Photos by Sam")).toBeInTheDocument();
    const photos = within(screen.getByRole("list", { name: "Photos in Summer show" })).getAllByRole("button");
    expect(photos.map((each) => each.getAttribute("aria-label"))).toEqual(["Doors", "Photo 2 of 2"]);
    expect(screen.getByRole("link", { name: "All the albums" })).toHaveAttribute("href", "/photos");
  });

  it("answers an address with no album as a page that isn't there", async () => {
    routed({ [`${PUBLIC}/gone`]: problem(404, "galleries.album_not_found", "There's no album here.") });
    renderApp({ path: "/photos/gone", modules });
    expect(await screen.findByRole("heading", { name: /not found|isn.t here|couldn.t find/i })).toBeInTheDocument();
  });

  it("opens a photo full screen at its own address, moves by key and button, and gives the focus back", async () => {
    const user = userEvent.setup();
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2, { caption: "The crowd" }), shown(3)]) } });
    const { router } = renderApp({ path: "/photos/summer-show", modules });
    await user.click(await screen.findByRole("button", { name: "Photo 1 of 3" }));
    const viewer = await screen.findByRole("dialog", { name: "Summer show" });
    expect(router.state.location.search).toBe(`?photo=${uuid(2, 1)}`);
    expect(within(viewer).getByText("1 of 3")).toBeInTheDocument();
    expect(within(viewer).getByRole("button", { name: "Previous" })).toHaveAttribute("aria-disabled", "true");

    await user.click(within(viewer).getByRole("button", { name: "Next" }));
    expect(within(viewer).getByRole("img", { name: "The crowd" })).toBeInTheDocument();
    expect(within(viewer).getByRole("status")).toHaveTextContent("The crowd, 2 of 3");
    await user.keyboard("{ArrowRight}");
    expect(within(viewer).getByText("3 of 3")).toBeInTheDocument();
    await user.keyboard("{ArrowRight}{Home}");
    expect(within(viewer).getByText("1 of 3")).toBeInTheDocument();
    await user.keyboard("{End}{ArrowLeft}");
    expect(within(viewer).getByText("2 of 3")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(router.state.location.search).toBe("");
    expect(screen.getByRole("button", { name: "The crowd" })).toHaveFocus();
  });

  it("goes by swipe, sideways and far enough", async () => {
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)]) } });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 1)}`, modules });
    const swipe = (x: number, y: number) => {
      const image = within(screen.getByRole("dialog")).getByRole("img");
      const at = { pointerId: 7, pointerType: "touch", isPrimary: true };
      fireEvent.pointerDown(image, { ...at, clientX: 300, clientY: 300 });
      fireEvent.pointerMove(image, { ...at, clientX: 300 + x / 2, clientY: 300 });
      fireEvent.pointerUp(image, { ...at, clientX: 300 + x, clientY: 300 + y });
    };
    await screen.findByText("1 of 2");
    swipe(-20, 0);
    swipe(-80, 200);
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    swipe(-80, 10);
    expect(await screen.findByText("2 of 2")).toBeInTheDocument();
    swipe(80, 0);
    expect(await screen.findByText("1 of 2")).toBeInTheDocument();
  });

  it("opens a link to a photo past the first page, and closes without leaving the album", async () => {
    const more = [3, 4].map((number) => shown(number));
    const sent = routed({
      [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)], { count: 4, photos: { items: [shown(1), shown(2)], next_cursor: "2" } }) },
      [`${PUBLIC}/summer-show/photos`]: { status: 200, body: { items: more, next_cursor: null } },
    });
    const { router } = renderApp({ path: `/photos/summer-show?photo=${uuid(2, 4)}`, modules });
    expect(await screen.findByText("4 of 4")).toBeInTheDocument();
    expect(sent.filter((each) => each.path.includes("/photos?"))).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(router.state.location.search).toBe("");
    });
    expect(router.state.location.pathname).toBe("/photos/summer-show");
  });

  it("doesn't drag the photo along a swipe for someone who asked for less motion", async () => {
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)]) } });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 1)}`, modules });
    await screen.findByText("1 of 2");
    const image = within(screen.getByRole("dialog")).getByRole("img");
    const at = { pointerId: 7, pointerType: "touch", isPrimary: true, clientY: 300 };
    const begin = () => {
      fireEvent.pointerDown(image, { ...at, clientX: 300 });
      fireEvent.pointerMove(image, { ...at, clientX: 220 });
    };
    begin();
    expect(image).toHaveStyle({ transform: "translateX(-80px)" });
    fireEvent.pointerCancel(image, at);
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduced-motion"), addEventListener: vi.fn(), removeEventListener: vi.fn() }));
    begin();
    expect(image.style.transform).toBe("");
    fireEvent.pointerUp(image, { ...at, clientX: 220 });
    expect(await screen.findByText("2 of 2")).toBeInTheDocument();
  });

  it("keeps to a link's photo when Next is pressed before it's read", async () => {
    let answer: () => void = () => undefined;
    const waits = new Promise<void>((resolve) => {
      answer = resolve;
    });
    routed({
      [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)], { count: 4, photos: { items: [shown(1), shown(2)], next_cursor: "2" } }) },
      [`${PUBLIC}/summer-show/photos`]: async () => {
        await waits;
        return { status: 200, body: { items: [shown(3), shown(4)], next_cursor: null } };
      },
    });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 3)}`, modules });
    const next = await screen.findByRole("button", { name: "Next" });
    expect(next).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(next);
    answer();
    expect(await screen.findByText("3 of 4")).toBeInTheDocument();
  });

  it("goes to the album's last photo with End, however many are still to be read", async () => {
    const user = userEvent.setup();
    const pages = [
      { items: [shown(3), shown(4)], next_cursor: "4" },
      { items: [shown(5)], next_cursor: null },
    ];
    let reads = 0;
    routed({
      [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)], { count: 5, photos: { items: [shown(1), shown(2)], next_cursor: "2" } }) },
      // The first read, asked for ahead of time, is the one that fails.
      [`${PUBLIC}/summer-show/photos`]: () => ((reads += 1) === 1 ? problem(500, "kernel.failed", "That didn't work.") : { status: 200, body: pages[reads - 2] }),
    });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 1)}`, modules });
    expect(await screen.findByText("1 of 5")).toBeInTheDocument();
    await within(await screen.findByRole("dialog")).findByRole("button", { name: "Try again" });
    expect(reads).toBe(1);
    await user.keyboard("{End}");
    expect(await screen.findByText("5 of 5")).toBeInTheDocument();
    expect(reads).toBe(3);
  });

  it("stays on the photo when End's next ones don't come, and asks no more by itself", async () => {
    const user = userEvent.setup();
    let reads = 0;
    routed({
      [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1), shown(2)], { count: 5, photos: { items: [shown(1), shown(2)], next_cursor: "2" } }) },
      [`${PUBLIC}/summer-show/photos`]: () => ((reads += 1), problem(500, "kernel.failed", "That didn't work.")),
    });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 1)}`, modules });
    await within(await screen.findByRole("dialog")).findByRole("button", { name: "Try again" });
    await user.keyboard("{End}");
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(reads).toBe(2);
    expect(screen.getByText("1 of 5")).toBeInTheDocument();
  });

  it("drops a link to a photo that has left the album", async () => {
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1)]) } });
    const { router } = renderApp({ path: `/photos/summer-show?photo=${uuid(2, 9)}`, modules });
    await screen.findByRole("button", { name: "Photo 1 of 1" });
    await waitFor(() => {
      expect(router.state.location.search).toBe("");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps the photos it has when the next ones don't come", async () => {
    let tries = 0;
    routed({
      [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1)], { count: 2, photos: { items: [shown(1)], next_cursor: "1" } }) },
      [`${PUBLIC}/summer-show/photos`]: () => ((tries += 1) === 1 ? problem(500, "kernel.failed", "That didn't work.") : { status: 200, body: { items: [shown(2)], next_cursor: null } }),
    });
    renderApp({ path: "/photos/summer-show", modules });
    await userEvent.click(await screen.findByRole("button", { name: "Show more photos" }));
    const again = await screen.findByRole("button", { name: "Try again" });
    expect(screen.getByRole("button", { name: "Photo 1 of 2" })).toBeInTheDocument();
    await userEvent.click(again);
    expect(await screen.findByRole("button", { name: "Photo 2 of 2" })).toBeInTheDocument();
  });

  it("copies the link to a photo", async () => {
    const user = userEvent.setup();
    routed({ [`${PUBLIC}/summer-show`]: { status: 200, body: live([shown(1)]) } });
    renderApp({ path: `/photos/summer-show?photo=${uuid(2, 1)}`, modules });
    await user.click(await screen.findByRole("button", { name: "Copy link" }));
    expect(await screen.findByText("The link to this photo is copied.")).toBeInTheDocument();
  });
});

describe("Content › Photo albums", () => {
  it("lists every album with how it stands, and searches", async () => {
    const sent = routed({ [LIST]: { status: 200, body: { items: [admin([photo(1)]), admin([], { id: uuid(1, 2), title: "Next week", status: "scheduled" })], next_cursor: null } } });
    renderApp({ path: "/admin/galleries", session: editor, modules });
    const row = (await screen.findByRole("rowheader", { name: "Next week" })).closest("tr");
    if (!row) throw new Error("The album has no row.");
    expect(row).toHaveTextContent("Scheduled");
    expect(row).toHaveTextContent("None yet");
    expect(screen.getByRole("link", { name: "Edit Summer show" })).toHaveAttribute("href", `/admin/galleries/${ID}`);
    await userEvent.type(screen.getByRole("searchbox", { name: "Search albums" }), "barn{Enter}");
    await waitFor(() => {
      expect(sent.at(-1)?.path).toBe("/api/galleries/admin/albums?q=barn");
    });
  });

  it("asks for a title and a day alone, then opens the album", async () => {
    const user = userEvent.setup();
    const server = album([]);
    const sent = routed({ ...server.answers, [LIST]: { status: 200, body: { items: [], next_cursor: null } }, "POST /api/galleries/admin/albums": { status: 201, body: admin([]) } });
    const { router } = renderApp({ path: "/admin/galleries", session: editor, modules });
    expect(await screen.findByText("No albums yet. Add an album starts the first.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add an album" }));
    const dialog = screen.getByRole("dialog", { name: "Add an album" });
    await user.click(within(dialog).getByRole("button", { name: "Add" }));
    expect(within(dialog).getByText("An album needs a title.")).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Title"), "Summer show");
    fireEvent.change(within(dialog).getByLabelText("Date"), { target: { value: "2026-07-04" } });
    await user.click(within(dialog).getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Summer show" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/admin/galleries/${ID}`);
    expect(sent.find((each) => each.method === "POST")?.body).toEqual({ title: "Summer show", date: "2026-07-04" });
  });
});

describe("photos going up", () => {
  /** The library's upload, each answered when the test says; `images` numbers them by name. */
  function library() {
    const waiting = new Map<string, { resolve: (image: never) => void; reject: (why: Error) => void }>();
    let most = 0;
    vi.mocked(uploadImage).mockImplementation(
      ({ name }) =>
        new Promise((resolve, reject) => {
          waiting.set(name, { resolve: resolve, reject });
          most = Math.max(most, waiting.size);
        }),
    );
    return {
      most: () => most,
      land: async (name: string, refused?: Answer) => {
        await waitFor(() => {
          expect([...waiting.keys()]).toContain(name);
        });
        const answer = waiting.get(name);
        waiting.delete(name);
        await act(async () => {
          if (refused) answer?.reject(new ApiProblem(refused.body as never));
          else answer?.resolve({ ...picture(Number(/\d+/.exec(name)?.[0])), filename: name, version: 1 } as never);
          await Promise.resolve();
        });
      },
    };
  }

  it("sends two at a time and lands them in the order of their names, whichever is up first", async () => {
    const server = album([photo(90)]);
    const up = library();
    const sent = routed({ ...server.answers });
    open();
    const input = await screen.findByLabelText("Photos to upload");
    await userEvent.upload(input, [file("IMG_12.jpg"), file("IMG_9.jpg"), file("IMG_10.jpg"), file("IMG_11.jpg")]);
    expect(await screen.findByText("0 of 4 are up.")).toBeInTheDocument();
    // The second is up first: it waits for the one before it.
    await up.land("IMG_10.jpg");
    await up.land("IMG_11.jpg");
    expect(sent.some((each) => each.path.endsWith("/photos"))).toBe(false);
    await up.land("IMG_9.jpg");
    expect(await screen.findByText("3 of 4 are up.")).toBeInTheDocument();
    await up.land("IMG_12.jpg");
    expect(await screen.findByText("All 4 are up.")).toBeInTheDocument();
    expect(up.most()).toBe(2);
    expect(server.kept.photos.map((each) => Number(each.image_id.slice(-12)))).toEqual([90, 9, 10, 11, 12]);
    expect(names()).toHaveLength(5);
  });

  it("names a file that's refused, lands the rest, and sends one that dropped again", async () => {
    const server = album([]);
    const up = library();
    routed({ ...server.answers });
    open();
    const big = file("IMG_1.jpg");
    Object.defineProperty(big, "size", { value: 16 * 1024 * 1024 });
    await userEvent.upload(await screen.findByLabelText("Photos to upload"), [big, file("IMG_2.jpg"), file("IMG_3.jpg"), file("IMG_4.jpg")]);
    await up.land("IMG_2.jpg", problem(422, "media.not_an_image", "That isn't an image this site can use."));
    await up.land("IMG_3.jpg", problem(503, "kernel.failed", "The library is busy. Try again."));
    await up.land("IMG_4.jpg");
    const failed = await screen.findByRole("list", { name: "Photos that didn't go up" });
    await waitFor(() => {
      expect(within(failed).getAllByRole("listitem").map((each) => each.textContent)).toEqual([
        expect.stringMatching(/^IMG_1\.jpg That file is over 15 MB/),
        expect.stringMatching(/^IMG_2\.jpg That isn't an image/),
        expect.stringMatching(/^IMG_3\.jpg The library is busy/),
      ]);
    });
    expect(screen.getByText("The photo is up.")).toBeInTheDocument();
    // What would be refused again has nothing to try.
    expect(screen.queryByRole("button", { name: "Try again: IMG_2.jpg" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again: IMG_3.jpg" }));
    await up.land("IMG_3.jpg");
    expect(await screen.findByText("All 2 are up.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Leave it out: IMG_1.jpg" }));
    await userEvent.click(screen.getByRole("button", { name: "Leave it out: IMG_2.jpg" }));
    expect(screen.queryByRole("list", { name: "Photos that didn't go up" })).not.toBeInTheDocument();
  });

  it("goes on while another admin page is open, asks before the tab is closed, and stops when told", async () => {
    const server = album([]);
    const up = library();
    routed({ ...server.answers, [LIST]: { status: 200, body: { items: [], next_cursor: null } } });
    const { router } = open();
    await userEvent.upload(await screen.findByLabelText("Photos to upload"), [1, 2, 3, 4, 5].map((number) => file(`IMG_${String(number)}.jpg`)));
    await act(() => router.navigate("/admin/galleries"));
    await up.land("IMG_1.jpg");
    await up.land("IMG_2.jpg");
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    await act(() => router.navigate(`/admin/galleries/${ID}`));
    expect(await screen.findByText("2 of 5 are up.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Stop the rest" }));
    await up.land("IMG_3.jpg");
    await up.land("IMG_4.jpg");
    expect(await screen.findByText("All 4 are up.")).toBeInTheDocument();
    const after = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
  });

  it("forgets the files once another account is signed in: it neither sees them nor sends them", async () => {
    const server = album([]);
    const up = library();
    const sent = routed({ ...server.answers });
    const { queryClient } = open();
    await userEvent.upload(await screen.findByLabelText("Photos to upload"), [1, 2, 3, 4].map((number) => file(`IMG_${String(number)}.jpg`)));
    await up.land("IMG_1.jpg", problem(503, "kernel.failed", "The library is busy. Try again."));
    expect(await screen.findByRole("button", { name: "Try again: IMG_1.jpg" })).toBeInTheDocument();
    vi.mocked(uploadImage).mockClear();
    act(() => {
      queryClient.setQueryData(SESSION_KEY, { ...editor, id: uuid(9, 2) });
    });
    await waitFor(() => {
      expect(screen.queryByRole("list", { name: "Photos that didn't go up" })).not.toBeInTheDocument();
    });
    await up.land("IMG_2.jpg");
    await up.land("IMG_3.jpg");
    expect(uploadImage).not.toHaveBeenCalled();
    expect(sent.some((each) => each.method === "POST")).toBe(false);
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(false);
  });

  it("says when a file was in the album already", async () => {
    const server = album([photo(1), photo(2)]);
    const up = library();
    routed(server.answers);
    open();
    await userEvent.upload(await screen.findByLabelText("Photos to upload"), [file("IMG_2.jpg"), file("IMG_3.jpg")]);
    await up.land("IMG_2.jpg");
    await up.land("IMG_3.jpg");
    expect(await screen.findByText("All 2 are up. 1 was in the album already.")).toBeInTheDocument();
    expect(names()).toHaveLength(3);
  });

  it("says when more were picked than the album has room for", async () => {
    const server = album([]);
    routed(server.answers);
    open();
    const many = Array.from({ length: 501 }, (_, index) => file(`${String(index)}.jpg`));
    fireEvent.change(await screen.findByLabelText("Photos to upload"), { target: { files: many } });
    expect(await screen.findByText("An album holds 500 photos, and this one has room for 500 more. You picked 501.")).toBeInTheDocument();
  });

  it("takes files dropped on the card", async () => {
    const server = album([]);
    const up = library();
    routed({ ...server.answers });
    open();
    const card = (await screen.findByText(/No photos yet/)).parentElement;
    if (!card) throw new Error("The card isn't there.");
    const dataTransfer = { types: ["Files"], files: [file("IMG_1.jpg")] };
    fireEvent.dragOver(card, { dataTransfer });
    fireEvent.drop(card, { dataTransfer });
    await up.land("IMG_1.jpg");
    expect(await screen.findByText("The photo is up.")).toBeInTheDocument();
  });
});

describe("an album's photos", () => {
  it("moves and removes the ones ticked, a run of them with Shift", async () => {
    const user = userEvent.setup();
    const server = album([1, 2, 3, 4, 5].map((number) => photo(number, { caption: `c${String(number)}` })));
    routed(server.answers);
    open();
    await user.click(await screen.findByRole("checkbox", { name: "Select photo 3" }));
    await user.keyboard("{Shift>}");
    await user.click(screen.getByRole("checkbox", { name: "Select photo 5" }));
    await user.keyboard("{/Shift}");
    expect(screen.getByText("3 photos selected")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Move to the start" }));
    await waitFor(() => {
      expect(server.kept.photos.map((each) => each.caption)).toEqual(["c3", "c4", "c5", "c1", "c2"]);
    });
    expect(names()[0]).toBe("Photo 1, the cover: c3");
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("3 photos taken off the album. The library still has them.")).toBeInTheDocument();
    expect(names()).toEqual(["Photo 1, the cover: c1", "Photo 2: c2"]);
    expect(screen.queryByText(/selected/)).not.toBeInTheDocument();
  });

  it("drags a photo to its place", async () => {
    const server = album([1, 2, 3].map((number) => photo(number, { caption: `c${String(number)}` })));
    routed(server.answers);
    open();
    const tiles = within(await screen.findByRole("list", { name: "Photos, in order" })).getAllByRole("listitem");
    const [first, , third] = tiles;
    if (!first || !third) throw new Error("The tiles aren't there.");
    const dataTransfer = { types: ["text/plain"], setData: vi.fn(), effectAllowed: "" };
    fireEvent.dragStart(first, { dataTransfer });
    // jsdom lays nothing out: every tile is at 0, so a pointer at 1 is past its middle.
    fireEvent.dragOver(third, { dataTransfer, clientX: 1 });
    fireEvent.drop(third, { dataTransfer });
    await waitFor(() => {
      expect(server.kept.photos.map((each) => each.caption)).toEqual(["c2", "c3", "c1"]);
    });
  });

  it("puts the photos back when a move is refused", async () => {
    const server = album([1, 2].map((number) => photo(number, { caption: `c${String(number)}` })));
    routed({ ...server.answers, [`POST ${ONE}/photos/move`]: problem(500, "kernel.failed", "That didn't work.") });
    open();
    await userEvent.click(await screen.findByRole("checkbox", { name: "Select photo 2" }));
    await userEvent.click(screen.getByRole("button", { name: "Move to the start" }));
    expect(await screen.findByText("That didn't work.")).toBeInTheDocument();
    await waitFor(() => {
      expect(names()).toEqual(["Photo 1, the cover: c1", "Photo 2: c2"]);
    });
  });

  it("captions one after another without closing, with the alt text the library keeps", async () => {
    const user = userEvent.setup();
    const server = album([photo(1), photo(2), photo(3, { caption: "Kept" })]);
    const image = (number: number): Answer => ({ status: 200, body: { ...picture(number), filename: "x.jpg", version: 4 } });
    const sent = routed({
      ...server.answers,
      [`GET ${LIBRARY}/${uuid(5, 1)}`]: image(1),
      [`GET ${LIBRARY}/${uuid(5, 2)}`]: image(2),
      [`PATCH ${LIBRARY}/${uuid(5, 1)}`]: () => {
        // The album's photos read their alt text from the library.
        server.kept.photos = server.kept.photos.map((each) => (each.number === 1 ? { ...each, picture: picture(1, "Hands up") } : each));
        return { status: 200, body: { ...picture(1, "Hands up"), filename: "x.jpg", version: 5 } };
      },
    });
    open();
    expect(await screen.findByText("2 photos have no words")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Write them" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Photo 1 of 3" })).toHaveFocus();
    await user.type(within(dialog).getByLabelText("Alt text"), "Hands up");
    await user.type(within(dialog).getByLabelText("Caption"), "The first song{Enter}");
    expect(await within(dialog).findByRole("heading", { name: "Photo 2 of 3" })).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Caption")).toHaveFocus();
    expect(server.kept.photos[0]?.caption).toBe("The first song");
    expect(sent.find((each) => each.method === "PATCH" && each.path.startsWith(LIBRARY))?.body).toEqual({ version: 4, alt: "Hands up", decorative: false });
    await user.type(within(dialog).getByLabelText("Caption"), "The second");
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(server.kept.photos[1]?.caption).toBe("The second");
    expect(screen.queryByText(/no words/)).not.toBeInTheDocument();
    expect(names()).toEqual(["Photo 1, the cover: Hands up", "Photo 2: The second", "Photo 3: Kept"]);
  });

  it("asks before writing over alt text someone else wrote meanwhile", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" })]);
    let reads = 0;
    let saves = 0;
    routed({
      ...server.answers,
      [`GET ${LIBRARY}/${uuid(5, 1)}`]: () => ({ status: 200, body: { ...picture(1, (reads += 1) === 1 ? null : "Theirs"), filename: "x.jpg", version: reads } }),
      [`PATCH ${LIBRARY}/${uuid(5, 1)}`]: () => ((saves += 1) === 1 ? problem(409, "media.changed", "Someone changed this image.") : { status: 200, body: { ...picture(1, "Mine"), filename: "x.jpg", version: 9 } }),
    });
    open();
    await user.click(await screen.findByRole("button", { name: "Photo 1, the cover: c1" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Alt text"), "Mine");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else wrote other alt text meanwhile: “Theirs”. Save again to use yours.");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    await waitFor(() => {
      expect(names()).toEqual(["Photo 1, the cover: Mine"]);
    });
  });

  it("asks too when the library's words were newer than the album's before anything was typed", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" })]);
    const sent = routed({
      ...server.answers,
      [`GET ${LIBRARY}/${uuid(5, 1)}`]: { status: 200, body: { ...picture(1, "Theirs"), filename: "x.jpg", version: 7 } },
      [`PATCH ${LIBRARY}/${uuid(5, 1)}`]: { status: 200, body: { ...picture(1, "Mine"), filename: "x.jpg", version: 8 } },
    });
    const saves = () => sent.filter((each) => each.method === "PATCH" && each.path.startsWith(LIBRARY));
    open();
    await user.click(await screen.findByRole("button", { name: "Photo 1, the cover: c1" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Alt text"), "Mine");
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else wrote other alt text meanwhile: “Theirs”. Save again to use yours.");
    expect(saves()).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    await waitFor(() => {
      expect(saves()).toHaveLength(1);
    });
  });

  it("stays open with the words when they don't save, and closes without them when told", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" })]);
    routed({ ...server.answers, [`PATCH ${ONE}/photos/${uuid(2, 1)}`]: problem(500, "kernel.failed", "That didn't work."), [`GET ${LIBRARY}/${uuid(5, 1)}`]: { status: 200, body: { ...picture(1), filename: "x.jpg", version: 1 } } });
    open();
    await user.click(await screen.findByRole("button", { name: "Photo 1, the cover: c1" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Caption"), " more");
    await user.keyboard("{Escape}");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("That didn't work.");
    expect(within(dialog).getByLabelText("Caption")).toHaveValue("c1 more");
    await user.click(within(dialog).getByRole("button", { name: "Close without saving" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("holds the words still while they save, as what's typed then would be lost", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" }), photo(2, { caption: "c2" })]);
    let through: () => void = () => undefined;
    const saved = server.answers[`PATCH ${ONE}/photos/${uuid(2, 1)}`] as (request: Request) => Promise<Answer>;
    routed({
      ...server.answers,
      [`GET ${LIBRARY}/${uuid(5, 1)}`]: { status: 200, body: { ...picture(1), filename: "x.jpg", version: 1 } },
      [`PATCH ${ONE}/photos/${uuid(2, 1)}`]: async (request) => {
        await new Promise<void>((resolve) => {
          through = resolve;
        });
        return saved(request);
      },
    });
    open();
    await user.click(await screen.findByRole("button", { name: "Photo 1, the cover: c1" }));
    const dialog = screen.getByRole("dialog");
    const caption = within(dialog).getByLabelText("Caption");
    await user.type(caption, " more{Enter}");
    expect(caption).toHaveAttribute("readonly");
    expect(within(dialog).getByLabelText("Alt text")).toHaveAttribute("readonly");
    expect(caption).toHaveFocus();
    await user.type(caption, " and more");
    expect(caption).toHaveValue("c1 more");
    through();
    expect(await within(dialog).findByRole("heading", { name: "Photo 2 of 2" })).toBeInTheDocument();
    expect(caption).not.toHaveAttribute("readonly");
    expect(server.kept.photos[0]?.caption).toBe("c1 more");
  });

  it("keeps what's typed about a photo when taking it off is refused", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" }), photo(2, { caption: "c2" })]);
    routed({ ...server.answers, [`POST ${ONE}/photos/remove`]: problem(422, "galleries.last_photos", "An album on the site keeps at least one photo.") });
    open();
    await user.click(await screen.findByRole("button", { name: "Photo 1, the cover: c1" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Caption"), " more");
    await user.click(within(dialog).getByRole("button", { name: "Remove from the album" }));
    expect(await screen.findByText("An album on the site keeps at least one photo.")).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).getByLabelText("Caption")).toHaveValue("c1 more");
  });

  it("makes a photo the cover, moves it and takes it off, from the photo itself", async () => {
    const user = userEvent.setup();
    const server = album([1, 2, 3].map((number) => photo(number, { caption: `c${String(number)}` })));
    routed({ ...server.answers });
    renderApp({ path: `/admin/galleries/${ID}`, session: testUser({ ...editor, permissions: ["galleries.album.manage"] }), modules });
    // Someone who may not upload may not read the library either: no way in from here, and no alt text.
    const second = await screen.findByRole("button", { name: "Photo 2: c2" });
    expect(screen.queryByRole("button", { name: "Upload photos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "From the library" })).not.toBeInTheDocument();
    await user.click(second);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).queryByLabelText("Alt text")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Make it the cover" }));
    expect(await within(dialog).findByText("This is the album's cover.")).toBeInTheDocument();
    expect(server.kept.cover).toBe(uuid(2, 2));
    await user.click(within(dialog).getByRole("button", { name: "Use the first photo as the cover" }));
    expect(await within(dialog).findByRole("button", { name: "Make it the cover" })).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Move earlier" }));
    expect(await within(dialog).findByRole("heading", { name: "Photo 1 of 3" })).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Move later" }));
    expect(await within(dialog).findByRole("heading", { name: "Photo 2 of 3" })).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Remove from the album" }));
    expect(await within(dialog).findByRole("heading", { name: "Photo 2 of 2" })).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Caption")).toHaveValue("c3");
    expect(server.kept.photos.map((each) => each.caption)).toEqual(["c1", "c3"]);
  });
});

describe("an album's words", () => {
  it("saves them apart from the photos, publishes, and moves to Trash", async () => {
    const user = userEvent.setup();
    const server = album([photo(1, { caption: "c1" })]);
    // As the server answers a save: the words, without the photos.
    const now: Partial<AdminAlbumPage> = admin([]);
    delete now.photos;
    const sent = routed({
      ...server.answers,
      [LIST]: { status: 200, body: { items: [], next_cursor: null } },
      [`PATCH ${ONE}`]: { status: 200, body: { ...now, place: "The barn", version: 2 } },
      [`POST ${ONE}/publish`]: { status: 200, body: { ...now, place: "The barn", version: 3, status: "published", path: "/photos/summer-show" } },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = open();
    await user.type(await screen.findByLabelText("Place"), "The barn");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(sent.find((each) => each.method === "PATCH")?.body).toEqual({ version: 1, place: "The barn" });
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(await screen.findByRole("link", { name: "View on the site" })).toHaveAttribute("href", "/photos/summer-show");
    // The answer has the words alone: the photos on the page stay.
    expect(names()).toEqual(["Photo 1, the cover: c1"]);
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog", { name: "Delete Summer show?" })).toHaveTextContent("The album goes to Trash for 30 days");
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/galleries");
    });
  });

  it("says why an empty album can't go live, and marks what needs fixing", async () => {
    const user = userEvent.setup();
    const server = album([]);
    routed({ ...server.answers, [`POST ${ONE}/publish`]: problem(422, "galleries.no_photos", "An album needs a photo before it can go live.") });
    open();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    expect(await screen.findByText("An album needs a photo before it can go live.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Title"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("An album needs a title.")).toBeInTheDocument();
  });

  it("asks which to keep when someone else saved the same words first", async () => {
    const user = userEvent.setup();
    const server = album([photo(1)]);
    const theirs = admin([], { title: "Their title", version: 2 });
    let saves = 0;
    const sent = routed({
      ...server.answers,
      [`PATCH ${ONE}`]: () => ((saves += 1) === 1 ? problem(409, "galleries.changed", "Someone saved this album since you opened it.", { album: theirs }) : { status: 200, body: { ...theirs, title: "My title", version: 3 } }),
    });
    open();
    const title = await screen.findByLabelText("Title");
    await user.clear(title);
    await user.type(title, "My title");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Someone saved this album since you opened it/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Keep mine" }));
    await user.click(screen.getByRole("button", { name: "Save with these choices" }));
    await waitFor(() => {
      expect(sent.filter((each) => each.method === "PATCH").at(-1)?.body).toEqual({ version: 2, title: "My title" });
    });
  });
});
