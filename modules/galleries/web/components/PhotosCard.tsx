// An album's photos in its editor (`dev plans/contracts/galleries.md` §2): many
// files picked or dropped at once, how they're doing, and the photos as numbered
// tiles, dragged into place or ticked and moved or removed together. Each change
// is saved as it's made; the words above wait for Save. A tile opens the photo.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type DragEvent } from "react";

import { Attention, Button, Card, Pill, failureWords, useSession, useToast } from "@/kernel";
import { IMAGE_ACCEPT, ImagePicker, Picture as Shown } from "@/modules/media/public";

import { MAX_PHOTOS, UPLOAD, api, countWords, oneKey, saidOf, type AdminAlbumPage, type AdminPhoto, type AdminPhotos } from "../api";
import { moved, sameOrder } from "../editing";
import { addPhotos, change, passOver, settle, stop, tryAgain, upload, useUploads } from "../uploads";
import { PhotoDialog } from "./PhotoDialog";

export const NO_WORDS = "No words yet";

type TileProps = {
  photo: AdminPhoto;
  cover: boolean;
  ticked: boolean;
  /** Where a dragged photo would land: this side of the tile. */
  landing: "before" | "after" | null;
  dragged: boolean;
  onTick: (ticked: boolean, range: boolean) => void;
  onOpen: () => void;
  onDrag: (event: DragEvent<HTMLLIElement>) => void;
  onOver: (event: DragEvent<HTMLLIElement>) => void;
  onDrop: (event: DragEvent<HTMLLIElement>) => void;
  onEnd: () => void;
};

function Tile({ photo, cover, ticked, landing, dragged, onTick, onOpen, onDrag, onOver, onDrop, onEnd }: TileProps) {
  const number = String(photo.number);
  const words = saidOf(photo);
  return (
    <li
      className={["mf-galleries-tile", ticked ? "mf-galleries-tile--ticked" : "", dragged ? "mf-galleries-tile--dragged" : "", landing ? `mf-galleries-tile--${landing}` : ""].filter(Boolean).join(" ")}
      draggable
      onDragStart={onDrag}
      onDragOver={onOver}
      onDrop={onDrop}
      onDragEnd={onEnd}
    >
      <button type="button" className="mf-galleries-tile-open" aria-label={`Photo ${number}${cover ? ", the cover" : ""}: ${words || NO_WORDS.toLowerCase()}`} onClick={onOpen}>
        {photo.picture ? <Shown image={{ ...photo.picture, decorative: true }} sizes="180px" draggable={false} className="mf-galleries-tile-picture" /> : <span className="mf-galleries-tile-picture">Not in the library any more</span>}
      </button>
      <span className="mf-galleries-tile-foot">
        <label className="mf-galleries-tile-tick">
          <input
            type="checkbox"
            checked={ticked}
            aria-label={`Select photo ${number}`}
            onChange={(event) => {
              onTick(event.target.checked, event.nativeEvent instanceof MouseEvent && event.nativeEvent.shiftKey);
            }}
          />
          <span aria-hidden="true">{number}</span>
        </label>
        {cover ? <Pill tone="info">Cover</Pill> : words ? null : <span className="mf-galleries-hint">{NO_WORDS}</span>}
      </span>
    </li>
  );
}

function Going({ album }: { album: string }) {
  const queryClient = useQueryClient();
  const { total, up, going, waiting, already, failed } = useUploads(album);
  if (total === 0) return null;
  const sent = total - failed.length;
  const said = going ? `${String(up)} of ${String(sent)} are up.` : up === 0 ? "None went up." : up === 1 ? "The photo is up." : `All ${String(up)} are up.`;
  const twice = already === 0 ? "" : ` ${String(already)} ${already === 1 ? "was" : "were"} in the album already.`;
  return (
    <div className="mf-galleries-going">
      <div className="mf-galleries-actions">
        {/* One line that changes, so a screen reader hears it as it does. */}
        <p role="status">{said + twice}</p>
        {waiting ? (
          <Button
            size="small"
            onClick={() => {
              stop(album, queryClient);
            }}
          >
            Stop the rest
          </Button>
        ) : null}
      </div>
      {going ? <progress className="mf-galleries-progress" aria-label="Photos going up" value={up} max={sent} /> : null}
      {failed.length ? (
        <ul className="mf-galleries-failed" aria-label="Photos that didn't go up">
          {failed.map(({ key, name, why, again }) => (
            <li key={key}>
              <span className="mf-galleries-failed-words">
                <strong>{name}</strong> {why}
              </span>
              <span className="mf-galleries-actions">
                {again ? (
                  <Button
                    size="small"
                    aria-label={`Try again: ${name}`}
                    onClick={() => {
                      tryAgain(album, key, queryClient);
                    }}
                  >
                    Try again
                  </Button>
                ) : null}
                <Button
                  size="small"
                  aria-label={`Leave it out: ${name}`}
                  onClick={() => {
                    passOver(album, key);
                  }}
                >
                  Leave it out
                </Button>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function PhotosCard({ album }: { album: AdminAlbumPage }) {
  const { id, photos } = album;
  const hint = useId();
  const session = useSession();
  const queryClient = useQueryClient();
  const toast = useToast();
  const uploads = session.status === "signed-in" && session.can(UPLOAD);
  const going = useUploads(id);
  const input = useRef<HTMLInputElement>(null);
  const add = useRef<HTMLButtonElement>(null);
  const [picking, setPicking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const lastTick = useRef<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  // The photo that takes the open one's place once it's off the album: until then what's typed in it stays.
  const [after, setAfter] = useState<string | null>(null);
  const [dragging, setDragging] = useState<ReadonlySet<string>>(new Set());
  const [landing, setLanding] = useState<{ id: string; side: "before" | "after" } | null>(null);

  // Only those still in the album: one may go while it's ticked.
  const ticked = new Set(photos.filter((photo) => picked.has(photo.id)).map((photo) => photo.id));
  const wordless = photos.filter((photo) => !saidOf(photo));
  const coverId = album.cover_id ?? photos[0]?.id;
  const shown = photos.find((photo) => photo.id === open) ?? photos.find((photo) => photo.id === after);

  useEffect(
    () => () => {
      settle(id);
    },
    [id],
  );

  function send(files: readonly File[]) {
    if (files.length === 0) return;
    const room = MAX_PHOTOS - photos.length - (going.going ? going.total - going.up - going.failed.length : 0);
    if (files.length > room) {
      setProblem(`An album holds ${String(MAX_PHOTOS)} photos, and this one has room for ${room > 0 ? String(room) : "no"} more. You picked ${String(files.length)}.`);
      return;
    }
    setProblem(null);
    upload(id, files, queryClient);
  }

  /** Shows the change as made, then asks for it; refused, the album is read again as it is. */
  async function ask(now: readonly AdminPhoto[], what: () => Promise<{ data?: AdminPhotos | undefined }>, done?: string): Promise<boolean> {
    queryClient.setQueryData<AdminAlbumPage>(oneKey(id), (page) => (page ? { ...page, photos: [...now] } : page));
    try {
      await change(id, queryClient, what);
      if (done) toast({ tone: "success", text: done, returnTo: add });
      return true;
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) || "That didn't go through. Try again.", returnTo: add });
      return false;
    }
  }

  function move(ids: ReadonlySet<string>, before: string | null) {
    const now = moved(photos, ids, before);
    if (sameOrder(now, photos)) return;
    void ask(now, () => api.POST("/api/galleries/admin/albums/{album_id}/photos/move", { params: { path: { album_id: id } }, body: { ids: [...ids], before } }));
  }

  /** From the tiles they go at once; from the photo's own window once the site has answered. */
  function remove(ids: ReadonlySet<string>, atOnce = true) {
    return ask(
      atOnce ? photos.filter((photo) => !ids.has(photo.id)) : photos,
      () => api.POST("/api/galleries/admin/albums/{album_id}/photos/remove", { params: { path: { album_id: id } }, body: { ids: [...ids] } }),
      `${countWords(ids.size)} taken off the album. The library still has ${ids.size === 1 ? "it" : "them"}.`,
    );
  }

  function tick(photo: AdminPhoto, on: boolean, range: boolean) {
    const from = photos.findIndex((each) => each.id === lastTick.current);
    const to = photo.number - 1;
    // Shift ticks everything from the last one, as a list of files does.
    const which = range && from >= 0 ? photos.slice(Math.min(from, to), Math.max(from, to) + 1) : [photo];
    const next = new Set(ticked);
    for (const each of which) {
      if (on) next.add(each.id);
      else next.delete(each.id);
    }
    lastTick.current = photo.id;
    setPicked(next);
  }

  function dropped(target: AdminPhoto, side: "before" | "after") {
    // The first photo past the place that isn't moving itself; none is the end.
    const rest = photos.slice(target.number - (side === "before" ? 1 : 0)).find((photo) => !dragging.has(photo.id));
    move(dragging, rest?.id ?? null);
  }

  function letGo() {
    setDragging(new Set());
    setLanding(null);
  }

  const firstOther = photos.find((photo) => !ticked.has(photo.id));

  return (
    <Card title="Photos" description={photos.length ? `${countWords(photos.length)}. Changes here are saved as you make them.` : "Changes here are saved as you make them."}>
      <div
        className={`mf-galleries-photos${over ? " mf-galleries-photos--over" : ""}`}
        onDragOver={(event) => {
          if (!uploads || !event.dataTransfer.types.includes("Files")) return;
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
        }}
        onDrop={(event) => {
          setOver(false);
          if (!uploads || !event.dataTransfer.types.includes("Files")) return;
          event.preventDefault();
          send([...event.dataTransfer.files]);
        }}
      >
        {uploads ? (
          <div className="mf-galleries-actions">
            <Button
              ref={add}
              variant={photos.length ? "secondary" : "primary"}
              icon="upload"
              aria-describedby={hint}
              onClick={() => {
                input.current?.click();
              }}
            >
              Upload photos
            </Button>
            <input
              ref={input}
              type="file"
              multiple
              accept={IMAGE_ACCEPT}
              hidden
              aria-label="Photos to upload"
              onChange={(event) => {
                const files = [...(event.target.files ?? [])];
                event.target.value = "";
                send(files);
              }}
            />
            <Button
              onClick={() => {
                setPicking(true);
              }}
            >
              From the library
            </Button>
          </div>
        ) : null}
        {uploads ? (
          <p id={hint} className="mf-galleries-hint">
            Pick as many as you like at once, or drop them here. They go in by file name, the order a camera numbers them. PNG, JPEG or WebP, up to 15 MB each.
          </p>
        ) : null}
        {problem ? (
          <p role="alert" className="mf-field-error">
            {problem}
          </p>
        ) : null}
        <Going album={id} />
        {wordless.length ? (
          <Attention
            tone="info"
            what={wordless.length === 1 ? "1 photo has no words" : `${String(wordless.length)} photos have no words`}
            why="Alt text or a caption tells someone who can't see a photo what it shows, and search engines too."
            action={{
              label: "Write them",
              onPress: () => {
                setOpen(wordless[0]?.id ?? null);
              },
            }}
          />
        ) : null}
        {ticked.size ? (
          <div className="mf-galleries-ticked" role="group" aria-label="What to do with the selected photos">
            <p role="status">{`${countWords(ticked.size)} selected`}</p>
            <Button
              size="small"
              onClick={() => {
                move(ticked, firstOther?.id ?? null);
              }}
            >
              Move to the start
            </Button>
            <Button
              size="small"
              onClick={() => {
                move(ticked, null);
              }}
            >
              Move to the end
            </Button>
            <Button size="small" onClick={() => void remove(ticked)}>
              Remove
            </Button>
            <Button
              size="small"
              onClick={() => {
                setPicked(new Set());
              }}
            >
              Clear
            </Button>
          </div>
        ) : null}
        {photos.length ? (
          <ol className="mf-galleries-tiles" aria-label="Photos, in order">
            {photos.map((photo) => (
              <Tile
                key={photo.id}
                photo={photo}
                cover={photo.id === coverId}
                ticked={ticked.has(photo.id)}
                dragged={dragging.has(photo.id)}
                landing={landing?.id === photo.id ? landing.side : null}
                onTick={(on, range) => {
                  tick(photo, on, range);
                }}
                onOpen={() => {
                  setOpen(photo.id);
                }}
                onDrag={(event) => {
                  event.dataTransfer.effectAllowed = "move";
                  event.dataTransfer.setData("text/plain", `Photo ${String(photo.number)}`);
                  setDragging(ticked.has(photo.id) ? ticked : new Set([photo.id]));
                }}
                onOver={(event) => {
                  if (dragging.size === 0) return;
                  event.preventDefault();
                  const box = event.currentTarget.getBoundingClientRect();
                  const side = event.clientX < box.left + box.width / 2 ? "before" : "after";
                  if (landing?.id !== photo.id || landing.side !== side) setLanding({ id: photo.id, side });
                }}
                onDrop={(event) => {
                  if (dragging.size === 0) return;
                  event.preventDefault();
                  if (landing) dropped(photo, landing.side);
                  letGo();
                }}
                onEnd={letGo}
              />
            ))}
          </ol>
        ) : (
          <p className="mf-galleries-empty">No photos yet. An album needs one before it can go live.</p>
        )}
      </div>
      {picking ? (
        <ImagePicker
          title="Choose a photo"
          onPick={(image) => {
            void (async () => {
              try {
                const { already } = await addPhotos(id, [image.id], queryClient);
                toast(already ? { text: "That one's in the album already." } : { tone: "success", text: "It's in the album." });
              } catch (error) {
                toast({ tone: "danger", text: failureWords(error) || "That didn't go through. Try again." });
              }
            })();
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
      {shown ? (
        <PhotoDialog
          album={album}
          photo={shown}
          isCover={shown.id === coverId}
          returnTo={add}
          onShow={setOpen}
          onMove={move}
          onRemove={async () => {
            // The next photo takes its place, or the one before the last.
            const then = photos[shown.number] ?? photos[shown.number - 2];
            setAfter(then?.id ?? null);
            if (await remove(new Set([shown.id]), false)) setOpen(then?.id ?? null);
            setAfter(null);
          }}
          onClose={() => {
            setOpen(null);
          }}
        />
      ) : null}
    </Card>
  );
}
