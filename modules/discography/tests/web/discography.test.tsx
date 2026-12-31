/**
 * discography's web (`dev plans/contracts/discography.md`): the library, a
 * release and a track on the site, and the admin's Albums, album editor, Tracks
 * and Credits boards; and Bandcamp's own player on them (0.1.5,
 * `dev plans/contracts/bandcamp-player.md` §7). Every answer comes from a fetch that answers by method and
 * path.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CONSENT_COOKIE } from "@/kernel";
import { renderApp, testUser } from "@/kernel/testing";

import type { AdminPerson, AdminRelease, AdminTrack, FullRelease, FullTrack, LiveRelease, LiveTrack, ReleaseCard, TrackAudio } from "../../web/api";
import { audioWords, clock, msOf, trackState } from "../../web/api";
import { changed, mineOf, movedTrack, releaseBody, releaseFormOf, same } from "../../web/editing";
import discography from "../../web/module.web";
import { playsWords } from "../../web/widgets/PlaysCard";
import { Bucket, TICKET, UPLOADS, fakeBucket, put, ticket } from "./bucket";

// An upload outlives its page and holds the tab: one a test leaves going would hold it in the next test too.
const holds = vi.hoisted(() => new Set<(holds: boolean) => void>());
vi.mock("../../web/tab", async (original) => {
  const real = await original<{ tabHold: () => (holds: boolean) => void }>();
  return {
    tabHold: () => {
      const hold = real.tabHold();
      holds.add(hold);
      return hold;
    },
  };
});

type Answer = { status: number; body?: unknown };
type Answers = Record<string, Answer | ((request: Request) => Answer | Promise<Answer>)>;

const ID = "11111111-1111-4111-8111-111111111111";
const ONE = `/api/discography/admin/releases/${ID}`;
const T1 = "21111111-1111-4111-8111-111111111111";
const T2 = "31111111-1111-4111-8111-111111111111";
const ARTIST = "41111111-1111-4111-8111-111111111111";
const PRODUCER = "51111111-1111-4111-8111-111111111111";
const ROLES = {
  items: [
    { id: ARTIST, name: "Artist", credits: 2 },
    { id: PRODUCER, name: "Produced by", credits: 0 },
  ],
};
const FILES = "https://files.mechframe.test/discography/stream";

function routed(answers: Answers) {
  const sent: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      sent.push(request.clone());
      const all: Answers = {
        "GET /api/discography/admin/roles": { status: 200, body: ROLES },
        "GET /api/discography/links": { status: 200, body: { items: [] } },
        [`POST ${UPLOADS}`]: { status: 201, body: ticket() },
        [`DELETE ${UPLOADS}/${TICKET}`]: { status: 204 },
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

/** An answer the test gives when it's ready to. */
function later() {
  let give: (answer: Answer) => void = () => undefined;
  const answer = new Promise<Answer>((resolve) => {
    give = resolve;
  });
  return { answer: () => answer, give };
}

beforeEach(fakeBucket);

afterEach(() => {
  for (const hold of holds) hold(false);
  holds.clear();
  vi.unstubAllGlobals();
});

function problem(status: number, code: string, extra: Record<string, unknown> = {}): Answer {
  return { status, body: { type: `urn:mechframe:problem:${code}`, title: "Refused", status, detail: "Refused.", code, ...extra } };
}

async function json(request: Request): Promise<Record<string, unknown>> {
  return (await request.json()) as Record<string, unknown>;
}

function audio(overrides: Partial<TrackAudio> = {}): TrackAudio {
  return {
    state: "ready",
    plays_from: "upload",
    percent: 100,
    error: null,
    error_words: null,
    master_name: "Night Drive.wav",
    master_bytes: 1000,
    soundcloud_url: null,
    soundcloud_kind: null,
    bandcamp_url: null,
    duration_ms: 222_000,
    stream_url: `${FILES}/abc.mp3`,
    ...overrides,
  };
}

function track(overrides: Partial<AdminTrack> = {}): AdminTrack {
  return {
    id: T1,
    version: 1,
    release_id: ID,
    release_title: "Unified Vibration",
    number: 1,
    title: "Gather Around",
    slug: "gather-around",
    explicit: false,
    audio: audio(),
    has_lyrics: false,
    credit_count: 1,
    ...overrides,
  };
}

function fullTrack(overrides: Partial<FullTrack> = {}): FullTrack {
  return {
    ...track(),
    lyrics: null,
    credits: [],
    peaks: null,
    path: "/music/unified-vibration/gather-around",
    release_status: "draft",
    publish_when_ready: false,
    ...overrides,
  };
}

function full(overrides: Partial<FullRelease> = {}): FullRelease {
  return {
    id: ID,
    version: 1,
    title: "Unified Vibration",
    slug: "unified-vibration",
    kind: "album",
    year: 2024,
    artist_line: "Vibrant Mindz",
    cover: null,
    status: "draft",
    publish_at: null,
    published_at: null,
    track_count: 2,
    unplayable: 1,
    tracklist_to_come: false,
    updated_at: "2026-11-22T12:00:00+00:00",
    credit_line: "Produced by Vibrant Mindz.",
    summary: "",
    bandcamp_url: null,
    back_cover: null,
    tracks: [track(), track({ id: T2, number: 2, title: "Pray For You", slug: "pray-for-you", audio: audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }) })],
    credits: [{ role_id: ARTIST, role: "Artist", person_id: "61111111-1111-4111-8111-111111111111", name: "Vibrant Mindz", profile: "collective" }],
    links: [],
    moves: [],
    path: "/music/unified-vibration",
    ...overrides,
  };
}

function listed(release: FullRelease): AdminRelease {
  const { id, version, title, slug, kind, year, artist_line, cover, status, publish_at, published_at, track_count, unplayable, tracklist_to_come, updated_at } = release;
  return { id, version, title, slug, kind, year, artist_line, cover, status, publish_at, published_at, track_count, unplayable, tracklist_to_come, updated_at };
}

function card(overrides: Partial<ReleaseCard> = {}): ReleaseCard {
  return {
    id: ID,
    title: "Unified Vibration",
    slug: "unified-vibration",
    kind: "album",
    year: 2024,
    artist_line: "Vibrant Mindz",
    credit_line: "Produced by Vibrant Mindz.",
    summary: "",
    cover: null,
    explicit: true,
    track_count: 15,
    tracklist_to_come: false,
    path: "/music/unified-vibration",
    published_at: "2026-11-20T12:00:00+00:00",
    ...overrides,
  };
}

const LIVE: LiveRelease = {
  ...card(),
  back_cover: null,
  updated_at: "2026-11-21T12:00:00+00:00",
  tracks: [
    {
      id: T1,
      title: "Gather Around",
      slug: "gather-around",
      number: 1,
      duration_ms: 222_000,
      explicit: false,
      plays_from: "upload",
      stream_url: `${FILES}/abc.mp3`,
      soundcloud_url: null,
      soundcloud_kind: null,
      bandcamp_url: null,
      has_lyrics: true,
      path: "/music/unified-vibration/gather-around",
    },
    {
      id: T2,
      title: "Boom Bap Piff",
      slug: "boom-bap-piff",
      number: 2,
      duration_ms: null,
      explicit: true,
      plays_from: "soundcloud",
      stream_url: null,
      soundcloud_url: "https://soundcloud.com/vibrantmindz/boom-bap-piff",
      soundcloud_kind: "track",
      bandcamp_url: null,
      has_lyrics: false,
      path: "/music/unified-vibration/boom-bap-piff",
    },
  ],
  credits: [{ role: "Produced by", name: "Vibrant Mindz", path: null }],
  links: [{ platform: "spotify", label: "Spotify", url: "https://open.spotify.com/album/1" }],
};

const editor = testUser({ roles: ["member", "editor"], second_factor: true, permissions: ["discography.release.manage", "media.image.upload"] });
const admin = testUser({ roles: ["member", "admin"], second_factor: true, permissions: ["discography.release.manage", "kernel.settings.manage"] });

describe("the site's music", () => {
  it("lists the live releases with their label, and the artist's links", async () => {
    routed({
      "GET /api/discography/releases": { status: 200, body: { items: [card(), card({ id: "c2222222-2222-4222-8222-222222222222", title: "Catalyst", slug: "catalyst", explicit: false, tracklist_to_come: true, path: "/music/catalyst" })], next_cursor: null } },
      "GET /api/discography/links": { status: 200, body: { items: [{ platform: "soundcloud", label: "SoundCloud", url: "https://soundcloud.com/vibrantmindz" }] } },
    });
    renderApp({ path: "/music", modules: [discography] });

    expect(await screen.findByRole("heading", { level: 2, name: "Unified Vibration" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Catalyst" })).toHaveAttribute("href", "/music/catalyst");
    expect(screen.getAllByText("Parental Advisory")).toHaveLength(1);
    expect(screen.getByText("The tracklist is to come.")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "SoundCloud" })).toHaveAttribute("href", "https://soundcloud.com/vibrantmindz");
  });

  it("with audio-player off, plays an upload in the browser's own player, loading nothing until it's pressed, and links a SoundCloud track", async () => {
    routed({ "GET /api/discography/releases/unified-vibration": { status: 200, body: LIVE } });
    renderApp({ path: "/music/unified-vibration", modules: [discography], on: ["discography"] });

    expect(await screen.findByRole("heading", { level: 1, name: "Unified Vibration" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play album" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Player" })).toBeNull();
    const player = document.querySelector("audio");
    expect(player).toHaveAttribute("preload", "none");
    expect(player).toHaveAttribute("src", `${FILES}/abc.mp3`);
    expect(player).toHaveAttribute("controls");
    expect(screen.getByRole("link", { name: /Listen on SoundCloud/ })).toHaveAttribute("href", "https://soundcloud.com/vibrantmindz/boom-bap-piff");
    expect(screen.getByText("3:42")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Spotify" })).toBeInTheDocument();
    expect(screen.getByText("Produced by: Vibrant Mindz")).toBeInTheDocument();
    expect(document.querySelector("iframe")).toBeNull(); // nothing loads from SoundCloud
  });

  it("moves on from an address a release left, and answers 404 for one it never had", async () => {
    routed({
      "GET /api/discography/releases/old": { status: 200, body: { moved: "/music/unified-vibration" } },
      "GET /api/discography/releases/unified-vibration": { status: 200, body: LIVE },
    });
    const { router } = renderApp({ path: "/music/old?from=mail", modules: [discography] });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/music/unified-vibration");
    });
    expect(router.state.location.search).toBe("?from=mail");
  });

  it("shows a track's lyrics, verse by verse, and its release", async () => {
    const shown: LiveTrack = {
      ...(LIVE.tracks[0] as LiveRelease["tracks"][number]),
      release: { title: "Unified Vibration", slug: "unified-vibration", kind: "album", path: "/music/unified-vibration" },
      artist_line: "Vibrant Mindz",
      cover: null,
      peaks: null,
      lyrics: "Gather around\nall of you\n\nSecond verse",
      credits: [],
    };
    routed({ "GET /api/discography/releases/unified-vibration/tracks/gather-around": { status: 200, body: shown } });
    renderApp({ path: "/music/unified-vibration/gather-around", modules: [discography] });

    expect(await screen.findByRole("heading", { level: 1, name: "Gather Around" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Lyrics" })).toBeInTheDocument();
    expect(screen.getByText("Second verse")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Unified Vibration" })[0]).toHaveAttribute("href", "/music/unified-vibration");
  });
});

describe("the site's music with audio-player (0.1.1)", () => {
  const PLAYER = { "GET /api/audio-player/settings": { status: 200, body: { autoplay_next: true, count_after_seconds: 30 } } };
  const ON = ["discography", "audio-player"];

  beforeEach(() => {
    // jsdom has no media playback: the player's one <audio> plays and pauses on these.
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
    vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("plays the album and each row through the player, the row that plays showing its bars, and docks the Player", async () => {
    routed({ ...PLAYER, "GET /api/discography/releases/unified-vibration": { status: 200, body: LIVE } });
    const user = userEvent.setup();
    renderApp({ path: "/music/unified-vibration", modules: [discography], on: ON });

    expect(await screen.findByRole("heading", { level: 1, name: "Unified Vibration" })).toBeInTheDocument();
    expect(document.querySelector("audio")).toBeNull(); // the browser's own player isn't drawn
    const album = screen.getByRole("button", { name: "Play album" });
    expect(album).toHaveTextContent("Play album");
    const rows = screen.getAllByRole("listitem").filter((row) => row.classList.contains("mf-music-track"));
    expect(rows).toHaveLength(2);
    const [first, second] = rows as [HTMLElement, HTMLElement];
    expect(within(first).getByRole("button", { name: "Play 01 Gather Around" })).toBeInTheDocument();
    expect(within(second).getByRole("button", { name: "Play 02 Boom Bap Piff" })).toBeInTheDocument();
    const dock = screen.getByRole("region", { name: "Player" });
    expect(dock.closest("main")).toBeNull(); // after the footer, as the board draws it
    expect(within(dock).getByText("Gather Around")).toBeInTheDocument();
    expect(within(dock).getByText("Unified Vibration, Vibrant Mindz")).toBeInTheDocument();

    await user.click(within(first).getByRole("button", { name: "Play 01 Gather Around" }));
    expect(await within(first).findByRole("button", { name: "Pause 01 Gather Around" })).toBeInTheDocument();
    expect(first.querySelector(".mf-player-eq-on")).not.toBeNull();
    expect(second.querySelector(".mf-player-eq")).toBeNull();
    expect(screen.getByRole("button", { name: "Pause album" })).toHaveTextContent("Pause album");

    await user.click(screen.getByRole("button", { name: "Pause album" }));
    expect(await screen.findByRole("button", { name: "Play album" })).toBeInTheDocument();
    expect(first.querySelector(".mf-player-eq")).not.toBeNull(); // still there, and still
    expect(first.querySelector(".mf-player-eq-on")).toBeNull();
  });

  it("draws a track's page with the player's bar and its waveform", async () => {
    const shown: LiveTrack = {
      ...(LIVE.tracks[0] as LiveRelease["tracks"][number]),
      release: { title: "Unified Vibration", slug: "unified-vibration", kind: "album", path: "/music/unified-vibration" },
      artist_line: "Vibrant Mindz",
      cover: null,
      peaks: Array.from({ length: 1000 }, (_, at) => at % 256),
      lyrics: null,
      credits: [],
    };
    routed({ ...PLAYER, "GET /api/discography/releases/unified-vibration/tracks/gather-around": { status: 200, body: shown } });
    renderApp({ path: "/music/unified-vibration/gather-around", modules: [discography], on: ON });

    expect(await screen.findByRole("heading", { level: 1, name: "Gather Around" })).toBeInTheDocument();
    const bar = screen.getByRole("region", { name: "Player" });
    expect(bar.querySelector(".mf-wave svg")).not.toBeNull(); // the track's waveform, a picture until it plays
    expect(within(bar).getByText("Unified Vibration, Vibrant Mindz")).toBeInTheDocument();
    expect(within(bar).getByRole("button", { name: /^Play/ })).toBeInTheDocument();
    expect(document.querySelector("audio")).toBeNull();
  });
});

describe("the Dashboard's Plays this week (0.1.1)", () => {
  const ATTENTION = {
    "GET /api/kernel/admin/attention": { status: 200, body: { items: [] } },
    "GET /api/kernel/admin/setup": { status: 200, body: { items: [] } },
    "GET /api/kernel/notifications": { status: 200, body: { items: [], next_cursor: null, unread: 0 } },
  };

  it("says the week's plays, the change on the one before, and the track that leads", async () => {
    routed({ ...ATTENTION, "GET /api/discography/admin/plays": { status: 200, body: { this_week: 1284, last_week: 1088, leading: "Gather Around" } } });
    renderApp({ path: "/admin", modules: [discography], session: editor });

    const card = (await screen.findByRole("heading", { level: 2, name: "Plays this week" })).closest("section") as HTMLElement;
    expect(await within(card).findByText("1,284")).toBeInTheDocument();
    expect(within(card).getByText("Up 18% on last week; Gather Around leads")).toBeInTheDocument();
    expect(within(card).getByText("Up 18%")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Music" })).toHaveAttribute("href", "/admin/music");
  });

  it("isn't drawn for someone who can't manage the library", async () => {
    routed({ ...ATTENTION, "GET /api/discography/admin/plays": { status: 200, body: { this_week: 1, last_week: 0, leading: "Gather Around" } } });
    renderApp({ path: "/admin", modules: [discography], session: testUser({ roles: ["member", "moderator"], second_factor: true, permissions: ["auth.audit.read"] }) });
    expect(await screen.findByText("Nothing needs you right now.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Plays this week" })).toBeNull();
  });

  it.each([
    [{ this_week: 0, last_week: 40, leading: null }, { value: "0", line: "No plays yet this week" }],
    [{ this_week: 12, last_week: 0, leading: "Catalyst" }, { value: "12", line: "None the week before; Catalyst leads", state: { tone: "info", label: "New" } }],
    [{ this_week: 93, last_week: 100, leading: "Catalyst" }, { value: "93", line: "Down 7% on last week; Catalyst leads", state: { tone: "warning", label: "Down 7%" } }],
    [{ this_week: 100, last_week: 100, leading: "Catalyst" }, { value: "100", line: "The same as last week; Catalyst leads", state: { tone: "neutral", label: "Level" } }],
    [{ this_week: 1284, last_week: 1088, leading: "Gather Around" }, { value: "1,284", line: "Up 18% on last week; Gather Around leads", state: { tone: "success", label: "Up 18%" } }],
  ])("words %j as the board does", (week, words) => {
    expect(playsWords(week)).toEqual(words);
  });
});

describe("the Albums board", () => {
  it("says which track can't play, badges each release, and keeps the settings to admins", async () => {
    routed({ "GET /api/discography/admin/releases": { status: 200, body: { items: [listed(full({ status: "published" })), listed(full({ id: T2, title: "Catalyst", tracklist_to_come: true, unplayable: 0 }))] } } });
    renderApp({ path: "/admin/music", modules: [discography], session: editor });

    expect(await screen.findByText("A track on Unified Vibration can't play")).toBeInTheDocument();
    expect(screen.getByText("1 track can't play")).toBeInTheDocument();
    expect(screen.getByText("Tracklist to come")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit Catalyst" })).toHaveAttribute("href", `/admin/music/${T2}`);
    expect(screen.getByRole("link", { name: "Preview Unified Vibration on the site" })).toHaveAttribute("href", "/music/unified-vibration");
    expect(screen.queryByRole("switch", { name: "Show lyrics on release pages" })).toBeNull();
    expect(screen.getByText(/An admin changes these/)).toBeInTheDocument();
  });

  it("saves the music settings for an admin", async () => {
    const sent = routed({
      "GET /api/discography/admin/releases": { status: 200, body: { items: [] } },
      "GET /api/kernel/admin/settings/discography": { status: 200, body: { id: "discography", version: 1, values: { stream_bitrate_kbps: 256, show_explicit_badge: true, show_lyrics: true }, fields: [] } },
      "PUT /api/kernel/admin/settings/discography": { status: 200, body: { version: 2, changed: ["show_lyrics"], merged: [] } },
    });
    renderApp({ path: "/admin/music", modules: [discography], session: admin });

    await userEvent.click(await screen.findByRole("switch", { name: "Show lyrics on release pages" }));
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PUT")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PUT") as Request)).toEqual({ version: 1, changes: { show_lyrics: false } });
  });

  it("makes a new release as a draft and opens its editor", async () => {
    const sent = routed({
      "GET /api/discography/admin/releases": { status: 200, body: { items: [] } },
      "POST /api/discography/admin/releases": { status: 201, body: full({ title: "Catalyst", kind: "ep" }) },
      [`GET ${ONE}`]: { status: 200, body: full({ title: "Catalyst", kind: "ep" }) },
    });
    const { router } = renderApp({ path: "/admin/music", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "New release" }));
    const dialog = within(await screen.findByRole("dialog", { name: "New release" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: "Kind" }), "ep");
    await userEvent.click(dialog.getByRole("button", { name: "Make the draft" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/admin/music/${ID}`);
    });
    expect(await json(sent.find((each) => each.method === "POST") as Request)).toEqual({ title: "Catalyst", kind: "ep" });
  });
});

describe("the album editor", () => {
  it("refuses a file over 500 MB before anything is sent", async () => {
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const input = await screen.findByLabelText("Upload tracks", { selector: "input" });
    const huge = new File(["x"], "Huge.wav", { type: "audio/wav" });
    Object.defineProperty(huge, "size", { value: 500 * 1024 * 1024 + 1 });
    await userEvent.upload(input, huge);

    expect(await screen.findByText(/Huge\.wav: The file is over 500 MB\./)).toBeInTheDocument();
    expect(sent.some((each) => each.method === "POST")).toBe(false);
    expect(Bucket.puts).toEqual([]);
  });

  /** Picks files for the release and waits for the first to be on its way to the bucket. */
  async function send(...names: string[]) {
    await userEvent.upload(
      await screen.findByLabelText("Upload tracks", { selector: "input" }),
      names.map((name) => new File(["RIFF"], name, { type: "audio/wav" })),
    );
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
  }

  it("saves the release while a song goes up: only the upload waits for itself (0.1.9)", async () => {
    Bucket.held = true;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: { status: 200, body: full({ title: "Catalyst", version: 2 }) },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "New One" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("New One.wav");
    act(() => {
      put().progress(2);
    });
    expect(screen.getByRole("progressbar", { name: "Uploading New One.wav" })).toHaveAttribute("aria-valuenow", "50");
    expect(screen.getByRole("button", { name: "Upload tracks" })).toBeDisabled();
    const title = screen.getByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Catalyst");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    act(() => {
      put().land();
    });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar", { name: "Uploading New One.wav" })).toBeNull();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Catalyst");
  });

  it("cancels one file and goes on to the next (0.1.9)", async () => {
    Bucket.held = true;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "Two" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav");
    expect(screen.getByText(/1 more after it/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Cancel One.wav" }));
    expect(await screen.findByRole("progressbar", { name: "Uploading Two.wav" })).toBeInTheDocument();
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    act(() => {
      put(1).land();
    });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(sent.filter((each) => each.url.endsWith("/tracks/upload"))).toHaveLength(1);
    expect(sent.some((each) => each.method === "DELETE" && each.url.endsWith(`/uploads/${TICKET}`))).toBe(true);
  });

  it("cancels every file still to go (0.1.9)", async () => {
    Bucket.held = true;
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav", "Three.wav");
    await userEvent.click(screen.getByRole("button", { name: "Cancel all 3" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Upload tracks" })).toBeEnabled();
    });
    expect(Bucket.puts).toHaveLength(1);
    expect(sent.some((each) => each.url.endsWith("/tracks/upload"))).toBe(false);
  });

  it("keeps a song's row, and Cancel all, while the tracks are read again after it (CodeRabbit on #297, VM Website's UP1)", async () => {
    Bucket.held = true;
    const reading = later();
    let reads = 0;
    routed({
      [`GET ${ONE}`]: () => ((reads += 1) === 1 ? { status: 200, body: full() } : reading.answer()),
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "One" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav", "Three.wav");
    act(() => {
      put().land();
    });
    await waitFor(() => {
      expect(reads).toBe(2);
    });
    expect(screen.getByRole("progressbar", { name: "Uploading One.wav" })).toBeInTheDocument();
    expect(screen.getByText("Finishing…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Cancel all/ })).toBeNull(); // not the one that's up
    await userEvent.click(screen.getByRole("button", { name: "Cancel the rest" }));
    expect(screen.queryByRole("button", { name: "Cancel the rest" })).toBeNull();

    expect(screen.queryByRole("link", { name: "One, just up" })).toBeNull();
    reading.give({ status: 200, body: full({ tracks: [...full().tracks, track({ id: "71111111-1111-4111-8111-111111111111", number: 3, title: "One, just up" })] }) });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "One, just up" })).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(Bucket.puts).toHaveLength(1);
  });

  it("keeps the song that's finishing when the rest are cancelled, as its track is being made (cubic on #297)", async () => {
    Bucket.held = true;
    const made = later();
    const sent = routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: made.answer });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav", "Three.wav");
    act(() => {
      put().land();
    });
    expect(await screen.findByText("Finishing…")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Cancel the rest" }));
    expect(screen.getByRole("progressbar", { name: "Uploading One.wav" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Cancel (all|the rest)/ })).toBeNull();
    expect(screen.queryByText(/more after it/)).toBeNull();

    made.give({ status: 201, body: fullTrack({ title: "One" }) });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar", { name: /^Uploading/ })).toBeNull();
    expect(Bucket.puts).toHaveLength(1);
    expect(sent.some((each) => each.method === "DELETE")).toBe(false);
  });

  it("keeps the keyboard's place: Cancel goes to the next song's, then to Upload tracks (VM Website's UP2)", async () => {
    Bucket.held = true;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "Two" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav", "Three.wav");
    screen.getByRole("button", { name: "Cancel One.wav" }).focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Cancel Two.wav" })).toHaveFocus();
    });
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    act(() => {
      put(1).land(); // it finishes by itself, its Cancel in use
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Cancel Three.wav" })).toHaveFocus();
    });
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Upload tracks" })).toHaveFocus();
    });
  });

  it("never takes the place back once it was taken elsewhere, though that was left too (CodeRabbit on #297)", async () => {
    Bucket.held = true;
    const making = later();
    routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: making.answer });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav");
    screen.getByRole("button", { name: "Cancel One.wav" }).focus();
    act(() => {
      put().land();
    });
    expect(await screen.findByText("Finishing…")).toBeInTheDocument(); // its Cancel is gone, the next one isn't there yet
    const line = screen.getByRole("textbox", { name: "Artist line" });
    await userEvent.click(line);
    act(() => {
      line.blur(); // a click on the page itself
    });
    making.give({ status: 201, body: fullTrack({ title: "One" }) });
    expect(await screen.findByRole("button", { name: "Cancel Two.wav" })).toBeInTheDocument();
    expect(document.body).toHaveFocus();
  });

  it("goes to Upload tracks after Cancel all, and leaves a place taken elsewhere alone (VM Website's UP2)", async () => {
    Bucket.held = true;
    routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "Four" }) } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav");
    screen.getByRole("button", { name: "Cancel all 2" }).focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Upload tracks" })).toHaveFocus();
    });

    await userEvent.upload(screen.getByLabelText("Upload tracks", { selector: "input" }), new File(["RIFF"], "Four.wav", { type: "audio/wav" }));
    (await screen.findByRole("button", { name: "Cancel Four.wav" })).focus();
    const line = screen.getByRole("textbox", { name: "Artist line" });
    await userEvent.click(line);
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    act(() => {
      put(1).land();
    });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload tracks" })).toBeEnabled();
    expect(line).toHaveFocus();
  });

  it("stops the song on its way once the release is deleted, though the list moved on meanwhile (CodeRabbit on #297)", async () => {
    Bucket.held = true;
    const gone = later();
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "One" }) },
      [`DELETE ${ONE}`]: gone.answer,
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("One.wav", "Two.wav", "Three.wav");
    await userEvent.click(screen.getByRole("button", { name: "Delete release" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete release" }));
    act(() => {
      put().land();
    });
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    gone.give({ status: 204 });
    await waitFor(() => {
      expect(put(1).aborted).toBe(true);
    });
    expect(await screen.findByText("“Unified Vibration” moved to Trash.")).toBeInTheDocument();
    expect(Bucket.puts).toHaveLength(2);
    expect(sent.filter((each) => each.url.endsWith("/tracks/upload"))).toHaveLength(1);
  });

  it("shows a song that went up while Unpublish waited, though its answer was read before it (CodeRabbit on #297)", async () => {
    Bucket.held = true;
    const asked = later();
    let made = false;
    const grown = [...full().tracks, track({ id: "71111111-1111-4111-8111-111111111111", number: 3, title: "New One" })];
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: made ? full({ tracks: grown }) : full({ status: "published" }) }),
      [`POST ${ONE}/tracks/upload`]: () => {
        made = true;
        return { status: 201, body: fullTrack({ title: "New One" }) };
      },
      [`POST ${ONE}/unpublish`]: asked.answer,
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("New One.wav");
    await userEvent.click(screen.getByRole("button", { name: "Unpublish" }));
    act(() => {
      put().land();
    });
    await waitFor(() => {
      expect(sent.some((each) => each.url.endsWith("/tracks/upload"))).toBe(true);
    });
    // Time for a read that didn't wait to be answered before Unpublish is.
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    asked.give({ status: 200, body: full() });
    expect(await screen.findByText("The release is a draft again.")).toBeInTheDocument();
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(await screen.findByText("New One")).toBeInTheDocument();
  });

  it("says a file that was refused by its name, and takes the ones after it (0.1.9)", async () => {
    let asked = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: () => ((asked += 1) === 1 ? problem(415, "discography.not_audio", { detail: "That isn't audio this site reads." }) : { status: 201, body: fullTrack({ title: "Two" }) }),
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.upload(
      await screen.findByLabelText("Upload tracks", { selector: "input" }),
      ["notes.wav", "Two.wav"].map((name) => new File(["RIFF"], name, { type: "audio/wav" })),
    );
    expect(await screen.findByText("notes.wav: That isn't audio this site reads.")).toBeInTheDocument();
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
  });

  it("says the connection dropped, and that it's trying again (0.1.9)", async () => {
    Bucket.drops = 1;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "New One" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await send("New One.wav");
    expect(await screen.findByText("Connection dropped. Trying again.")).toHaveAttribute("role", "status");
    expect(await screen.findByText("The track is up. Its stream file is being made.", {}, { timeout: 4000 })).toBeInTheDocument();
  });

  it("uploads each file as a track and reads the release again", async () => {
    let reads = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? full() : full({ tracks: [...full().tracks, track({ id: "71111111-1111-4111-8111-111111111111", number: 3, title: "New One", audio: audio({ state: "processing", plays_from: null, percent: 10, stream_url: null }) })] }) };
      },
      [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "New One" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const input = await screen.findByLabelText("Upload tracks", { selector: "input" });
    await userEvent.upload(input, new File(["RIFF"], "New One.wav", { type: "audio/wav" }));
    expect(await screen.findByText("New One")).toBeInTheDocument();
    expect(screen.getByText(/Making the stream file 10%/)).toBeInTheDocument();
    expect(await json(sent.find((each) => each.url.endsWith("/admin/uploads")) as Request)).toEqual({ filename: "New One.wav", size: 4 });
    expect(await json(sent.find((each) => each.url.endsWith("/tracks/upload")) as Request)).toEqual({ upload_id: TICKET });
  });

  it("saves the tracks' new order with the release", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: { status: 200, body: full({ version: 2, tracks: [...full().tracks].reverse() }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move Pray For You up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, track_ids: [T2, T1] });
  });

  it("saves a new order again, once, when a song has just joined the release, the song last (CodeRabbit on #297)", async () => {
    const NEW = "71111111-1111-4111-8111-111111111111";
    const joined = [...full().tracks, track({ id: NEW, number: 3, title: "New One" })];
    let reads = 0;
    let saves = 0;
    let takes = true;
    const sent = routed({
      [`GET ${ONE}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? full() : full({ tracks: joined }) };
      },
      [`PATCH ${ONE}`]: () => {
        saves += 1;
        if (saves === 1 || !takes) return problem(422, "discography.tracks_changed");
        return { status: 200, body: full({ version: 2, tracks: [...full().tracks].reverse().concat(joined.slice(2)) }) };
      },
    });
    const orders = () => Promise.all(sent.filter((each) => each.method === "PATCH").map((each) => json(each)));
    const { unmount } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move Pray For You up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByText("New One")).toBeInTheDocument();
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Save" })[0]).toBeDisabled();
    expect(await orders()).toEqual([
      { version: 1, track_ids: [T2, T1] },
      { version: 1, track_ids: [T2, T1, NEW] },
    ]);

    // Refused again, it says so: it isn't sent for ever.
    unmount();
    [reads, saves, takes, sent.length] = [0, 0, false, 0];
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Move Pray For You up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: "Save" })[0]).toBeEnabled();
      expect(saves).toBe(2);
    });
    expect(await screen.findByText("Refused.")).toBeInTheDocument();
    expect(await orders()).toHaveLength(2);
  });

  it("lets go of a track removed elsewhere when that's all a new order was about (cubic on #297)", async () => {
    const three = [...full().tracks, track({ id: "71111111-1111-4111-8111-111111111111", number: 3, title: "New One" })];
    let reads = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => {
        reads += 1;
        return { status: 200, body: reads === 1 ? full({ tracks: three }) : full() };
      },
      [`PATCH ${ONE}`]: problem(422, "discography.tracks_changed"),
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move New One up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(screen.queryByText("New One")).toBeNull();
    });
    expect(screen.getAllByRole("button", { name: "Save" })[0]).toBeDisabled();
    expect(sent.filter((each) => each.method === "PATCH")).toHaveLength(1);
  });

  it("asks when someone's own new order was saved as a song joined, and never saves over it (CodeRabbit on #297)", async () => {
    const [first, second] = full().tracks as [AdminTrack, AdminTrack];
    const joined = track({ id: "71111111-1111-4111-8111-111111111111", number: 3, title: "New One" });
    const theirs = full({ version: 2, tracks: [joined, first, second] });
    let reads = 0;
    let saves = 0;
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? full() : theirs }),
      [`PATCH ${ONE}`]: async (request) => {
        saves += 1;
        if (saves === 1) return problem(422, "discography.tracks_changed");
        return (await json(request)).version === 2 ? { status: 200, body: { ...theirs, version: 3 } } : problem(409, "discography.changed", { release: theirs });
      },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move Pray For You up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(screen.getByText("New One, Gather Around, Pray For You")).toBeInTheDocument();
    expect(screen.getByText("Pray For You, Gather Around, New One")).toBeInTheDocument();
    const patches = await Promise.all(sent.filter((each) => each.method === "PATCH").map((each) => json(each)));
    expect(patches.map((each) => each.version)).toEqual([1, 1]);
  });

  it("saves a new order over someone's save that left the order alone, and tries a changed tracklist once in all (CodeRabbit on #297)", async () => {
    const NEW = "71111111-1111-4111-8111-111111111111";
    const theirs = full({ version: 2, summary: "Theirs.", tracks: [...full().tracks, track({ id: NEW, number: 3, title: "New One" })] });
    let reads = 0;
    const answers = [problem(422, "discography.tracks_changed"), problem(409, "discography.changed", { release: theirs }), problem(422, "discography.tracks_changed")];
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: (reads += 1) === 1 ? full() : theirs }),
      [`PATCH ${ONE}`]: () => answers.shift() ?? { status: 200, body: { ...theirs, version: 3 } },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move Pray For You up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByText("Refused.")).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Keep mine" })).toBeNull();
    const patches = await Promise.all(sent.filter((each) => each.method === "PATCH").map((each) => json(each)));
    expect(patches).toEqual([
      { version: 1, track_ids: [T2, T1] },
      { version: 1, track_ids: [T2, T1, NEW] },
      { version: 2, track_ids: [T2, T1, NEW] },
    ]);
  });

  it("says a track can't play, and sends someone to give it audio", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    expect(await screen.findByText("Pray For You can't play")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add audio" })).toHaveAttribute("href", `/admin/music/tracks?track=${T2}`);
  });

  it("says an upload failed, and why, over the album, not that there's no file (VM Website's UP3)", async () => {
    const [first, second] = full().tracks as [AdminTrack, AdminTrack];
    const broken = { ...second, audio: audio({ state: "failed", plays_from: null, stream_url: null, error_words: "The file couldn't be read as audio. Export it again as WAV or FLAC." }) };
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ tracks: [first, broken] }) } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    expect(await screen.findByText("Pray For You can't play")).toBeInTheDocument();
    expect(screen.getByText(/^The upload failed\. The file couldn't be read as audio\. Export it again as WAV or FLAC\. Until it plays, it's hidden from the release's page/)).toBeInTheDocument();
    expect(screen.queryByText(/It has no audio file or link/)).toBeNull();
  });

  it("asks field by field when someone saved first, and saves again with the choice", async () => {
    let patches = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: async (request) => {
        patches += 1;
        if (patches === 1) return problem(409, "discography.changed", { release: full({ title: "Their title", summary: "Theirs.", version: 2 }) });
        const body = await json(request);
        return { status: 200, body: full({ title: typeof body.title === "string" ? body.title : "Their title", summary: "Theirs.", version: 3 }) };
      },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByText("Their title")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Keep mine" }));
    await userEvent.click(screen.getByRole("button", { name: /Save with these choices/ }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1] as Request)).toEqual({ version: 2, title: "My title" });
    expect(screen.getByRole("textbox", { name: "Summary" })).toHaveValue("Theirs.");
  });

  it("closes the question once the words typed are the ones they saved, with nothing left to send", async () => {
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`PATCH ${ONE}`]: problem(409, "discography.changed", { release: full({ title: "Their title", version: 2 }) }),
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByRole("radio", { name: "Use theirs" })).toBeInTheDocument();

    // Their words typed in the form instead, and its own Save.
    await userEvent.clear(title);
    await userEvent.type(title, "Their title");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(screen.queryByRole("radio", { name: "Use theirs" })).toBeNull();
    });
    expect(title).toHaveValue("Their title");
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
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(patches).toBe(1);
    });
    await userEvent.clear(title);
    await userEvent.type(title, "A");
    answer(problem(409, "discography.changed", { release: full({ title: "B", version: 2 }) }));

    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(title).toHaveValue("A");
  });

  it("adds a SoundCloud track, and says why a link that isn't one is refused", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks`]: problem(422, "discography.not_soundcloud", { errors: { soundcloud_url: ["That isn't a SoundCloud track or playlist."] } }),
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Add SoundCloud link" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Add a SoundCloud link" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.type(dialog.getByRole("textbox", { name: /SoundCloud link/ }), "https://soundcloud.com/petrodestroys");
    await userEvent.click(dialog.getByRole("button", { name: "Add the track" }));
    expect(await dialog.findByText("That isn't a SoundCloud track or playlist.")).toBeInTheDocument();
    expect(await json(sent.find((each) => each.method === "POST") as Request)).toEqual({ title: "Catalyst", soundcloud_url: "https://soundcloud.com/petrodestroys" });
  });

  it("publishes on a release day it's given", async () => {
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/publish`]: { status: 200, body: full({ status: "scheduled", publish_at: "2026-12-01T17:00:00+00:00" }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("radio", { name: "On its release day" }));
    await userEvent.type(screen.getByLabelText("Goes live at"), "2026-12-01T12:00");
    await userEvent.click(screen.getByRole("button", { name: "Schedule" }));
    expect(await screen.findAllByText("Scheduled")).not.toHaveLength(0);
    const body = await json(sent.find((each) => each.url.endsWith("/publish")) as Request);
    expect(typeof body.at).toBe("string");
  });
});

describe("the Tracks board", () => {
  const LIST = "GET /api/discography/admin/tracks";
  const TRACK = `/api/discography/admin/tracks/${T2}`;
  const silent = fullTrack({ id: T2, number: 2, title: "Pray For You", slug: "pray-for-you", audio: audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }) });

  it("keeps the list and says so when the next page can't be read, and reads it again", async () => {
    let up = false;
    routed({
      [LIST]: (request) =>
        !new URL(request.url).searchParams.get("cursor") ? { status: 200, body: { items: [track()], next_cursor: "next", total: 2, releases: 1 } } : up ? { status: 200, body: { items: [silent], next_cursor: null, total: 2, releases: 1 } } : problem(500, "kernel.internal"),
    });
    renderApp({ path: "/admin/music/tracks", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "More tracks" }));
    expect(await screen.findByText("The next tracks couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: track().title })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "More tracks" })).toBeNull();

    up = true;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Pray For You" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: track().title })).toBeInTheDocument();
    expect(screen.queryByText("The next tracks couldn't be loaded.")).toBeNull();
  });

  it("filters, picks a track from the address, and saves its lyrics and credits", async () => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [track(), silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PATCH ${TRACK}`]: { status: 200, body: fullTrack({ ...silent, version: 2, lyrics: "Pray for you", has_lyrics: true }) },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    expect(await screen.findByRole("button", { name: "Pray For You", pressed: true })).toBeInTheDocument();
    expect(screen.getByText("2 tracks on 1 release.")).toBeInTheDocument();
    await userEvent.type(await screen.findByRole("textbox", { name: "Lyrics" }), "Pray for you");
    await userEvent.click(screen.getByRole("button", { name: "Add a credit" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Moya Brown");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({
      version: 1,
      lyrics: "Pray for you",
      credits: [{ role_id: ARTIST, name: "Moya Brown" }],
    });

    await userEvent.click(screen.getByRole("button", { name: "Can't play", pressed: false }));
    await waitFor(() => {
      expect(sent.some((each) => new URL(each.url).searchParams.get("show") === "cant_play")).toBe(true);
    });
  });

  it("asks before another track's pick drops what's typed, and saves it on the way (Codex on #145)", async () => {
    const T1_ONE = `/api/discography/admin/tracks/${T1}`;
    const sent = routed({
      [LIST]: { status: 200, body: { items: [track(), silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`GET ${T1_ONE}`]: { status: 200, body: fullTrack() },
      [`PATCH ${TRACK}`]: { status: 200, body: { ...silent, version: 2, lyrics: "Pray for you", has_lyrics: true } },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "Lyrics" }), "Pray for you");
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    const asking = within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" }));
    await userEvent.click(asking.getByRole("button", { name: "Stay" }));
    expect(screen.getByRole("textbox", { name: "Lyrics" })).toHaveValue("Pray for you");
    expect(screen.getByRole("button", { name: "Pray For You", pressed: true })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Save and leave" }));
    expect(await screen.findByRole("button", { name: "Gather Around", pressed: true })).toBeInTheDocument();
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, lyrics: "Pray for you" });
  });

  it("keeps a new file going while another track is picked and back (0.1.9)", async () => {
    Bucket.held = true;
    const other = fullTrack();
    const made = { ...silent, version: 2, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) };
    const sent = routed({
      [LIST]: { status: 200, body: { items: [other, silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: other },
      [`PUT ${TRACK}/audio`]: { status: 200, body: made },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.upload(await screen.findByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    expect(await screen.findByRole("progressbar", { name: "Uploading v2.wav" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^(Upload a file|Replace the file)$/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    expect(await screen.findByRole("button", { name: "Gather Around", pressed: true })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("progressbar", { name: "Uploading v2.wav" })).toBeNull();
    });
    await userEvent.click(screen.getByRole("button", { name: silent.title }));
    expect(await screen.findByRole("progressbar", { name: "Uploading v2.wav" })).toBeInTheDocument();
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(1);
    });
    act(() => {
      put().land();
    });
    expect(await screen.findByText(`The file for ${silent.title} is up. Its stream file is being made.`)).toBeInTheDocument();
    expect(await json(sent.find((each) => each.method === "PUT") as Request)).toEqual({ upload_id: TICKET });
    expect(screen.getByRole("button", { name: "Replace the file" })).toBeEnabled();
  });

  it("puts the keyboard on Upload a file once its file is cancelled (VM Website's UP2)", async () => {
    Bucket.held = true;
    routed({ [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } }, [`GET ${TRACK}`]: { status: 200, body: silent } });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });
    await userEvent.upload(await screen.findByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    (await screen.findByRole("button", { name: "Cancel v2.wav" })).focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^(Upload a file|Replace the file)$/ })).toHaveFocus();
    });
  });

  it("says a track's upload failed, and why, over the table (VM Website's UP3)", async () => {
    const broken = { ...silent, audio: audio({ state: "failed", plays_from: null, stream_url: null, error_words: "The file runs over 60 minutes." }) };
    routed({ [LIST]: { status: 200, body: { items: [broken], next_cursor: null, total: 1, releases: 1 } } });
    renderApp({ path: "/admin/music/tracks", modules: [discography], session: editor });
    expect(await screen.findByText(`${silent.title} can't play`)).toBeInTheDocument();
    expect(screen.getByText(/^The upload failed\. The file runs over 60 minutes\. Until it plays, it's hidden from its release's page/)).toBeInTheDocument();
  });

  it("gives the new file to its panel, opened again from another track's just before it's up (0.1.9)", async () => {
    const other = fullTrack();
    const made = { ...silent, version: 2, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) };
    const up = later();
    const again = later();
    let reads = 0;
    routed({
      [LIST]: { status: 200, body: { items: [other, silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: () => ((reads += 1) === 1 ? { status: 200, body: silent } : again.answer()),
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: other },
      [`PUT ${TRACK}/audio`]: up.answer,
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.upload(await screen.findByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    expect(await screen.findByText("Finishing…")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Gather Around");
    });
    await userEvent.click(screen.getByRole("button", { name: silent.title }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue(silent.title);
    });
    up.give({ status: 200, body: made });
    expect(await screen.findByText(`The file for ${silent.title} is up. Its stream file is being made.`)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Replace the file" })).toBeEnabled();
  });

  it("refuses a replacement over 500 MB before it's sent", async () => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const input = await screen.findByLabelText("Upload a file", { selector: "input" });
    const huge = new File(["x"], "Huge.wav", { type: "audio/wav" });
    Object.defineProperty(huge, "size", { value: 501 * 1024 * 1024 });
    await userEvent.upload(input, huge);
    await waitFor(() => {
      expect(screen.getAllByText(/The file is over 500 MB/).length).toBeGreaterThan(0);
    });
    expect(sent.some((each) => each.method === "PUT" || each.method === "POST")).toBe(false);
    expect(Bucket.puts).toEqual([]);
  });

  it("asks before it takes theirs when a track's save crossed someone else's", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PATCH ${TRACK}`]: problem(409, "discography.changed", { track: { ...silent, title: "Pray", version: 2 } }),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Pray For You (live)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(screen.getByText("Pray")).toBeInTheDocument();
  });

  it("closes a track's question once the words typed are the ones they saved, with nothing left to send", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PATCH ${TRACK}`]: problem(409, "discography.changed", { track: { ...silent, title: "Pray", version: 2 } }),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Pray For You (live)");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("radio", { name: "Use theirs" })).toBeInTheDocument();

    await userEvent.clear(title);
    await userEvent.type(title, "Pray");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("radio", { name: "Use theirs" })).toBeNull();
    });
    expect(title).toHaveValue("Pray");
  });
});

describe("the Credits board", () => {
  const PEOPLE = {
    items: [
      { id: "81111111-1111-4111-8111-111111111111", version: 1, name: "petro", profile: "unlinked", roster_profile_id: null, credited_for: "Artist, Catalyst", credits: 1 },
      { id: "91111111-1111-4111-8111-111111111111", version: 1, name: "Vibrant Mindz", profile: "collective", roster_profile_id: null, credited_for: "Artist and producer, Unified Vibration", credits: 2 },
    ],
    unlinked: 1,
  };

  it("names who isn't linked, and saves a name's profile state", async () => {
    const sent = routed({
      "GET /api/discography/admin/people": { status: 200, body: PEOPLE },
      "PATCH /api/discography/admin/people/81111111-1111-4111-8111-111111111111": { status: 200, body: { ...PEOPLE, unlinked: 0 } },
    });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    expect(await screen.findByText("“petro” isn't linked to a profile")).toBeInTheDocument();
    expect(screen.getByText("The collective")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Edit petro" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: "Profile" }), "not_member");
    await userEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, profile: "not_member" });
  });

  it("keeps a role credits name, and saves the list in its new order", async () => {
    const sent = routed({
      "GET /api/discography/admin/people": { status: 200, body: PEOPLE },
      "PUT /api/discography/admin/roles": { status: 200, body: { items: [ROLES.items[1], ROLES.items[0]] } },
    });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    expect(await screen.findByText("2 credits")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Edit" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit the roles" }));
    expect(dialog.getByRole("button", { name: "Remove Artist" })).toBeDisabled();
    await userEvent.click(dialog.getByRole("button", { name: "Move Produced by up" }));
    await userEvent.click(dialog.getByRole("button", { name: "Save the roles" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PUT")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PUT") as Request)).toEqual({
      items: [
        { id: PRODUCER, name: "Produced by" },
        { id: ARTIST, name: "Artist" },
      ],
    });
  });
});

describe("the forms' rules", () => {
  it("reads and writes a length as minutes and seconds", () => {
    expect(clock(222_000)).toBe("3:42");
    expect(clock(3_725_000)).toBe("1:02:05");
    expect(clock(null)).toBe("--");
    expect(msOf("3:42")).toBe(222_000);
    expect(msOf("1:02:05")).toBe(3_725_000);
    expect(msOf("3:75")).toBeNull();
    expect(msOf("about 3 minutes")).toBeNull();
  });

  it("sends a year as a number, covers by id and credits without blank rows", () => {
    const form = { ...releaseFormOf(full()), year: "2025", credits: [{ role_id: ARTIST, name: " petro " }, { role_id: ARTIST, name: " " }], links: [" https://open.spotify.com/album/1 ", ""] };
    expect(releaseBody(form, ["year", "credits", "links", "cover"])).toEqual({
      year: 2025,
      credits: [{ role_id: ARTIST, name: "petro" }],
      links: ["https://open.spotify.com/album/1"],
      cover_id: null,
    });
  });

  it("counts a field typed back to its saved value after a save went as the person's", () => {
    const base = releaseFormOf(full({ title: "A" }));
    const sent = { ...base, title: "B" };
    const now = { ...base, title: "A" };
    expect(changed(now, base)).toEqual([]);
    expect(mineOf(now, base, sent)).toEqual(["title"]);
  });

  it("compares lengths by their time and lyrics as typed (CodeRabbit on #145)", () => {
    expect(same("length", "03:42", "3:42")).toBe(true);
    expect(same("length", "3:4x", "3:42")).toBe(false);
    expect(same("length", "", "3:42")).toBe(false);
    expect(same("lyrics", "  Gather round", "Gather round")).toBe(false);
    expect(same("lyrics", "   ", "")).toBe(true);
    expect(same("title", " A ", "A")).toBe(true);
  });

  it("moves a track by its id past the next one shown (CodeRabbit on #145)", () => {
    // A is in the form's order but gone from the server's: C moves above B, not B above A.
    expect(movedTrack(["A", "B", "C"], ["B", "C"], "C", -1)).toEqual(["A", "C", "B"]);
    expect(movedTrack(["A", "B", "C"], ["B", "C"], "B", 1)).toEqual(["A", "C", "B"]);
    expect(movedTrack(["A", "B", "C"], ["B", "C"], "B", -1)).toEqual(["A", "B", "C"]);
  });
});

describe("CodeRabbit on #145", () => {
  const LIST = "GET /api/discography/admin/tracks";
  const TRACK = `/api/discography/admin/tracks/${T2}`;
  const T3 = "a1111111-1111-4111-8111-111111111111";
  const silent = fullTrack({ id: T2, number: 2, title: "Pray For You", slug: "pray-for-you", audio: audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }) });
  const RELEASE_KEY = ["get", "/api/discography/admin/releases/{release_id}"];
  const TRACK_KEY = ["get", "/api/discography/admin/tracks/{track_id}"];

  it("keeps the album editor and what's typed when a read in the background fails", async () => {
    let reads = 0;
    routed({ [`GET ${ONE}`]: () => ((reads += 1) === 1 ? { status: 200, body: full() } : problem(500, "kernel.internal")) });
    const { queryClient } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "Mine");
    await act(async () => {
      await queryClient.invalidateQueries({ queryKey: RELEASE_KEY });
    });
    expect(await screen.findByText("The release couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Mine");
  });

  it("keeps the track panel and what's typed when a read in the background fails", async () => {
    let reads = 0;
    routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: () => ((reads += 1) === 1 ? { status: 200, body: silent } : problem(500, "kernel.internal")),
    });
    const { queryClient } = renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "Lyrics" }), "Pray for you");
    await act(async () => {
      await queryClient.invalidateQueries({ queryKey: TRACK_KEY });
    });
    expect(await screen.findByText("The track couldn't be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Lyrics" })).toHaveValue("Pray for you");
  });

  it("waits for a save before another pick, asks about a field typed back since, and saves it on the way", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    const sent = routed({
      [LIST]: { status: 200, body: { items: [track(), silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack() },
      [`PATCH ${TRACK}`]: () => {
        patches += 1;
        return patches === 1
          ? new Promise<Answer>((resolve) => {
              answer = resolve;
            })
          : { status: 200, body: { ...silent, version: 3 } };
      },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await userEvent.clear(title);
    await userEvent.type(title, "Pray For You");
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    // Nothing asks while the save waits: what to ask about is known once it's answered.
    expect(screen.queryByRole("dialog", { name: "You have changes that aren't saved" })).toBeNull();
    await act(async () => {
      answer({ status: 200, body: { ...silent, title: "B", version: 2 } });
      await Promise.resolve();
    });
    const asking = within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" }));
    await userEvent.click(asking.getByRole("button", { name: "Save and leave" }));
    expect(await screen.findByRole("button", { name: "Gather Around", pressed: true })).toBeInTheDocument();
    expect(await json(sent.filter((each) => each.method === "PATCH")[1] as Request)).toEqual({ version: 2, title: "Pray For You" });
  });

  it("waits for a save before another pick, and goes without asking when nothing was typed since", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [LIST]: { status: 200, body: { items: [track(), silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack() },
      [`PATCH ${TRACK}`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    expect(screen.queryByRole("dialog", { name: "You have changes that aren't saved" })).toBeNull();
    expect(screen.getByRole("button", { name: "Pray For You", pressed: true })).toBeInTheDocument(); // the save first
    await act(async () => {
      answer({ status: 200, body: { ...silent, title: "B", version: 2 } });
      await Promise.resolve();
    });
    expect(await screen.findByRole("button", { name: "Gather Around", pressed: true })).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "You have changes that aren't saved" })).toBeNull();
  });

  it("stays on the track when Stay comes while Save and leave waits", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      [LIST]: { status: 200, body: { items: [track(), silent], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack() },
      [`PATCH ${TRACK}`]: () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: "Lyrics" }), "Pray for you");
    await userEvent.click(screen.getByRole("button", { name: "Gather Around" }));
    const asking = within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" }));
    await userEvent.click(asking.getByRole("button", { name: "Save and leave" }));
    await userEvent.click(asking.getByRole("button", { name: "Stay" }));
    await act(async () => {
      answer({ status: 200, body: { ...silent, version: 2, lyrics: "Pray for you", has_lyrics: true } });
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Lyrics" })).toHaveValue("Pray for you");
    });
    expect(screen.getByRole("button", { name: "Pray For You", pressed: true })).toBeInTheDocument();
  });

  it("asks the album editor's leave when a field was typed back while its save waits, and saves it after that save", async () => {
    let answer: (value: Answer) => void = () => undefined;
    let patches = 0;
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full({ title: "A" }) },
      [`PATCH ${ONE}`]: () => {
        patches += 1;
        return patches === 1
          ? new Promise<Answer>((resolve) => {
              answer = resolve;
            })
          : { status: 200, body: full({ title: "A", version: 3 }) };
      },
      "GET /api/discography/admin/tracks": { status: 200, body: { items: [], next_cursor: null, total: 0, releases: 0 } },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack() },
    });
    const { router } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "B");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await userEvent.clear(title);
    await userEvent.type(title, "A");
    await userEvent.click(screen.getByRole("link", { name: "Gather Around" }));
    const asking = within(await screen.findByRole("dialog", { name: "You have changes that aren't saved" }));
    await userEvent.click(asking.getByRole("button", { name: "Save and leave" }));
    await act(async () => {
      answer({ status: 200, body: full({ title: "B", version: 2 }) });
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin/music/tracks");
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1] as Request)).toEqual({ version: 2, title: "A" });
  });

  it("asks when a new file's answer crosses someone else's save of a field the person changed", async () => {
    routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PUT ${TRACK}/audio`]: { status: 200, body: { ...silent, title: "Their title", version: 2, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) } },
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.upload(screen.getByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("My title");
    expect(screen.getByText("Their title")).toBeInTheDocument(); // the choice; the fields stay at the version they were read at
  });

  it.each(["the form's Save", "Back to the form, then Save"])("asks again when a crossed audio answer is passed by with %s", async (how) => {
    const theirs = { ...silent, title: "Their title", version: 2, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) };
    const sent = routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PUT ${TRACK}/audio`]: { status: 200, body: theirs },
      // The server's version is 2: a save sent from 1 is refused with the track as it is.
      [`PATCH ${TRACK}`]: async (request) => ((await json(request)).version === 2 ? { status: 200, body: { ...theirs, title: "My title", version: 3 } } : problem(409, "discography.changed", { track: theirs })),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const title = await screen.findByRole("textbox", { name: "Title" });
    await userEvent.clear(title);
    await userEvent.type(title, "My title");
    await userEvent.upload(screen.getByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    if (how !== "the form's Save") {
      await userEvent.click(screen.getByRole("button", { name: "Back to the form" }));
      expect(screen.queryByRole("radio", { name: "Keep mine" })).toBeNull();
    }
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    // Sent from the version the person's fields were read at, so the server asks: never over theirs.
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toMatchObject({ version: 1, title: "My title" });
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
  });

  it.each(["the form's Save", "Back to the form, then Save"])("asks again about a crossed SoundCloud link passed by with %s", async (how) => {
    const THEIRS = "https://soundcloud.com/vibrantmindz/their-take";
    const MINE = "https://soundcloud.com/vibrantmindz/my-take";
    const theirs = { ...silent, version: 2, audio: audio({ state: "processing", plays_from: "soundcloud", percent: 0, stream_url: null, soundcloud_url: THEIRS, soundcloud_kind: "track" }) };
    let uploaded = false;
    const sent = routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      // Read again while its stream file is made, the track is as the server has it now.
      [`GET ${TRACK}`]: () => ({ status: 200, body: uploaded ? theirs : silent }),
      [`PUT ${TRACK}/audio`]: () => {
        uploaded = true;
        return { status: 200, body: theirs };
      },
      [`PATCH ${TRACK}`]: async (request) => ((await json(request)).version === 2 ? { status: 200, body: { ...theirs, version: 3 } } : problem(409, "discography.changed", { track: theirs })),
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    await userEvent.type(await screen.findByRole("textbox", { name: /SoundCloud link/ }), MINE);
    await userEvent.upload(screen.getByLabelText("Upload a file", { selector: "input" }), new File(["RIFF"], "v2.wav", { type: "audio/wav" }));
    expect(await screen.findByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
    if (how !== "the form's Save") await userEvent.click(screen.getByRole("button", { name: "Back to the form" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 300)); // a retry, had there been one, is sent by now
    });
    const patches = await Promise.all(sent.filter((each) => each.method === "PATCH").map((each) => json(each)));
    expect(patches.map((each) => each.version)).toEqual([1]); // refused, and never sent again over theirs
    expect(screen.getByRole("radio", { name: "Keep mine" })).toBeInTheDocument();
  });

  it("names the tracks, not their ids, when two orders cross", async () => {
    const three = full({ tracks: [...full().tracks, track({ id: T3, number: 3, title: "Third One", slug: "third-one" })] });
    routed({
      [`GET ${ONE}`]: { status: 200, body: three },
      [`PATCH ${ONE}`]: problem(409, "discography.changed", { release: { ...three, version: 2, tracks: [three.tracks[1], three.tracks[0], three.tracks[2]] } }),
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Move Third One up" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    expect(await screen.findByText("Pray For You, Gather Around, Third One")).toBeInTheDocument();
    expect(screen.getByText("Gather Around, Third One, Pray For You")).toBeInTheDocument();
  });

  it("refreshes the Tracks table once a stream file is ready, and an untouched length follows", async () => {
    const LINK = "https://soundcloud.com/vibrantmindz/pray-for-you";
    const making = { ...silent, audio: audio({ state: "processing", plays_from: "soundcloud", percent: 40, stream_url: null, soundcloud_url: LINK, soundcloud_kind: "track", duration_ms: 220_000 }) };
    const ready = { ...silent, audio: audio({ soundcloud_url: LINK, soundcloud_kind: "track" }) };
    let reads = 0;
    let lists = 0;
    routed({
      [LIST]: () => ({ status: 200, body: { items: [(lists += 1) === 1 ? making : ready], next_cursor: null, total: 1, releases: 1 } }),
      [`GET ${TRACK}`]: () => ({ status: 200, body: (reads += 1) === 1 ? making : ready }),
    });
    const { queryClient } = renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    expect(await screen.findByRole("textbox", { name: "Length" })).toHaveValue("3:40");
    await act(async () => {
      await queryClient.invalidateQueries({ queryKey: TRACK_KEY });
    });
    await waitFor(() => {
      expect(lists).toBe(2);
    });
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("keeps a person's editor open while its save waits, and takes in their change after a conflict", async () => {
    const PEOPLE_ROUTE = "GET /api/discography/admin/people";
    const PERSON = "81111111-1111-4111-8111-111111111111";
    const petro = { id: PERSON, version: 1, name: "petro", profile: "unlinked", roster_profile_id: null, credited_for: "Artist, Catalyst", credits: 1 };
    let lists = 0;
    let patches = 0;
    let answer: (value: Answer) => void = () => undefined;
    const sent = routed({
      [PEOPLE_ROUTE]: () => ({ status: 200, body: { items: [(lists += 1) === 1 ? petro : { ...petro, version: 2, name: "Petro D" }], unlinked: 1 } }),
      [`PATCH /api/discography/admin/people/${PERSON}`]: () => {
        patches += 1;
        if (patches === 1) return problem(409, "discography.changed");
        return new Promise<Answer>((resolve) => {
          answer = resolve;
        });
      },
    });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Edit petro" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: "Profile" }), "not_member");
    await userEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(dialog.getByRole("textbox", { name: "Name" })).toHaveValue("Petro D");
    });
    await userEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(patches).toBe(2);
    });
    expect(await json(sent.filter((each) => each.method === "PATCH")[1] as Request)).toEqual({ version: 2, profile: "not_member" });
    expect(dialog.getByRole("button", { name: "Cancel" })).toBeDisabled();
    answer({ status: 200, body: { items: [{ ...petro, version: 3, name: "Petro D", profile: "not_member" }], unlinked: 0 } });
  });

  it("won't save a role credits name with its name blanked", async () => {
    const sent = routed({ "GET /api/discography/admin/people": { status: 200, body: { items: [], unlinked: 0 } } });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit the roles" }));
    await userEvent.clear(dialog.getByRole("textbox", { name: "Role 1" }));
    await userEvent.click(dialog.getByRole("button", { name: "Save the roles" }));
    expect(await dialog.findByText("Credits name this role: give it a name.")).toBeInTheDocument();
    expect(sent.some((each) => each.method === "PUT")).toBe(false);
  });

  it("keeps the new release dialog until its draft is made", async () => {
    let answer: (value: Answer) => void = () => undefined;
    routed({
      "GET /api/discography/admin/releases": { status: 200, body: { items: [] } },
      "POST /api/discography/admin/releases": () =>
        new Promise<Answer>((resolve) => {
          answer = resolve;
        }),
    });
    renderApp({ path: "/admin/music", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "New release" }));
    const dialog = within(await screen.findByRole("dialog", { name: "New release" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Title" }), "Catalyst");
    await userEvent.click(dialog.getByRole("button", { name: "Make the draft" }));
    expect(dialog.getByRole("button", { name: "Cancel" })).toBeDisabled();
    answer({ status: 201, body: full({ title: "Catalyst" }) });
  });

  it("says so when the artist's links can't be read", async () => {
    routed({
      "GET /api/discography/releases": { status: 200, body: { items: [card()], next_cursor: null } },
      "GET /api/discography/links": problem(500, "kernel.internal"),
    });
    renderApp({ path: "/music", modules: [discography] });
    expect(await screen.findByText("The artist's links couldn't be loaded.")).toBeInTheDocument();
  });
});

describe("the boards' grids (0.1.2, VM Website's D2)", () => {
  it("draws a credit's role as wide as its words, and leaves the link rows their own grid (cubic on #159)", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ links: [{ platform: "spotify", label: "Spotify", url: "https://open.spotify.com/album/1" }] }) } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const link = (await screen.findByLabelText("Link 1")).closest("li");
    const credit = screen.getByLabelText("Role").closest("li");
    expect(credit).toHaveClass("mf-music-credit", "mf-music-credit--role");
    expect(link).toHaveClass("mf-music-credit");
    expect(link).not.toHaveClass("mf-music-credit--role");
  });
});

describe("the boards' words (0.1.2, VM Website's K3)", () => {
  it("calls a track that plays Live, as the boards do", () => {
    expect(trackState(audio({ plays_from: "soundcloud", state: "none" }))).toEqual({ label: "Live", tone: "success" });
    expect(trackState(audio({ plays_from: null, state: "processing" }))).toEqual({ label: "Processing", tone: "info" });
    expect(trackState(audio({ plays_from: null, state: "none" }))).toEqual({ label: "Can't play", tone: "danger" });
  });
});

describe("the boards' row names (0.1.3, the kit's rowHeader)", () => {
  it("names each track's row by its title, with its release under it", async () => {
    routed({ "GET /api/discography/admin/tracks": { status: 200, body: { items: [track(), track({ id: T2, number: 2, title: "Pray For You", slug: "pray-for-you" })], next_cursor: null, total: 2, releases: 1 } } });
    renderApp({ path: "/admin/music/tracks", modules: [discography], session: editor });

    const table = await screen.findByRole("table", { name: "Tracks" });
    const names = within(table).getAllByRole("rowheader");
    expect(names.map((each) => each.textContent)).toEqual(["Gather AroundUnified Vibration", "Pray For YouUnified Vibration"]);
    for (const row of within(table).getAllByRole("row").slice(1)) expect(within(row).getAllByRole("rowheader")).toHaveLength(1);
    expect(within(names[1] as HTMLElement).getByRole("button", { name: "Pray For You" })).toBeInTheDocument();
  });

  it("names each person's row on Credits by their name", async () => {
    routed({
      "GET /api/discography/admin/people": {
        status: 200,
        body: {
          items: [
            { id: "81111111-1111-4111-8111-111111111111", version: 1, name: "petro", profile: "unlinked", roster_profile_id: null, credited_for: "Artist, Catalyst", credits: 1 },
            { id: "91111111-1111-4111-8111-111111111111", version: 1, name: "Vibrant Mindz", profile: "collective", roster_profile_id: null, credited_for: "Artist, Unified Vibration", credits: 2 },
          ],
          unlinked: 1,
        },
      },
    });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    const table = await screen.findByRole("table", { name: "People credited" });
    expect(within(table).getAllByRole("rowheader").map((each) => each.textContent)).toEqual(["petro", "Vibrant Mindz"]);
  });
});

describe("the boards' row editors (0.1.3, CodeRabbit on #145)", () => {
  const ALICE = { role_id: ARTIST, role: "Artist", person_id: "a1111111-1111-4111-8111-111111111111", name: "Alice", profile: "not_member" as const };
  const BEN = { role_id: PRODUCER, role: "Produced by", person_id: "b1111111-1111-4111-8111-111111111111", name: "Ben", profile: "not_member" as const };

  it("keeps a credit's own row as the one before it goes, and puts the focus in the row that took its place", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ credits: [ALICE, BEN] }) } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const bens = (await screen.findAllByRole("textbox", { name: "Name" }))[1] as HTMLElement;
    expect(bens).toHaveValue("Ben");
    screen.getByRole("button", { name: "Remove the credit Alice" }).focus();
    await userEvent.keyboard("{Enter}");

    const [left] = screen.getAllByRole("textbox", { name: "Name" });
    expect(left).toBe(bens); // Ben's own row, not Alice's handed on
    expect(screen.getByRole("combobox", { name: "Role" })).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Remove the credit Alice" })).not.toBeInTheDocument();

    screen.getByRole("button", { name: "Remove the credit Ben" }).focus();
    await userEvent.keyboard("{Enter}");
    expect(screen.getByRole("button", { name: "Add a credit" })).toHaveFocus();
  });

  it("keeps a streaming link's own row as the one before it goes, and puts the focus in its place", async () => {
    const links = [
      { platform: "spotify" as const, label: "Spotify", url: "https://open.spotify.com/album/1" },
      { platform: "bandcamp" as const, label: "Bandcamp", url: "https://band.bandcamp.com/album/one" },
    ];
    routed({ [`GET ${ONE}`]: { status: 200, body: full({ links }) } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const second = await screen.findByLabelText("Link 2");
    screen.getByRole("button", { name: "Remove link 1" }).focus();
    await userEvent.keyboard("{Enter}");

    const left = screen.getByLabelText("Link 1");
    expect(left).toBe(second);
    expect(left).toHaveValue("https://band.bandcamp.com/album/one");
    expect(left).toHaveFocus();
  });

  it("keeps a new role's own row as a new one before it goes", async () => {
    routed({ "GET /api/discography/admin/people": { status: 200, body: { items: [], unlinked: 0 } } });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit the roles" }));
    await userEvent.click(dialog.getByRole("button", { name: "Add a role" }));
    await userEvent.click(dialog.getByRole("button", { name: "Add a role" }));
    await userEvent.type(dialog.getByRole("textbox", { name: "Role 3" }), "Mixed by");
    await userEvent.type(dialog.getByRole("textbox", { name: "Role 4" }), "Strings");
    const strings = dialog.getByRole("textbox", { name: "Role 4" });
    dialog.getByRole("button", { name: "Remove Mixed by" }).focus();
    await userEvent.keyboard("{Enter}");

    expect(dialog.getByRole("textbox", { name: "Role 3" })).toBe(strings);
    expect(strings).toHaveValue("Strings");
    expect(strings).toHaveFocus();
  });
});

describe("the boards' parts (0.1.3, VM Website's P2 and P4)", () => {
  it("draws the Music settings' switches as the kit's rows, touching (P2)", async () => {
    routed({
      "GET /api/discography/admin/releases": { status: 200, body: { items: [] } },
      "GET /api/kernel/admin/settings/discography": { status: 200, body: { id: "discography", version: 1, values: { stream_bitrate_kbps: 256, show_explicit_badge: true, show_lyrics: true }, fields: [] } },
    });
    renderApp({ path: "/admin/music", modules: [discography], session: admin });

    const lyrics = (await screen.findByRole("switch", { name: "Show lyrics on release pages" })).closest(".mf-switch-row");
    const label = screen.getByRole("switch", { name: "Parental Advisory label" }).closest(".mf-switch-row");
    expect(lyrics?.parentElement).toHaveClass("mf-switch-rows");
    expect(label?.parentElement).toBe(lyrics?.parentElement);
  });

  it("draws the track panel's Save small, as the panel's other buttons (P4)", async () => {
    routed({
      "GET /api/discography/admin/tracks": { status: 200, body: { items: [track()], next_cursor: null, total: 1, releases: 1 } },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack({}) },
    });
    renderApp({ path: `/admin/music/tracks?track=${T1}`, modules: [discography], session: editor });

    expect(await screen.findByRole("button", { name: "Save" })).toHaveClass("mf-button--small");
  });

  it("draws the track panel's Open the release as the kit's quiet link (0.1.4, VM Website's K11)", async () => {
    routed({
      "GET /api/discography/admin/tracks": { status: 200, body: { items: [track()], next_cursor: null, total: 1, releases: 1 } },
      [`GET /api/discography/admin/tracks/${T1}`]: { status: 200, body: fullTrack({}) },
    });
    renderApp({ path: `/admin/music/tracks?track=${T1}`, modules: [discography], session: editor });

    const open = await screen.findByRole("link", { name: "Open the release" });
    expect(open).toHaveClass("mf-quiet-link");
    expect(open).toHaveAttribute("href", `/admin/music/${ID}`);
  });
});

describe("Bandcamp's own player (0.1.5)", () => {
  const PLAYER = { "GET /api/audio-player/settings": { status: 200, body: { autoplay_next: true, count_after_seconds: 30 } } };
  const ON = ["discography", "audio-player"];
  const BANDCAMP = "https://exampleband.bandcamp.com/track/boom-bap-piff#bandcamp-track=987654321";
  const ALBUM = "https://exampleband.bandcamp.com/album/unified-vibration#bandcamp-album=1234567";
  const CODE =
    '<iframe style="border: 0; width: 100%; height: 120px;" src="https://bandcamp.com/EmbeddedPlayer/track=987654321/size=large/bgcol=ffffff/linkcol=0687f5/tracklist=false/artwork=small/transparent=true/" seamless><a href="https://exampleband.bandcamp.com/track/boom-bap-piff">Boom Bap Piff</a></iframe>';
  const [UPLOADED, OTHER] = LIVE.tracks as [LiveRelease["tracks"][number], LiveRelease["tracks"][number]];
  const ON_BANDCAMP = { ...OTHER, plays_from: "bandcamp" as const, stream_url: null, soundcloud_url: null, soundcloud_kind: null, bandcamp_url: BANDCAMP, duration_ms: 229_000 };
  const RELEASE: LiveRelease = { ...LIVE, tracks: [UPLOADED, ON_BANDCAMP] };
  const bandcampAudio = audio({ state: "none", plays_from: "bandcamp", stream_url: null, master_name: null, master_bytes: null, bandcamp_url: BANDCAMP, duration_ms: 229_000 });

  beforeEach(() => {
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
    vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    document.cookie = `${CONSENT_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax; Secure`;
  });

  it("gives a Bandcamp track's row its Listen, then Bandcamp's frame, and takes turns with the album", async () => {
    routed({ ...PLAYER, "GET /api/discography/releases/unified-vibration": { status: 200, body: RELEASE } });
    const user = userEvent.setup();
    renderApp({ path: "/music/unified-vibration", modules: [discography], on: ON });

    expect(await screen.findByRole("heading", { level: 1, name: "Unified Vibration" })).toBeInTheDocument();
    const [first, second] = screen.getAllByRole("listitem").filter((row) => row.classList.contains("mf-music-track")) as [HTMLElement, HTMLElement];
    expect(within(second).queryByRole("button", { name: /^Play 02/ })).toBeNull(); // audio-player can't play it
    expect(within(second).getByText("Plays from Bandcamp, which may set cookies.")).toBeInTheDocument();
    expect(document.querySelector("iframe")).toBeNull(); // nothing from Bandcamp until Listen
    // The dock's queue goes on without it.
    expect(within(screen.getByRole("region", { name: "Player" })).getByText("Gather Around")).toBeInTheDocument();

    await user.click(within(first).getByRole("button", { name: "Play 01 Gather Around" }));
    expect(await within(first).findByRole("button", { name: "Pause 01 Gather Around" })).toBeInTheDocument();
    await user.click(within(second).getByRole("button", { name: "Listen: 02 Boom Bap Piff" }));
    const frame = await within(second).findByTitle("Bandcamp player: 02 Boom Bap Piff");
    expect(frame.getAttribute("src")).toContain("https://bandcamp.com/EmbeddedPlayer/track=987654321/");
    expect(document.activeElement).toBe(frame.parentElement); // the focus goes on from the frame
    expect(document.cookie).toContain(`${CONSENT_COOKIE}=media`);
    // Listen took the turn: the album paused.
    expect(await within(first).findByRole("button", { name: "Play 01 Gather Around" })).toBeInTheDocument();

    // The album starting takes it back: the frame goes, and with it Bandcamp's sound.
    await user.click(within(first).getByRole("button", { name: "Play 01 Gather Around" }));
    expect(await within(second).findByRole("button", { name: "Listen: 02 Boom Bap Piff" })).toBeInTheDocument();
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("forgets its Listen when media is withdrawn, so a later grant doesn't open the frame by itself (cubic on #174)", async () => {
    routed({ ...PLAYER, "GET /api/discography/releases/unified-vibration": { status: 200, body: RELEASE } });
    const user = userEvent.setup();
    renderApp({ path: "/music/unified-vibration", modules: [discography], on: ON });

    await user.click(await screen.findByRole("button", { name: "Listen: 02 Boom Bap Piff" }));
    expect(await screen.findByTitle("Bandcamp player: 02 Boom Bap Piff")).toBeInTheDocument();
    // The visitor withdraws media elsewhere (the site's cookie choices), then grants it again.
    await act(async () => {
      document.cookie = `${CONSENT_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax; Secure`;
      window.dispatchEvent(new Event("focus"));
      await Promise.resolve();
    });
    await waitFor(() => {
      expect(document.querySelector("iframe")).toBeNull();
    });
    await act(async () => {
      document.cookie = `${CONSENT_COOKIE}=media; Path=/; SameSite=Lax; Secure`;
      window.dispatchEvent(new Event("focus"));
      await Promise.resolve();
    });
    expect(await screen.findByRole("button", { name: "Listen: 02 Boom Bap Piff" })).toBeInTheDocument();
    expect(document.querySelector("iframe")).toBeNull();
  });

  it("gives a Bandcamp track's page its Listen in place of the player's bar", async () => {
    const shown: LiveTrack = {
      ...ON_BANDCAMP,
      release: { title: "Unified Vibration", slug: "unified-vibration", kind: "album", path: "/music/unified-vibration" },
      artist_line: "Vibrant Mindz",
      cover: null,
      peaks: null,
      lyrics: null,
      credits: [],
    };
    routed({ ...PLAYER, "GET /api/discography/releases/unified-vibration/tracks/boom-bap-piff": { status: 200, body: shown } });
    renderApp({ path: "/music/unified-vibration/boom-bap-piff", modules: [discography], on: ON });

    expect(await screen.findByRole("heading", { level: 1, name: "Boom Bap Piff" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Player" })).toBeNull();
    expect(screen.getByText("3:49")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Listen: Boom Bap Piff" }));
    expect(await screen.findByTitle("Bandcamp player: Boom Bap Piff")).toBeInTheDocument();
  });

  it("shows it the same with audio-player off", async () => {
    routed({ "GET /api/discography/releases/unified-vibration": { status: 200, body: RELEASE } });
    renderApp({ path: "/music/unified-vibration", modules: [discography] });
    expect(await screen.findByRole("button", { name: "Listen: 02 Boom Bap Piff" })).toBeInTheDocument();
    expect(document.querySelectorAll("audio")).toHaveLength(1); // the upload's own, in the browser's player
  });

  it("calls a Bandcamp track Bandcamp, and Live", () => {
    expect(audioWords(bandcampAudio)).toBe("Bandcamp");
    expect(audioWords({ ...bandcampAudio, state: "failed" })).toBe("Bandcamp (the upload failed)");
    expect(trackState(bandcampAudio)).toEqual({ label: "Live", tone: "success" });
  });

  it("pastes a track's embed code, sends it as pasted, and says under the field why one is refused", async () => {
    const TRACK = `/api/discography/admin/tracks/${T2}`;
    const picked = fullTrack({ id: T2, number: 2, title: "Boom Bap Piff", slug: "boom-bap-piff", audio: audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }) });
    const words = "That isn't a Bandcamp track's embed code. On the track's Bandcamp page, choose Share, then Embed, and copy the code.";
    let tries = 0;
    const sent = routed({
      "GET /api/discography/admin/tracks": { status: 200, body: { items: [track(), picked], next_cursor: null, total: 2, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: picked },
      [`PATCH ${TRACK}`]: () => {
        tries += 1;
        return tries === 1
          ? problem(422, "discography.not_bandcamp", { errors: { bandcamp_url: [words] } })
          : { status: 200, body: fullTrack({ ...picked, version: 2, audio: bandcampAudio }) };
      },
    });
    const user = userEvent.setup();
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor });

    const field = await screen.findByRole("textbox", { name: "Bandcamp player" });
    expect(field).toHaveAccessibleDescription(
      "Paste the embed code from its Bandcamp page (Share, then Embed). It plays in Bandcamp's own player when the track has no upload or SoundCloud link.",
    );
    await user.click(field);
    await user.paste(CODE);
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, bandcamp_url: CODE });

    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.getByRole("textbox", { name: "Bandcamp player" })).toHaveValue(BANDCAMP); // kept as its link
    });
    expect(screen.getByRole("textbox", { name: "Length" })).toHaveValue("3:49");
  });

  it("pastes the album's player beside its words, and says its tracks play from Bandcamp", async () => {
    const tracks = [track(), track({ id: T2, number: 2, title: "Boom Bap Piff", slug: "boom-bap-piff", audio: bandcampAudio })];
    const sent = routed({
      [`GET ${ONE}`]: { status: 200, body: full({ tracks }) },
      [`PATCH ${ONE}`]: { status: 200, body: full({ version: 2, tracks, bandcamp_url: ALBUM }) },
    });
    const user = userEvent.setup();
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });

    const field = await screen.findByRole("textbox", { name: "Bandcamp player" });
    expect(field).toHaveAccessibleDescription(
      "Paste the album's embed code from Bandcamp (Share, then Embed). Its tracks with no upload or SoundCloud link play in Bandcamp's own player.",
    );
    expect(
      screen.getByText("Each track plays from an uploaded file or a SoundCloud link, else Bandcamp's own player; an upload gets a stream file and a waveform made from it."),
    ).toBeInTheDocument();
    expect(screen.getByText("Bandcamp · 3:49")).toBeInTheDocument();
    await user.click(field);
    await user.paste(ALBUM);
    await user.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, bandcamp_url: ALBUM });
  });
});

describe("a credit linked to a member (0.1.8)", () => {
  const PERSON = "81111111-1111-4111-8111-111111111111";
  const MEMBER = "a2222222-2222-4222-8222-222222222222";
  const OTHER = "b3333333-3333-4333-8333-333333333333";
  const PEOPLE_ROUTE = "GET /api/discography/admin/people";
  const MEMBERS_ROUTE = "GET /api/discography/admin/members";
  const SAVE_ROUTE = `PATCH /api/discography/admin/people/${PERSON}`;
  const petro: AdminPerson = { id: PERSON, version: 1, name: "petro", profile: "unlinked", roster_profile_id: null, member: null, credited_for: "Artist, Catalyst", credits: 1 };
  const destroyer = { id: MEMBER, name: "petroTHAdestroyer", line: "MC and producer", image: null, shown: true };
  const tone = { id: OTHER, name: "J Tone", line: "", image: null, shown: false };
  const people = (items: AdminPerson[], on = true) => ({ status: 200, body: { items, unlinked: items.filter((each) => each.profile === "unlinked").length, members_on: on } });
  const found = (items: unknown[], next: string | null = null) => ({ status: 200, body: { items, next_cursor: next } });
  const linked = (state: "shown" | "hidden" | "gone", extra: Partial<AdminPerson> = {}): AdminPerson => ({
    ...petro,
    profile: "member",
    roster_profile_id: MEMBER,
    member: { id: MEMBER, name: state === "gone" ? null : "petroTHAdestroyer", line: "", image: null, state },
    ...extra,
  });

  function profileCell(name: string): HTMLElement {
    const row = screen.getByRole("rowheader", { name }).closest("tr") as HTMLElement;
    return within(row).getAllByRole("cell")[0] as HTMLElement;
  }

  it("offers Link it on the note, opening that name on the member search, and saves the pick", async () => {
    const sent = routed({
      [PEOPLE_ROUTE]: people([petro]),
      [MEMBERS_ROUTE]: found([destroyer, tone]),
      [SAVE_ROUTE]: people([linked("shown", { version: 2 })]),
    });
    const user = userEvent.setup();
    const { router } = renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    const link = await screen.findByRole("link", { name: "Link it" });
    expect(link).toHaveAttribute("href", `/admin/music/credits?link=${PERSON}`);
    await user.click(link);
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    expect(dialog.getByRole("combobox", { name: "Profile" })).toHaveValue("member");
    expect(dialog.getByRole("searchbox", { name: "Search members" })).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Save" })).toBeDisabled();
    expect((await dialog.findByRole("button", { name: "Choose J Tone" })).closest("li")).toHaveTextContent("Hidden");
    await user.click(dialog.getByRole("button", { name: "Choose petroTHAdestroyer" }));
    expect(dialog.getByRole("button", { name: "Chosen: petroTHAdestroyer" })).toBeInTheDocument();
    await user.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, member_id: MEMBER });
    expect(router.state.location.search).toBe("");
  });

  it("searches as it's typed, and loads the next page of members", async () => {
    const sent = routed({
      [PEOPLE_ROUTE]: people([petro]),
      [MEMBERS_ROUTE]: (request) => {
        const asked = new URL(request.url).searchParams;
        if (asked.get("q") === "tone") return found([tone]);
        return asked.get("cursor") === "20" ? found([tone]) : found([destroyer], "20");
      },
    });
    const user = userEvent.setup();
    renderApp({ path: `/admin/music/credits?link=${PERSON}`, modules: [discography], session: editor });

    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    await user.click(await dialog.findByRole("button", { name: "Load more" }));
    expect(await dialog.findByRole("button", { name: "Choose J Tone" })).toBeInTheDocument();
    await user.type(dialog.getByRole("searchbox", { name: "Search members" }), "tone");
    await waitFor(() => {
      expect(dialog.queryByRole("button", { name: /petroTHAdestroyer/ })).toBeNull();
    });
    const asked = sent.filter((each) => each.url.includes("/admin/members")).map((each) => new URL(each.url).search);
    expect(asked).toContain("?cursor=20");
    expect(asked).toContain("?q=tone");
  });

  it("says nothing of members while the site has none", async () => {
    routed({ [PEOPLE_ROUTE]: people([petro], false) });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    expect(await screen.findByText("“petro” isn't linked to a profile")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Link it" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Edit petro" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    expect(dialog.queryByRole("option", { name: "A member's profile" })).toBeNull();
    expect(dialog.queryByRole("searchbox")).toBeNull();
  });

  it("says each linked name's member and whether the site links to them", async () => {
    routed({
      [PEOPLE_ROUTE]: people([
        linked("shown", { id: "c1111111-1111-4111-8111-111111111111", name: "petro" }),
        linked("shown", { id: "c2222222-2222-4222-8222-222222222222", name: "PetroThaDestroyer" }),
        linked("hidden", { id: "c3333333-3333-4333-8333-333333333333", name: "petroDESTROYS" }),
        linked("gone", { id: "c4444444-4444-4444-8444-444444444444", name: "Rob" }),
      ]),
    });
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await screen.findByRole("rowheader", { name: "petro" });
    expect(profileCell("petro").textContent).toBe("A member's profilepetroTHAdestroyer");
    expect(profileCell("PetroThaDestroyer").textContent).toBe("A member's profile"); // the same name: said once
    expect(profileCell("petroDESTROYS").textContent).toBe("A member's profilepetroTHAdestroyerHidden: no link on the site");
    expect(profileCell("Rob").textContent).toBe("A member's profileGone from the site");
  });

  it("says a linked name has no link while the members are off, and unlinks it", async () => {
    const off = linked("shown", { member: null });
    const sent = routed({ [PEOPLE_ROUTE]: people([off], false), [SAVE_ROUTE]: people([petro], false) });
    const user = userEvent.setup();
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await screen.findByRole("rowheader", { name: "petro" });
    expect(profileCell("petro").textContent).toBe("A member's profileMembers are off: no link on the site");
    await user.click(screen.getByRole("button", { name: "Edit petro" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    expect(dialog.getByRole("combobox", { name: "Profile" })).toHaveValue("member");
    expect(dialog.queryByRole("searchbox")).toBeNull();
    await user.selectOptions(dialog.getByRole("combobox", { name: "Profile" }), "unlinked");
    await user.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, profile: "unlinked" });
  });

  it("shows a linked name's member in its editor, and saves another one", async () => {
    const sent = routed({
      [PEOPLE_ROUTE]: people([linked("shown")]),
      [MEMBERS_ROUTE]: found([destroyer, { ...tone, shown: true }]),
      [SAVE_ROUTE]: people([linked("shown", { version: 2 })]),
    });
    const user = userEvent.setup();
    renderApp({ path: "/admin/music/credits", modules: [discography], session: editor });

    await user.click(await screen.findByRole("button", { name: "Edit petro" }));
    const dialog = within(await screen.findByRole("dialog", { name: "Edit petro" }));
    expect(dialog.getByText("Linked to petroTHAdestroyer.")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(await dialog.findByRole("button", { name: "Chosen: petroTHAdestroyer" })).toBeInTheDocument();
    await user.click(dialog.getByRole("button", { name: "Choose J Tone" }));
    await user.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 1, member_id: OTHER });
  });

  it("links a credit's name to the member's page on a release and a track, and only while it has one", async () => {
    const credits = [
      { role: "Artist", name: "petro", path: "/collective/petro" },
      { role: "Mastered by", name: "Rob Beaton", path: null },
    ];
    const shown: LiveTrack = {
      ...(LIVE.tracks[0] as LiveRelease["tracks"][number]),
      release: { title: "Unified Vibration", slug: "unified-vibration", kind: "album", path: "/music/unified-vibration" },
      artist_line: "Vibrant Mindz",
      cover: null,
      peaks: null,
      lyrics: null,
      credits,
    };
    routed({
      "GET /api/discography/releases/unified-vibration": { status: 200, body: { ...LIVE, credits } },
      "GET /api/discography/releases/unified-vibration/tracks/gather-around": { status: 200, body: shown },
    });
    const first = renderApp({ path: "/music/unified-vibration", modules: [discography] });
    expect(await screen.findByRole("link", { name: "petro" })).toHaveAttribute("href", "/collective/petro");
    expect(screen.queryByRole("link", { name: "Rob Beaton" })).toBeNull();
    expect(screen.getByText("Mastered by: Rob Beaton")).toBeInTheDocument();
    first.unmount();

    renderApp({ path: "/music/unified-vibration/gather-around", modules: [discography] });
    expect(await screen.findByRole("link", { name: "petro" })).toHaveAttribute("href", "/collective/petro");
    expect(screen.queryByRole("link", { name: "Rob Beaton" })).toBeNull();
  });
});

describe("leaving Music while a song is going up (the owner, 2026-12-24)", () => {
  const LIST = "GET /api/discography/admin/tracks";
  const silent = fullTrack({ id: T2, number: 2, title: "Pray For You", slug: "pray-for-you", audio: audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }) });
  const wav = (name: string) => new File(["RIFF"], name, { type: "audio/wav" });

  /** `files` picked at `label`, and the `nth` PUT on its way. */
  async function send(label: string, files: File[], nth = 1) {
    await userEvent.upload(await screen.findByLabelText(label, { selector: "input" }), files);
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(nth);
    });
  }

  /** Whether a closed tab or a reload gets the browser's own question. */
  function asksBeforeClosing(): boolean {
    const closing = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(closing);
    return closing.defaultPrevented;
  }

  /** The page at `path` left for the Dashboard, with nothing asked. */
  async function leave(router: ReturnType<typeof renderApp>["router"]) {
    void router.navigate("/admin");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
      expect(document.querySelector("input[type=file]")).toBeNull(); // drawn until the Dashboard's code is here
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  }

  it("goes on with an album's songs on another page, where a closed tab still asks, and says once they're up", async () => {
    Bucket.held = true;
    const last = later();
    let made = 0;
    routed({
      [`GET ${ONE}`]: { status: 200, body: full() },
      [`POST ${ONE}/tracks/upload`]: () => ((made += 1) === 1 ? { status: 201, body: fullTrack({ title: "One" }) } : last.answer()),
    });
    const { router } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor, strict: true });
    await screen.findByLabelText("Upload tracks", { selector: "input" });
    expect(asksBeforeClosing()).toBe(false);
    await send("Upload tracks", [wav("One.wav"), wav("Two.wav")]);
    expect(asksBeforeClosing()).toBe(true);

    await leave(router);
    expect(put().aborted).toBe(false);
    expect(asksBeforeClosing()).toBe(true);
    act(() => {
      put().land();
    });
    await waitFor(() => {
      expect(Bucket.puts).toHaveLength(2);
    });
    expect(asksBeforeClosing()).toBe(true);
    act(() => {
      put(1).land();
    });
    // In the bucket, its track is made whether the tab is there or not.
    await waitFor(() => {
      expect(made).toBe(2);
      expect(asksBeforeClosing()).toBe(false);
    });
    last.give({ status: 201, body: fullTrack({ title: "Two" }) });
    expect(await screen.findByText(`2 tracks are up in ${full().title}. Their stream files are being made.`)).toBeInTheDocument();
  });

  it("asks before the tab closes between two songs, while the first one's track is being made", async () => {
    Bucket.held = true;
    const first = later();
    routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: first.answer });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await send("Upload tracks", [wav("One.wav"), wav("Two.wav")]);
    act(() => {
      put().land();
    });
    expect(await screen.findByText("Finishing…")).toBeInTheDocument();
    expect(asksBeforeClosing()).toBe(true);
    // Given up, the second one is nothing to lose, though the first one's track is still being made.
    await userEvent.click(screen.getByRole("button", { name: "Cancel the rest" }));
    expect(asksBeforeClosing()).toBe(false);
    first.give({ status: 201, body: fullTrack({ title: "One" }) });
    expect(await screen.findByText("The track is up. Its stream file is being made.")).toBeInTheDocument();
    expect(Bucket.puts).toHaveLength(1);
  });

  it("lets the tab go once an album's songs are cancelled", async () => {
    Bucket.held = true;
    routed({ [`GET ${ONE}`]: { status: 200, body: full() } });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await send("Upload tracks", [wav("One.wav"), wav("Two.wav")]);
    await userEvent.click(screen.getByRole("button", { name: "Cancel all 2" }));
    await waitFor(() => {
      expect(asksBeforeClosing()).toBe(false);
    });
    expect(Bucket.puts).toHaveLength(1);
  });

  // The page's own list of what didn't go up goes with the page.
  for (const [what, names, said] of [
    ["the song that didn't go up", ["One.wav"], `One.wav didn't go up to ${full().title}. That isn't audio this site reads.`],
    ["every song that didn't", ["One.wav", "Two.wav"], `2 files didn't go up to ${full().title}. One.wav: That isn't audio this site reads. Two.wav: That isn't audio this site reads.`],
  ] as const) {
    it(`names ${what} on the page they've gone to`, async () => {
      Bucket.held = true;
      routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: problem(415, "discography.not_audio", { detail: "That isn't audio this site reads." }) });
      const { router } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor, strict: true });
      await send("Upload tracks", names.map(wav));
      await leave(router);
      for (const nth of names.keys()) {
        await waitFor(() => {
          expect(Bucket.puts).toHaveLength(nth + 1);
        });
        act(() => {
          put(nth).land();
        });
      }
      const note = await screen.findByText(said);
      expect(note.closest("[aria-live]")).toHaveAttribute("aria-live", "assertive");
      expect(asksBeforeClosing()).toBe(false);
    });
  }

  it("says what failed in the album's list alone while its page is open", async () => {
    routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: problem(415, "discography.not_audio", { detail: "That isn't audio this site reads." }) });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor, strict: true });
    await send("Upload tracks", [wav("One.wav")]);
    expect(await screen.findByRole("list", { name: "Files that didn't go up" })).toHaveTextContent("One.wav: That isn't audio this site reads.");
    expect(screen.queryByText(/didn't go up/)).toBeNull();
  });

  it("asks about an album's unsaved fields alone, and leaving without them keeps its song going", async () => {
    Bucket.held = true;
    routed({ [`GET ${ONE}`]: { status: 200, body: full() }, [`POST ${ONE}/tracks/upload`]: { status: 201, body: fullTrack({ title: "One" }) } });
    const { router } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    await send("Upload tracks", [wav("One.wav")]);
    void router.navigate("/admin");
    const asking = await screen.findByRole("dialog", { name: "You have changes that aren't saved" });
    expect(asking).toHaveTextContent("This release has changes that aren't saved.");
    await userEvent.click(within(asking).getByRole("button", { name: "Leave without saving" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/admin");
    });
    expect(put().aborted).toBe(false);
    act(() => {
      put().land();
    });
    expect(await screen.findByText(`The track is up in ${full().title}. Its stream file is being made.`)).toBeInTheDocument();
  });

  it("goes on with a track's new file, and its panel, opened again meanwhile, takes it in", async () => {
    Bucket.held = true;
    const TRACK = `/api/discography/admin/tracks/${T2}`;
    const sent = routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PUT ${TRACK}/audio`]: { status: 200, body: { ...silent, version: 2, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) } },
      [`PATCH ${TRACK}`]: { status: 200, body: { ...silent, version: 3, title: "Pray For You!" } },
    });
    const { router } = renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor, strict: true });
    await send("Upload a file", [wav("v2.wav")]);
    await leave(router);
    expect(put().aborted).toBe(false);
    expect(asksBeforeClosing()).toBe(true);

    await act(() => router.navigate(`/admin/music/tracks?track=${T2}`));
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), "!");
    act(() => {
      put().land();
    });
    expect(await screen.findByText(`The file for ${silent.title} is up. Its stream file is being made.`)).toBeInTheDocument();
    expect(asksBeforeClosing()).toBe(true); // the title, typed and not saved
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Pray For You!");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toMatchObject({ version: 2, title: "Pray For You!" });
  });

  it("says a file is up at once, a save in its panel still waiting (CodeRabbit on #300)", async () => {
    Bucket.held = true;
    const TRACK = `/api/discography/admin/tracks/${T2}`;
    const saving = later();
    const titled = { ...silent, version: 2, title: "Pray For You!" };
    const sent = routed({
      [LIST]: { status: 200, body: { items: [silent], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: silent },
      [`PUT ${TRACK}/audio`]: { status: 200, body: { ...titled, version: 3, audio: audio({ state: "processing", plays_from: null, percent: 0, stream_url: null }) } },
      [`PATCH ${TRACK}`]: saving.answer,
    });
    renderApp({ path: `/admin/music/tracks?track=${T2}`, modules: [discography], session: editor, strict: true });
    await send("Upload a file", [wav("v2.wav")]);
    await userEvent.type(screen.getByRole("textbox", { name: "Title" }), "!");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    act(() => {
      put().land();
    });
    expect(await screen.findByText(/^The file for .* is up\. Its stream file is being made\.$/)).toBeInTheDocument();
    // The panel takes the file in once its save is answered, as before.
    expect(screen.queryByRole("button", { name: "Replace the file" })).toBeNull();
    saving.give({ status: 200, body: titled });
    expect(await screen.findByRole("button", { name: "Replace the file" })).toBeEnabled();
  });
});

describe("versions and the trash (hook 15, decision 0134)", () => {
  const LIST = "GET /api/discography/admin/tracks";
  const TRACK = `/api/discography/admin/tracks/${T1}`;
  const VERSION = "91111111-1111-4111-8111-111111111111";
  const older = { id: VERSION, number: 1, at: "2026-11-21T12:00:00+00:00", by: "Pat", too_big: false, now: false };

  /** The hook's own answers: two saves, the first one's words, and its restore. */
  function history(live: boolean, change: Record<string, string>, leftOut: string[], onBack: () => void): Answers {
    return {
      "GET /api/kernel/admin/revisions": {
        status: 200,
        body: { items: [{ ...older, id: "92222222-2222-4222-8222-222222222222", number: 2, now: true }, older], live, next_cursor: null },
      },
      [`GET /api/kernel/admin/revisions/${VERSION}`]: { status: 200, body: { ...older, live, changes: [change] } },
      [`POST /api/kernel/admin/revisions/${VERSION}/restore`]: () => {
        onBack();
        return { status: 200, body: { version: 4, left_out: leftOut } };
      },
    };
  }

  async function bringBack() {
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByRole("dialog", { name: "History" });
    await userEvent.click(within((await within(list).findAllByRole("listitem"))[1] as HTMLElement).getByRole("button"));
    const one = await screen.findByRole("dialog", { name: /^Version from / });
    await userEvent.click(within(one).getByRole("button", { name: "Bring back this version" }));
  }

  it("reads the release again once a version is back, its tracks in their old order and the changes not saved gone", async () => {
    let back = false;
    const [first, second] = full().tracks as [AdminTrack, AdminTrack];
    const now = () => (back ? full({ summary: "Before.", version: 4 }) : full({ summary: "After.", version: 3, tracks: [second, first] }));
    const sent = routed({
      [`GET ${ONE}`]: () => ({ status: 200, body: now() }),
      ...history(false, { key: "summary", label: "Summary", then: "Before.", now: "After." }, ["the back cover"], () => {
        back = true;
      }),
      [`PATCH ${ONE}`]: { status: 200, body: full({ summary: "Later.", version: 5 }) },
    });
    renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "Artist line" }), " and friends");
    await bringBack();

    expect(await screen.findByText(/is back\. It came back without the back cover\.$/)).toBeInTheDocument();
    const summary = screen.getByRole("textbox", { name: "Summary" });
    await waitFor(() => {
      expect(summary).toHaveValue("Before.");
    });
    expect(screen.getByRole("textbox", { name: "Artist line" })).toHaveValue("Vibrant Mindz");
    expect(screen.getAllByRole("link", { name: /^(Gather Around|Pray For You)$/ }).map((each) => each.textContent)).toEqual(["Gather Around", "Pray For You"]);

    await userEvent.clear(summary);
    await userEvent.type(summary, "Later.");
    await userEvent.click(screen.getAllByRole("button", { name: "Save" })[0] as HTMLElement);
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 4, summary: "Later." });
  });

  it("reads the track again once a version is back, the changes not saved gone", async () => {
    let back = false;
    const now = () => fullTrack(back ? { lyrics: "Before", has_lyrics: true, version: 4 } : { lyrics: "After", has_lyrics: true, version: 3 });
    const sent = routed({
      [LIST]: { status: 200, body: { items: [track()], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: () => ({ status: 200, body: now() }),
      ...history(false, { key: "lyrics", label: "Lyrics", then: "Before", now: "After" }, [], () => {
        back = true;
      }),
      [`PATCH ${TRACK}`]: { status: 200, body: fullTrack({ lyrics: "Later", has_lyrics: true, version: 5 }) },
    });
    renderApp({ path: `/admin/music/tracks?track=${T1}`, modules: [discography], session: editor });
    await userEvent.type(await screen.findByRole("textbox", { name: "Title" }), " again");
    await bringBack();

    expect(await screen.findByText(/^The version from .* is back\.$/)).toBeInTheDocument();
    const lyrics = screen.getByRole("textbox", { name: "Lyrics" });
    await waitFor(() => {
      expect(lyrics).toHaveValue("Before");
    });
    expect(screen.getByRole("textbox", { name: "Title" })).toHaveValue("Gather Around");

    await userEvent.clear(lyrics);
    await userEvent.type(lyrics, "Later");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => {
      expect(sent.some((each) => each.method === "PATCH")).toBe(true);
    });
    expect(await json(sent.find((each) => each.method === "PATCH") as Request)).toEqual({ version: 4, lyrics: "Later" });
  });

  it.each([
    ["published", 2, "/music/unified-vibration stops working at once. The release goes to Trash for 30 days with its 2 tracks and their files, and can be brought back from there."],
    ["draft", 1, "The release goes to Trash for 30 days with its track and that track's file, and can be brought back from there."],
    ["draft", 0, "The release goes to Trash for 30 days, and can be brought back from there."],
  ] as const)("says a release's delete goes to Trash, and has Undo after it (%s, %i tracks)", async (status, count, words) => {
    const tracks = full().tracks.slice(0, count);
    const sent = routed({
      "GET /api/discography/admin/releases": { status: 200, body: { items: [] } },
      [`GET ${ONE}`]: { status: 200, body: full({ status, tracks, track_count: count }) },
      [`DELETE ${ONE}`]: { status: 204 },
    });
    const { router } = renderApp({ path: `/admin/music/${ID}`, modules: [discography], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Delete release" }));
    const asked = await screen.findByRole("dialog", { name: "Delete Unified Vibration?" });
    expect(within(asked).getByText(words)).toBeInTheDocument();
    await userEvent.click(within(asked).getByRole("button", { name: "Delete release" }));
    expect(await screen.findByText("“Unified Vibration” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(sent.some((each) => each.method === "DELETE")).toBe(true);
    expect(router.state.location.pathname).toBe("/admin/music");
  });

  it.each([
    [
      "published",
      audio(),
      "It goes from the site at once. The track goes to Trash for 30 days with its uploaded file, and can be brought back to Unified Vibration from there.",
    ],
    [
      "draft",
      audio({ state: "none", plays_from: null, stream_url: null, duration_ms: null, master_name: null }),
      "The track goes to Trash for 30 days, and can be brought back to Unified Vibration from there.",
    ],
  ] as const)("says a track's delete goes to Trash, and has Undo after it (%s)", async (status, plays, words) => {
    const sent = routed({
      [LIST]: { status: 200, body: { items: [track({ audio: plays })], next_cursor: null, total: 1, releases: 1 } },
      [`GET ${TRACK}`]: { status: 200, body: fullTrack({ release_status: status, audio: plays }) },
      [`DELETE ${TRACK}`]: { status: 204 },
    });
    renderApp({ path: `/admin/music/tracks?track=${T1}`, modules: [discography], session: editor });
    await userEvent.click(await screen.findByRole("button", { name: "Delete track" }));
    const asked = await screen.findByRole("dialog", { name: "Delete Gather Around?" });
    expect(within(asked).getByText(words)).toBeInTheDocument();
    await userEvent.click(within(asked).getByRole("button", { name: "Delete track" }));
    expect(await screen.findByText("“Gather Around” moved to Trash.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
    expect(sent.some((each) => each.method === "DELETE")).toBe(true);
  });
});
