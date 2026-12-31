// A photo of an album full screen (`dev plans/contracts/galleries.md` §2), on the
// kit's dialog: Next and Previous by button, arrow key or swipe, Home and End,
// Escape or Close; its caption, its place in the album and Copy link. The photos
// either side load ahead. Nothing slides for someone who asked for less motion.
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";

import { Button, Dialog, LoadError, useToast } from "@/kernel";
import { Picture as Shown } from "@/modules/media/public";

import { photoName, type GalleryPhoto } from "../api";

/** How far a finger goes before it's a swipe, in px. */
const SWIPE = 48;

export type ViewerProps = {
  /** The album's title, the dialog's name. */
  title: string;
  count: number;
  /** The photos read so far. */
  photos: readonly GalleryPhoto[];
  /** Which one is shown; -1 while it's still being read. */
  index: number;
  hasMore: boolean;
  loading: boolean;
  /** Why the last ask for more photos didn't go through; null when it did. */
  error: Error | null;
  onShow: (id: string) => void;
  onMore: () => void;
  onClose: () => void;
};

/** Whether less motion was asked for: a swipe then changes the photo without dragging it along. */
const still = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The width a photo is drawn at: the window's, or what its shape leaves of the height. */
function sizesOf({ picture }: GalleryPhoto): string {
  return `min(100vw, ${String(Math.ceil((picture.width / picture.height) * 100))}vh)`;
}

function useAhead(photos: readonly (GalleryPhoto | undefined)[]) {
  const [before, after] = photos;
  useEffect(() => {
    for (const photo of [after, before]) {
      if (!photo) continue;
      const image = new Image();
      image.sizes = sizesOf(photo);
      image.srcset = photo.picture.srcset;
      image.src = photo.picture.url;
    }
  }, [before, after]);
}

export function Viewer({ title, count, photos, index, hasMore, loading, error, onShow, onMore, onClose }: ViewerProps) {
  const toast = useToast();
  const photo = photos[index];
  const previous = photos[index - 1];
  // While a link's own photo is still being read there's no next one: 0 would be the album's first.
  const next = index < 0 ? undefined : photos[index + 1];
  // Next was asked for at the last photo read: shown once it's here.
  const awaited = useRef(false);
  // End was pressed with photos still to be read: they're read, then the last is shown.
  const ending = useRef(false);
  const from = useRef<{ x: number; y: number; id: number } | null>(null);
  const [slid, setSlid] = useState(0);
  useAhead([previous, next]);

  // Near the end of what's read, the next ones are asked for ahead of time.
  const near = index >= 0 && hasMore && index >= photos.length - 5;
  useEffect(() => {
    if (near) onMore();
    // Asked once each time it comes near, not again on every draw.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [near, photos.length]);

  useEffect(() => {
    if (!awaited.current || !next) return;
    awaited.current = false;
    onShow(next.id);
  }, [next, onShow]);

  // After every draw, as each page that comes may leave another to read.
  useEffect(() => {
    if (!ending.current || loading) return;
    if (hasMore && !error) {
      onMore();
      return;
    }
    ending.current = false;
    const last = photos.at(-1);
    if (!hasMore && last) onShow(last.id);
  });

  function forward() {
    ending.current = false;
    if (index < 0) return;
    if (next) onShow(next.id);
    else if (hasMore) {
      awaited.current = true;
      onMore();
    }
  }
  function back() {
    awaited.current = false;
    ending.current = false;
    if (previous) onShow(previous.id);
  }

  function toEnd() {
    awaited.current = false;
    const last = photos.at(-1);
    if (hasMore) {
      ending.current = true;
      onMore();
    } else if (last) onShow(last.id);
  }
  function toStart() {
    awaited.current = false;
    ending.current = false;
    const first = photos[0];
    if (first) onShow(first.id);
  }

  function keyed(event: KeyboardEvent) {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key === "ArrowRight") forward();
    else if (event.key === "ArrowLeft") back();
    else if (event.key === "Home") toStart();
    else if (event.key === "End") toEnd();
    else return;
    event.preventDefault();
  }

  // Heard on the page, as the focus may be on the title or a note, not the buttons.
  const pressed = useRef<(event: KeyboardEvent) => void>(() => undefined);
  useLayoutEffect(() => {
    pressed.current = keyed;
  });
  useEffect(() => {
    const heard = (event: KeyboardEvent) => {
      pressed.current(event);
    };
    document.addEventListener("keydown", heard);
    return () => {
      document.removeEventListener("keydown", heard);
    };
  }, []);

  // A swipe is one finger sideways, with the page not zoomed in: then a finger moves around the photo.
  function down(event: PointerEvent) {
    if (event.pointerType === "mouse" || !event.isPrimary || (window.visualViewport?.scale ?? 1) > 1.01) return;
    from.current = { x: event.clientX, y: event.clientY, id: event.pointerId };
  }
  function drag(event: PointerEvent) {
    if (from.current?.id === event.pointerId && !still()) setSlid(event.clientX - from.current.x);
  }
  function up(event: PointerEvent) {
    const start = from.current;
    if (start?.id !== event.pointerId) return;
    from.current = null;
    setSlid(0);
    const x = event.clientX - start.x;
    if (Math.abs(x) < SWIPE || Math.abs(x) < Math.abs(event.clientY - start.y)) return;
    if (x < 0) forward();
    else back();
  }
  function lost() {
    from.current = null;
    setSlid(0);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast({ tone: "success", text: "The link to this photo is copied." });
    } catch {
      toast({ tone: "danger", text: "The browser wouldn't copy it. The link is in the address bar." });
    }
  }

  const place = photo ? `${String(photo.number)} of ${String(count)}` : "";
  return (
    <Dialog title={title} onClose={onClose} className="mf-galleries-viewer">
      <div className="mf-galleries-viewer-body">
        <div className="mf-galleries-viewer-bar">
          <p className="mf-galleries-viewer-place">{place}</p>
          {/* Heard as each photo is shown: what it is, then where it stands. */}
          <p role="status" className="mf-visually-hidden">
            {photo ? `${photoName(photo, count)}${photoName(photo, count).startsWith("Photo ") ? "" : `, ${place}`}` : "Loading the photo"}
          </p>
          <Button size="small" icon="link" disabled={!photo} onClick={() => void copy()}>
            Copy link
          </Button>
          <Button size="small" icon="close" onClick={onClose}>
            Close
          </Button>
        </div>
        <div className="mf-galleries-viewer-stage" onPointerDown={down} onPointerMove={drag} onPointerUp={up} onPointerCancel={lost}>
          {photo ? (
            <Shown
              key={photo.id}
              image={{ ...photo.picture, decorative: false, alt: photoName(photo, count) }}
              sizes={sizesOf(photo)}
              loading="eager"
              draggable={false}
              className="mf-galleries-viewer-picture"
              style={slid ? { transform: `translateX(${String(slid)}px)` } : undefined}
            />
          ) : (
            <p className="mf-galleries-hint">Loading…</p>
          )}
        </div>
        {/* The page's own note is behind this window, out of reach. */}
        {error ? <LoadError what="The next photos" error={error} onRetry={onMore} inline /> : null}
        <div className="mf-galleries-viewer-foot">
          {/* Never `disabled`: at an end the focus would fall off the button that got there. */}
          <Button icon="chevron-right" className="mf-galleries-viewer-previous" aria-disabled={!previous} onClick={back}>
            Previous
          </Button>
          <p className="mf-galleries-viewer-caption">{photo?.caption}</p>
          <Button icon="chevron-right" className="mf-galleries-viewer-next" aria-disabled={index < 0 || (!next && !hasMore)} onClick={forward}>
            Next
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
