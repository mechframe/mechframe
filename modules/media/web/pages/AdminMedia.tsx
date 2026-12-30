// The media library's admin page, /admin/media (`dev plans/contracts/media.md`
// and video-and-players.md §2 D; the canvas's AdminMedia board): its Images tab,
// every image the site uses, the ones without alt text called out, and one at a
// time in a side panel to describe, replace, copy the link of, or delete once
// nothing places it; and its Video tab (`VideoTab`), `?tab=video`.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState, type ChangeEvent, type SubmitEvent } from "react";
import { useSearchParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Chip,
  Dialog,
  EmptyState,
  Field,
  LoadError,
  Pill,
  SearchBox,
  Switch,
  Tabs,
  TextArea,
  useToast,
  useUnsavedGuard,
} from "@/kernel";

import { LIBRARY, useApiQuery, type Image } from "../api";
import { LeaveQuestion, useHere, useHold, type Held } from "../components/leaving";
import { useLibrary } from "../components/library";
import { Picture } from "../components/Picture";
import { ACCEPT, deleteImage, describeImage, replaceImage, tooLarge, uploadImage } from "../components/upload";
import { VIDEO_ACCEPT } from "../components/videos";
import { VideoTab, useVideoUploads } from "./VideoTab";
import "../media.css";

const ONE = "/api/media/admin/images/{image_id}";

function missingAlt(image: Image): boolean {
  return !image.decorative && !image.alt?.trim();
}

/** A tile's name: the file name it shows first, then what's in it, or that nothing says so yet. */
function tileName(image: Image): string {
  const alt = image.alt?.trim();
  if (missingAlt(image)) return `${image.filename}, no alt text`;
  if (image.decorative) return `${image.filename}: only decoration`;
  return alt ? `${image.filename}: ${alt}` : image.filename;
}

function kilobytes(bytes: number): string {
  return bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
}

export default function AdminMedia() {
  const [search, setSearch] = useSearchParams();
  const onlyMissing = search.get("missing_alt") === "1";
  const tab = search.get("tab") === "video" ? "video" : "images";
  const [video, setVideo] = useState<string | null>(search.get("video"));
  // What each tab's panel would lose with the page. A finished upload opens over neither a title or
  // link that isn't saved (CodeRabbit on #188) nor a replace still going up.
  const [imageHeld, setImageHeld] = useState<Held | null>(null);
  const [videoHeld, setVideoHeld] = useState<Held | null>(null);
  const videos = useVideoUploads((made) => {
    if (!videoHeld) setVideo(made.id);
  });
  const videoInput = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  // Alt text typed but not saved (CodeRabbit on #116): another image asks first.
  const [asking, setAsking] = useState<string | null>(null);
  const library = useLibrary({ ...(q ? { q } : {}), missing_alt: onlyMissing });
  const listed = library.found;
  const queryClient = useQueryClient();
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  // A new image goes on when the page is left: what fails by then is named, as a video is (VM Website's UP7).
  const here = useHere();
  const items = library.items;
  const missing = library.missing;
  // "Fix the first": with the filter on and nothing picked, the first without alt text is open.
  const shown = selected ?? (onlyMissing ? (items[0]?.id ?? null) : null);

  // One question for the page: both tabs' panels, and a video's new file, which goes with its panel.
  // New images and videos go on when the page is left, so nothing is asked about them.
  const sending = videoHeld?.sending ?? false;
  const imageChanged = imageHeld?.changed ?? false;
  const videoChanged = videoHeld?.changed ?? false;
  const guard = useUnsavedGuard(imageChanged || videoChanged || sending, async () => {
    for (const each of [imageHeld, videoHeld]) {
      const why = each?.changed ? await each.save() : null;
      if (why !== null) return why;
    }
    return null;
  });

  function choose(next: string) {
    if (imageHeld && next !== shown) {
      setAsking(next);
      return;
    }
    setSelected(next);
  }

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["get", LIBRARY] });
  }

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const refused = tooLarge(file);
    if (refused) {
      toast({ tone: "danger", text: refused });
      return;
    }
    setUploading(true);
    try {
      const image = await uploadImage(file);
      await refresh();
      choose(image.id);
      toast({ tone: "success", text: `${image.filename} is in the library.` });
    } catch (error) {
      const why = error instanceof ApiProblem ? error.detail : "The upload didn't go through. Try again.";
      toast({ tone: "danger", text: here.current ? why : `${file.name} didn't go up. ${why}` });
    } finally {
      setUploading(false);
    }
  }

  return (
    <AdminPage
      page="Media"
      title="Media"
      lead="Every image and video the site uses. Upload once, use it anywhere."
      actions={
        <>
          <input ref={input} type="file" accept={ACCEPT} className="mf-media-file" aria-label="Upload an image" tabIndex={-1} onChange={(event) => void upload(event)} />
          <input
            ref={videoInput}
            type="file"
            accept={VIDEO_ACCEPT}
            className="mf-media-file"
            aria-label="Upload a video"
            tabIndex={-1}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) void videos.start(file);
            }}
          />
          <Button variant="primary" icon="upload" disabled={tab === "images" && uploading} onClick={() => (tab === "video" ? videoInput : input).current?.click()}>
            {tab === "images" && uploading ? "Uploading…" : "Upload"}
          </Button>
        </>
      }
    >
      <Tabs
        label="Media"
        selected={tab}
        onSelect={(id) => {
          setSearch(id === "video" ? { tab: "video" } : {});
        }}
        tabs={[
          {
            id: "images",
            label: "Images",
            panel: (
              <>
      {missing > 0 ? (
        <Attention
          tone="warning"
          what={`${String(missing)} ${missing === 1 ? "image has" : "images have"} no alt text`}
          why="People using screen readers hear nothing for them, and search engines can't tell what they show."
          action={{ label: "Fix the first", to: "/admin/media?missing_alt=1" }}
        />
      ) : null}
      {/* The search row spans the library and the panel both, so the panel starts level with the
          grid (the board; media's round 2). */}
      <div className="mf-media-filters">
        <SearchBox
          label="Search files"
          value={q}
          onChange={(event) => {
            setQ(event.target.value);
          }}
        />
        <Chip
          pressed={onlyMissing}
          onPressedChange={(pressed) => {
            setSearch(pressed ? { missing_alt: "1" } : {});
          }}
        >
          No alt text
        </Chip>
      </div>
      <div className="mf-media-layout">
        <section aria-label="The library" className="mf-media-library">
          {listed.isError && !listed.data ? (
            <LoadError what="The library" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : library.loaded && items.length === 0 ? (
            <EmptyState title={q || onlyMissing ? "Nothing matches" : "No images yet"}>
              {q || onlyMissing ? "Try other words, or clear the filter." : "Upload the first one: it's then here for every page."}
            </EmptyState>
          ) : (
            <ul role="list" className="mf-media-grid">
              {items.map((image) => (
                <li key={image.id}>
                  <button
                    type="button"
                    className="mf-media-thumb"
                    aria-pressed={shown === image.id}
                    aria-label={tileName(image)}
                    onClick={() => {
                      choose(image.id);
                    }}
                  >
                    <Picture image={{ ...image, decorative: true }} sizes="10rem" />
                    <span className="mf-media-thumb-name">{image.filename}</span>
                    {/* The space keeps the visible words "door.png No alt text", which the name
                        holds (WCAG 2.5.3); a flex column draws none of it. */}
                    {missingAlt(image) ? (
                      <>
                        {" "}
                        <Pill tone="warning">No alt text</Pill>
                      </>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {listed.isFetchNextPageError ? (
            <LoadError what="The next images" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
          ) : listed.error && listed.data ? (
            <LoadError what="The library" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.hasNextPage ? (
            <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
              {listed.isFetchingNextPage ? "Loading…" : "Show more"}
            </Button>
          ) : null}
        </section>
        {shown ? (
          <Panel
            key={shown}
            id={shown}
            onHold={setImageHeld}
            onGone={() => {
              setSelected(null);
            }}
            onChanged={refresh}
          />
        ) : null}
      </div>
      {asking ? (
        <Dialog
          title="Your alt text isn't saved"
          onClose={() => {
            setAsking(null);
          }}
        >
          <p className="mf-dialog-lead">Open the other image and leave this one as it was?</p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setAsking(null);
              }}
            >
              Keep editing
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setSelected(asking);
                setAsking(null);
              }}
            >
              Leave it
            </Button>
          </div>
        </Dialog>
      ) : null}
              </>
            ),
          },
          {
            id: "video",
            label: "Video",
            // Drawn only while chosen, as the Images tab never asks for the videos, or while its panel
            // holds something: closing it would stop a replace and lose what's typed.
            panel: tab === "video" || videoHeld ? <VideoTab uploads={videos.uploads} tooLarge={videos.tooLarge} selected={video} onSelect={setVideo} held={videoHeld} onHold={setVideoHeld} /> : null,
          },
        ]}
      />
      <LeaveQuestion
        guard={guard}
        sending={sending}
        what={imageChanged && videoChanged ? "The image and the video you have open" : imageChanged ? "This image's alt text" : videoChanged ? "This video's title and link" : ""}
        several={videoChanged}
      />
    </AdminPage>
  );
}

type PanelProps = { id: string; onHold: (held: Held | null) => void; onGone: () => void; onChanged: () => Promise<void> };

function Panel({ id, onHold, onGone, onChanged }: PanelProps) {
  const fields = useId();
  const hintId = `${fields}-alt-hint`;
  const one = useApiQuery("get", ONE, { params: { path: { image_id: id } } });
  const queryClient = useQueryClient();
  const toast = useToast();
  const replacing = useRef<HTMLInputElement>(null);
  const [alt, setAlt] = useState<string | null>(null);
  const [decorative, setDecorative] = useState<boolean | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // While a write is under way the form waits, so nothing typed meanwhile is lost (CodeRabbit on #116).
  const [busy, setBusy] = useState(false);
  // The version a draft was typed against: a refresh meanwhile mustn't turn it
  // into a save over another's change (CodeRabbit on #116).
  const [base, setBase] = useState<number | null>(null);
  // A new file goes on when the panel is left: one that fails by then is named by its image.
  const here = useHere();
  const image = one.data;
  const dirty = alt !== null || decorative !== null;
  useHold(onHold, dirty, false, saveDraft);

  function edit(next: { alt?: string; decorative?: boolean }) {
    if (base === null && image) setBase(image.version);
    if (next.alt !== undefined) setAlt(next.alt);
    if (next.decorative !== undefined) setDecorative(next.decorative);
  }

  async function saveDraft(): Promise<string | null> {
    if (!image) return null;
    setBusy(true);
    setProblem(null);
    try {
      await settle(
        await describeImage({ ...image, version: base ?? image.version }, { alt: alt ?? image.alt ?? "", decorative: decorative ?? image.decorative }),
      );
      return null;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "media.changed") {
        await one.refetch();
        setAlt(null);
        setDecorative(null);
        setBase(null);
        const said = "Someone changed this image since you opened it. It now reads as they left it.";
        setProblem(said);
        return said;
      }
      const said = error instanceof ApiProblem ? error.detail : "That didn't save. Try again.";
      setProblem(said);
      return said;
    } finally {
      setBusy(false);
    }
  }

  if (one.isError) return <LoadError what="the image" error={one.error} onRetry={() => void one.refetch()} />;
  if (!image) return null;
  const shownAlt = alt ?? image.alt ?? "";
  const shownDecorative = decorative ?? image.decorative;
  const uses = image.uses ?? [];

  async function settle(fresh: Image) {
    queryClient.setQueryData(["get", ONE, { params: { path: { image_id: id } } }], fresh);
    setAlt(null);
    setDecorative(null);
    setBase(null);
    await onChanged();
  }

  async function save(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    if ((await saveDraft()) === null) toast({ tone: "success", text: "Saved." });
  }

  async function replace(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !image) return;
    const refused = tooLarge(file);
    if (refused) {
      toast({ tone: "danger", text: refused });
      return;
    }
    setBusy(true);
    try {
      await settle(await replaceImage(image, file));
      toast({ tone: "success", text: "Replaced: every page that places it shows the new file." });
    } catch (error) {
      const why = error instanceof ApiProblem ? error.detail : "The replace didn't go through. Try again.";
      toast({ tone: "danger", text: here.current ? why : `The new file for ${image.filename} didn't go up. ${why}` });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!image) return;
    try {
      await deleteImage(image);
      await onChanged();
      onGone();
      toast({ tone: "success", text: `${image.filename} is deleted.` });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "That didn't delete. Try again." });
    }
  }

  return (
    <Card className="mf-media-panel">
      <Picture image={{ ...image, decorative: true }} sizes="20rem" className="mf-media-preview" />
      <form className="mf-media-describe" onSubmit={(event) => void save(event)} noValidate>
        <Field id={`${fields}-alt`} label="Alt text: what's in the picture, for screen readers" error={problem ?? undefined}>
          <TextArea
            className="mf-media-alt"
            rows={2}
            value={shownAlt}
            maxLength={250}
            disabled={shownDecorative || busy}
            aria-describedby={missingAlt(image) ? hintId : undefined}
            onChange={(event) => {
              edit({ alt: event.target.value });
            }}
          />
        </Field>
        {/* Under the box, as the board draws it (VM Website's AdminMedia board). */}
        {missingAlt(image) ? (
          <p id={hintId} className="mf-media-hint">
            Screen readers skip this image until it has alt text.
          </p>
        ) : null}
        <Switch
          label="Only decoration"
          checked={shownDecorative}
          disabled={busy}
          onChange={(on) => {
            edit({ decorative: on });
          }}
        />
        <div>
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? "Saving…" : "Save"}
          </Button>
        </div>
      </form>
      <dl className="mf-media-facts">
        <div>
          <dt>File</dt>
          <dd>{image.filename}</dd>
        </div>
        <div>
          <dt>Size</dt>
          <dd>
            {image.width} × {image.height}, {kilobytes(image.bytes)}
          </dd>
        </div>
        <div>
          <dt>Added</dt>
          <dd>
            {new Date(image.created_at).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" })}
            {image.uploaded_by ? ` by ${image.uploaded_by}` : ""}
          </dd>
        </div>
        <div>
          <dt>Used in</dt>
          <dd>
            {uses.length ? (
              <ul role="list" className="mf-media-uses">
                {uses.map((use) => (
                  <li key={use.link}>
                    <a href={use.link}>{use.label}</a>
                  </li>
                ))}
              </ul>
            ) : (
              "Nowhere yet"
            )}
          </dd>
        </div>
      </dl>
      <div className="mf-media-actions">
        <Button
          onClick={() => {
            void navigator.clipboard.writeText(image.url).then(() => { toast({ tone: "success", text: "The link is copied." }); });
          }}
        >
          Copy link
        </Button>
        <input ref={replacing} type="file" accept={ACCEPT} className="mf-media-file" aria-label="Replace the file" tabIndex={-1} onChange={(event) => void replace(event)} />
        <Button disabled={busy} onClick={() => replacing.current?.click()}>
          Replace
        </Button>
        <Button disabled={uses.length > 0 || busy} onClick={() => void remove()}>
          Delete
        </Button>
      </div>
      {uses.length > 0 ? <p className="mf-media-muted">A file that's in use can't be deleted until it's removed from those pages.</p> : null}
    </Card>
  );
}
