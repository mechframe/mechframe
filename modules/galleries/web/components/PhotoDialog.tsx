// One photo of an album, opened from its tile (`dev plans/contracts/galleries.md`
// §2): its caption, its alt text (the library's own, for someone who may write
// it), the cover, its place, and Previous and Next. What's typed is saved on the
// way to another photo or out, so eighty are captioned without a Save each.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type RefObject } from "react";

import { ApiProblem, Button, Dialog, Field, Input, TextArea, failureWords, useSession } from "@/kernel";
import { IMAGE_LIBRARY, Picture as Shown, describeImage, useImage, type Image } from "@/modules/media/public";

import { DESCRIBE, MAX_ALT, MAX_CAPTION, UPLOAD, api, oneKey, type AdminAlbumPage, type AdminPhoto } from "../api";
import { change, siteChanged } from "../uploads";

export type PhotoDialogProps = {
  album: AdminAlbumPage;
  photo: AdminPhoto;
  isCover: boolean;
  /** Where focus goes on closing once the tile that opened it has gone. */
  returnTo: RefObject<HTMLElement | null>;
  onShow: (id: string) => void;
  onMove: (ids: ReadonlySet<string>, before: string | null) => void;
  onRemove: () => Promise<void>;
  onClose: () => void;
};

const altOf = (picture: Pick<Image, "alt" | "decorative"> | null | undefined) => (picture && !picture.decorative ? (picture.alt ?? "") : "");

export function PhotoDialog({ album, photo, isCover, returnTo, onShow, onMove, onRemove, onClose }: PhotoDialogProps) {
  const session = useSession();
  const queryClient = useQueryClient();
  // It's read from the library before it's changed, and the library is read by those who may upload.
  const describes = session.status === "signed-in" && session.can(DESCRIBE) && session.can(UPLOAD) && photo.picture !== null;
  const image = useImage(describes ? photo.image_id : "");
  const [at, setAt] = useState(photo.id);
  const [caption, setCaption] = useState(photo.caption);
  const [alt, setAlt] = useState(altOf(photo.picture));
  // What the library said when the photo was opened, or since: a save over anything else asks first.
  const [altBase, setAltBase] = useState(alt);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  if (at !== photo.id) {
    setAt(photo.id);
    setCaption(photo.caption);
    setAlt(altOf(photo.picture));
    setAltBase(altOf(photo.picture));
    setProblem(null);
  }

  // On to another photo: ready to type. The first is read from its heading.
  const shown = useRef(photo.id);
  useEffect(() => {
    if (shown.current === photo.id) return;
    shown.current = photo.id;
    field.current?.focus();
  }, [photo.id]);

  const { photos } = album;
  const index = photos.findIndex((each) => each.id === photo.id);
  const previous = photos[index - 1];
  const next = photos[index + 1];
  const altChanged = describes && alt.trim() !== altBase.trim();
  const captionChanged = caption.trim() !== photo.caption;

  async function saveAlt(): Promise<void> {
    const now = image.data ?? (await image.refetch()).data;
    if (!now) throw new Error("The alt text couldn't be read from the library. Try again.");
    const said = { alt: alt.trim(), decorative: alt.trim() === "" && now.decorative };
    /** The library's words aren't the ones this dialog opened with: said once, and a second save uses ours. */
    const meanwhile = (theirs: string) => {
      if (theirs.trim() === altBase.trim() || theirs.trim() === said.alt) return;
      setAltBase(theirs);
      throw new Error(`Someone else wrote other alt text meanwhile: “${theirs || "nothing"}”. Save again to use yours.`);
    };
    // The library may have been read after the album was, so its words can be newer than those shown.
    meanwhile(altOf(now));
    let saved: Image;
    try {
      saved = await describeImage(now, said);
    } catch (error) {
      if (!(error instanceof ApiProblem && error.code === "media.changed")) throw error;
      const fresh = (await image.refetch()).data;
      if (!fresh) throw error;
      meanwhile(altOf(fresh));
      saved = await describeImage(fresh, said);
    }
    queryClient.setQueryData<AdminAlbumPage>(oneKey(album.id), (page) =>
      page ? { ...page, photos: page.photos.map((each) => (each.image_id === saved.id && each.picture ? { ...each, picture: { ...each.picture, alt: saved.alt, decorative: saved.decorative } } : each)) } : page,
    );
    setAltBase(altOf(saved));
    void queryClient.invalidateQueries({ queryKey: ["get", IMAGE_LIBRARY] });
    void queryClient.invalidateQueries({ queryKey: ["get", `${IMAGE_LIBRARY}/{image_id}`] });
    siteChanged(queryClient);
  }

  async function act(what: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    try {
      await what();
    } catch (error) {
      setProblem(failureWords(error) || "That didn't go through. Try again.");
    } finally {
      setBusy(false);
    }
  }

  /** Saves what's typed, then goes on; a save that fails says why and stays. */
  function save(then: () => void) {
    void act(async () => {
      if (altChanged) await saveAlt();
      if (captionChanged) {
        await change(album.id, queryClient, () =>
          api.PATCH("/api/galleries/admin/albums/{album_id}/photos/{photo_id}", { params: { path: { album_id: album.id, photo_id: photo.id } }, body: { caption: caption.trim() } }),
        );
      }
      then();
    });
  }

  function cover(id: string | null) {
    void act(async () => {
      await change(album.id, queryClient, () => api.PUT("/api/galleries/admin/albums/{album_id}/cover", { params: { path: { album_id: album.id } }, body: { photo_id: id } }));
    });
  }

  const only = new Set([photo.id]);
  return (
    <Dialog
      title={`Photo ${String(photo.number)} of ${String(photos.length)}`}
      wide
      returnTo={returnTo}
      onClose={() => {
        save(onClose);
      }}
    >
      <form
        className="mf-galleries-photo"
        onSubmit={(event) => {
          event.preventDefault();
          save(
            next
              ? () => {
                  onShow(next.id);
                }
              : onClose,
          );
        }}
      >
        {photo.picture ? <Shown key={photo.id} image={photo.picture} loading="eager" sizes="(min-width: 48rem) 44rem, 100vw" className="mf-galleries-photo-picture" /> : <p>This photo isn&rsquo;t in the library any more.</p>}
        <Field label="Caption" hint="Shown under the photo when it's opened. Leave it empty for none.">
          <Input
            ref={field}
            value={caption}
            maxLength={MAX_CAPTION}
            // Not `disabled`: the focus stays, and what's typed while it saves would be lost.
            readOnly={busy}
            onChange={(event) => {
              setCaption(event.target.value);
            }}
          />
        </Field>
        {describes ? (
          <Field label="Alt text" hint="What it shows, for someone who can't see it. It goes with the photo everywhere on the site.">
            <TextArea
              value={alt}
              rows={2}
              maxLength={MAX_ALT}
              readOnly={busy}
              onChange={(event) => {
                setAlt(event.target.value);
              }}
            />
          </Field>
        ) : null}
        <div className="mf-galleries-actions" role="group" aria-label="This photo">
          {album.cover_id === photo.id ? (
            <Button
              size="small"
              disabled={busy}
              onClick={() => {
                cover(null);
              }}
            >
              Use the first photo as the cover
            </Button>
          ) : (
            <Button
              size="small"
              disabled={busy}
              onClick={() => {
                cover(photo.id);
              }}
            >
              {isCover ? "Keep it as the cover" : "Make it the cover"}
            </Button>
          )}
          <Button
            size="small"
            disabled={!previous}
            onClick={() => {
              onMove(only, previous?.id ?? null);
            }}
          >
            Move earlier
          </Button>
          <Button
            size="small"
            disabled={!next}
            onClick={() => {
              onMove(only, photos[index + 2]?.id ?? null);
            }}
          >
            Move later
          </Button>
          <Button size="small" disabled={busy} onClick={() => void act(onRemove)}>
            Remove from the album
          </Button>
        </div>
        {isCover ? <p className="mf-galleries-hint">{album.cover_id === photo.id ? "This is the album's cover." : "This is the album's cover, as its first photo."}</p> : null}
        {problem ? (
          <div className="mf-galleries-actions">
            <p role="alert" className="mf-dialog-error">
              {problem}
            </p>
            {altChanged || captionChanged ? (
              <Button size="small" onClick={onClose}>
                Close without saving
              </Button>
            ) : null}
          </div>
        ) : null}
        <div className="mf-dialog-actions">
          {next ? (
            <Button
              disabled={busy}
              onClick={() => {
                save(onClose);
              }}
            >
              Done
            </Button>
          ) : null}
          <Button
            disabled={busy || !previous}
            onClick={() => {
              if (previous) {
                save(() => {
                  onShow(previous.id);
                });
              }
            }}
          >
            Previous
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {next ? "Next" : "Done"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
