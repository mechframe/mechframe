// An album's photos (`dev plans/contracts/galleries.md` §2): rows of one height,
// each photo as wide as its shape and none cropped, more of them as they're asked
// for; and one opened full screen at `?photo=<id>`, so Back closes it and the
// address can be sent. A link to a photo past the first page reads on until it's
// there.
import { useEffect, useRef, type CSSProperties } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { Button, LoadError } from "@/kernel";
import { Picture as Shown } from "@/modules/media/public";

import { photoName, type LiveAlbumPage } from "../api";
import { useAlbumPhotos } from "../reads";
import { Viewer } from "./Viewer";
import "../galleries.css";

const PARAM = "photo";
/** What the entry this page pushed for a photo holds: closing it goes back, where a link's own drops the photo. */
type Opened = { galleriesOpened?: boolean } | null;

export type AlbumPhotosProps = { album: Pick<LiveAlbumPage, "slug" | "title" | "count" | "photos"> };

export function AlbumPhotos({ album }: AlbumPhotosProps) {
  const { photos, hasMore, loading, error, more } = useAlbumPhotos(album);
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { pathname, hash } = location;
  const state = location.state as Opened;
  const list = useRef<HTMLUListElement>(null);
  const id = params.get(PARAM);
  const index = photos.findIndex((photo) => photo.id === id);
  const missing = id !== null && index < 0;

  function to(photo: string | null) {
    const next = new URLSearchParams(params);
    if (photo === null) next.delete(PARAM);
    else next.set(PARAM, photo);
    return { pathname, search: next.toString(), hash };
  }

  function show(photo: string) {
    // One entry for the whole look through, so one Back leaves it.
    void navigate(to(photo), { replace: true, state, preventScrollReset: true });
  }

  function dropped() {
    void navigate(to(null), { replace: true, preventScrollReset: true });
  }

  function close() {
    if (state?.galleriesOpened) void navigate(-1);
    else dropped();
  }

  // A link to a photo that isn't read yet: read on. One that's left the album is dropped.
  useEffect(() => {
    if (!missing || loading || error) return;
    if (hasMore) more();
    else dropped();
  });

  // Once it's closed, the focus is on the photo last looked at, not the first one opened.
  const last = useRef<string | null>(null);
  useEffect(() => {
    const was = last.current;
    last.current = index >= 0 ? id : null;
    if (id === null && was) {
      const tile = list.current?.querySelector<HTMLElement>(`[data-photo="${CSS.escape(was)}"]`);
      tile?.focus();
    }
  }, [id, index]);

  return (
    <div className="mf-galleries-album">
      <ul ref={list} className="mf-galleries-rows" aria-label={`Photos in ${album.title}`}>
        {photos.map((photo) => (
          <li key={photo.id} className="mf-galleries-cell" style={{ "--mf-galleries-shape": String(photo.picture.width / photo.picture.height) } as CSSProperties}>
            <button
              type="button"
              data-photo={photo.id}
              className="mf-galleries-open"
              aria-label={photoName(photo, album.count)}
              onClick={() => void navigate(to(photo.id), { state: { galleriesOpened: true } satisfies Opened, preventScrollReset: true })}
            >
              <Shown image={{ ...photo.picture, decorative: true }} sizes="(min-width: 60rem) 25rem, 60vw" className="mf-galleries-cell-picture" />
            </button>
          </li>
        ))}
      </ul>
      {error ? (
        <LoadError what="The next photos" error={error} onRetry={more} />
      ) : hasMore ? (
        <Button disabled={loading} onClick={more}>
          {loading ? "Loading…" : "Show more photos"}
        </Button>
      ) : null}
      {id !== null && (index >= 0 || (missing && !error)) ? (
        <Viewer title={album.title} count={album.count} photos={photos} index={index} hasMore={hasMore} loading={loading} failed={error !== null} onShow={show} onMore={more} onClose={close} />
      ) : null}
    </div>
  );
}
