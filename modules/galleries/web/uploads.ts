// An album's photos going up, and every change to them (`dev plans/contracts/galleries.md`
// §2). Kept outside the pages, so going to another admin page doesn't stop them.
//
// Many files are sent two at a time through the library's own upload, in the
// order of their names, and put in the album in that order whichever is up
// first: one waits for those before it, and a file that's refused is passed
// over. Each photo change (adding, moving, removing, a caption, the cover)
// is sent once the one before it has answered, so the answers, each the album's
// photos whole, land in the order they were asked for.
import type { QueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { ApiProblem, SESSION_KEY, failureWords, type SessionUser } from "@/kernel";
import { IMAGE_LIBRARY, imageTooLarge, uploadImage } from "@/modules/media/public";

import { LIST, MAX_ADDED, PUBLIC_LIST, PUBLIC_ONE, PUBLIC_PHOTOS, api, oneKey, type AdminAlbumPage, type AdminPhotos } from "./api";
import { inOrder } from "./editing";

/** How many files go up at once. */
const AT_ONCE = 2;

type Row = {
  key: number;
  file: File;
  /** `up`: in the library, waiting its turn for the album. `in`: in the album. */
  state: "waiting" | "sending" | "up" | "adding" | "in" | "failed";
  image: string | null;
  why: string;
  again: boolean;
};

export type FailedUpload = { key: number; name: string; why: string; /** Whether sending it again could go another way. */ again: boolean };
export type Uploads = {
  total: number;
  /** How many are in the album. */
  up: number;
  going: boolean;
  /** Whether some haven't started. */
  waiting: boolean;
  /** How many of those up were in the album already: the library knows a file it has. */
  already: number;
  failed: readonly FailedUpload[];
};

const NONE: Uploads = { total: 0, up: 0, going: false, waiting: false, already: 0, failed: [] };

const albums = new Map<string, Row[]>();
const shown = new Map<string, Uploads>();
const already = new Map<string, number>();
const adding = new Set<string>();
const watchers = new Set<() => void>();
let sending = 0;
let lastKey = 0;

// Closing the tab would lose the files that aren't in the album yet.
let asking = false;
const ask = (event: BeforeUnloadEvent) => {
  event.preventDefault();
};

const under = (row: Row) => row.state !== "in" && row.state !== "failed";

function told(album: string): void {
  const rows = albums.get(album) ?? [];
  if (rows.length === 0) {
    shown.delete(album);
    already.delete(album);
  } else {
    shown.set(album, {
      total: rows.length,
      up: rows.filter((row) => row.state === "in").length,
      going: rows.some(under),
      waiting: rows.some((row) => row.state === "waiting"),
      already: already.get(album) ?? 0,
      failed: rows.filter((row) => row.state === "failed").map(({ key, file, why, again }) => ({ key, name: file.name, why, again })),
    });
  }
  const going = [...shown.values()].some((each) => each.going);
  if (going !== asking) {
    asking = going;
    if (going) window.addEventListener("beforeunload", ask);
    else window.removeEventListener("beforeunload", ask);
  }
  for (const each of watchers) each();
}

function watch(change: () => void): () => void {
  watchers.add(change);
  return () => {
    watchers.delete(change);
  };
}

/** How `album`'s files are doing. */
export function useUploads(album: string): Uploads {
  return useSyncExternalStore(watch, () => shown.get(album) ?? NONE);
}

/** Whose files these are, and what ends the watch for another account in the same tab. */
let held: { account: string; client: QueryClient; end: () => void } | null = null;

/** The files are the account's that picked them: once it's signed out nobody else sees them, or sends them. */
function hold(queryClient: QueryClient): void {
  const account = () => {
    const user = queryClient.getQueryData<SessionUser | null>(SESSION_KEY);
    return user === undefined ? undefined : (user?.id ?? "");
  };
  const now = account() ?? "";
  if (held?.account === now && held.client === queryClient) return;
  if (held && held.account !== now) letGo();
  held?.end();
  const end = queryClient.getQueryCache().subscribe(() => {
    const is = account();
    if (is === undefined || is === now) return;
    held?.end();
    held = null;
    letGo();
  });
  held = { account: now, client: queryClient, end };
}

function letGo(): void {
  for (const album of [...albums.keys()]) forget(album);
}

function failed(row: Row, why: string, again: boolean): void {
  row.state = "failed";
  row.why = why;
  row.again = again;
}

/** A refusal of the file itself: sent again, it would be refused again. */
function forGood(error: unknown): boolean {
  return error instanceof ApiProblem && [413, 415, 422].includes(error.status);
}

function next(queryClient: QueryClient): void {
  for (const [album, rows] of albums) {
    for (const row of rows) {
      if (sending >= AT_ONCE) return;
      if (row.state === "waiting") void send(album, row, queryClient);
    }
  }
}

async function send(album: string, row: Row, queryClient: QueryClient): Promise<void> {
  row.state = "sending";
  sending += 1;
  told(album);
  try {
    row.image = (await uploadImage(row.file)).id;
    row.state = "up";
  } catch (error) {
    failed(row, failureWords(error), !forGood(error));
  } finally {
    sending -= 1;
  }
  told(album);
  next(queryClient);
  void place(album, queryClient);
}

/** Puts what's up in the album, in order, as far as the first file still on its way. */
async function place(album: string, queryClient: QueryClient): Promise<void> {
  if (adding.has(album)) return;
  const ready: Row[] = [];
  for (const row of albums.get(album) ?? []) {
    if (row.state === "up") ready.push(row);
    else if (under(row)) break;
    if (ready.length === MAX_ADDED) break;
  }
  if (ready.length === 0) return;
  adding.add(album);
  for (const row of ready) row.state = "adding";
  try {
    const answer = await addPhotos(
      album,
      ready.flatMap((row) => row.image ?? []),
      queryClient,
    );
    already.set(album, (already.get(album) ?? 0) + answer.already);
    for (const row of ready) row.state = "in";
  } catch (error) {
    for (const row of ready) failed(row, failureWords(error), true);
  }
  adding.delete(album);
  void queryClient.invalidateQueries({ queryKey: ["get", IMAGE_LIBRARY] });
  told(album);
  void place(album, queryClient);
}

/** Sends `files` up and into `album`, after any that are still going. */
export function upload(album: string, files: readonly File[], queryClient: QueryClient): void {
  hold(queryClient);
  const before = albums.get(album) ?? [];
  // A new lot starts the count again, but for what still needs an answer.
  const kept = before.some(under) ? before : before.filter((row) => row.state === "failed");
  if (!before.some(under)) already.delete(album);
  const rows = inOrder(files).map((file): Row => {
    const row: Row = { key: (lastKey += 1), file, state: "waiting", image: null, why: "", again: true };
    const refused = imageTooLarge(file);
    if (refused) failed(row, refused, false);
    return row;
  });
  albums.set(album, [...kept, ...rows]);
  told(album);
  next(queryClient);
}

/** Sends a file that failed again; one that's in the library already only has to reach the album. */
export function tryAgain(album: string, key: number, queryClient: QueryClient): void {
  const row = albums.get(album)?.find((each) => each.key === key);
  if (row?.state !== "failed") return;
  row.state = row.image ? "up" : "waiting";
  told(album);
  next(queryClient);
  void place(album, queryClient);
}

function drop(album: string, gone: (row: Row) => boolean): void {
  const left = (albums.get(album) ?? []).filter((row) => !gone(row));
  if (left.length) albums.set(album, left);
  else albums.delete(album);
  told(album);
}

/** Takes a file that failed off the list. */
export function passOver(album: string, key: number): void {
  drop(album, (row) => row.key === key);
}

/** Stops the files that haven't started; the two on their way go on. */
export function stop(album: string, queryClient: QueryClient): void {
  drop(album, (row) => row.state === "waiting");
  void place(album, queryClient);
}

/** Forgets a lot that's finished, once its page is left: "80 of 80 are up" is old news by then. */
export function settle(album: string): void {
  const rows = albums.get(album) ?? [];
  if (rows.length && rows.every((row) => row.state === "in")) drop(album, () => true);
}

/** Forgets an album that's deleted. */
export function forget(album: string): void {
  if (albums.has(album)) drop(album, () => true);
}

// --- the changes, one after another ---------------------------------------------------------

type Queue = { last: Promise<unknown>; left: number };
const queues = new Map<string, Queue>();

/** Takes in the album's photos as an answer has them, over whatever the page shows. */
async function took(album: string, answer: AdminPhotos, queryClient: QueryClient): Promise<void> {
  const queryKey = oneKey(album);
  if (queryClient.getQueryData(queryKey) === undefined) {
    // Not read yet, or on its way: read afresh, as a read from before this change is old.
    void queryClient.invalidateQueries({ queryKey });
  } else {
    await queryClient.cancelQueries({ queryKey });
    const cover = answer.photos.find((photo) => photo.id === answer.cover_id) ?? answer.photos[0];
    queryClient.setQueryData<AdminAlbumPage>(queryKey, (page) =>
      page ? { ...page, photos: answer.photos, cover_id: answer.cover_id, updated_at: answer.updated_at, count: answer.photos.length, cover: cover?.picture ?? null } : page,
    );
  }
  siteChanged(queryClient);
}

/** Whatever lists or draws albums reads them again. */
export function siteChanged(queryClient: QueryClient): void {
  for (const path of [LIST, PUBLIC_LIST, PUBLIC_ONE, PUBLIC_PHOTOS]) void queryClient.invalidateQueries({ queryKey: ["get", path] });
}

/**
 * Asks for one change to `album`'s photos, after those asked for before it. Its
 * answer is taken in unless another change is waiting: that one's has both.
 */
export function change(album: string, queryClient: QueryClient, send: () => Promise<{ data?: AdminPhotos | undefined }>): Promise<AdminPhotos> {
  const queue = queues.get(album) ?? { last: Promise.resolve(), left: 0 };
  queues.set(album, queue);
  queue.left += 1;
  const before = queue.last;
  const run = async (): Promise<AdminPhotos> => {
    await before;
    try {
      const { data } = await send();
      if (!data) throw new Error("The site answered without the photos.");
      if (queue.left === 1) await took(album, data, queryClient);
      return data;
    } catch (error) {
      // The page may show the change as made: the album as it is, instead.
      if (queue.left === 1) void queryClient.invalidateQueries({ queryKey: oneKey(album) });
      throw error;
    } finally {
      queue.left -= 1;
    }
  };
  const done = run();
  queue.last = done.catch(() => undefined);
  return done;
}

/** Puts the library's images at the album's end. */
export function addPhotos(album: string, images: readonly string[], queryClient: QueryClient): Promise<AdminPhotos> {
  return change(album, queryClient, () => api.POST("/api/galleries/admin/albums/{album_id}/photos", { params: { path: { album_id: album } }, body: { image_ids: [...images] } }));
}
