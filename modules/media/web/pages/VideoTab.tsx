// Media's Video tab (`dev plans/contracts/video-and-players.md` §2 D; VM
// Website's AdminMedia board, its Video states): the videos without captions
// called out, a file over 500 MB refused before it's sent, each upload's
// progress with Cancel, and one video at a time in a side panel: its title,
// poster, captions and YouTube link, where it's placed, Replace for its file
// (`dev plans/contracts/video-replace.md`), and Delete once nothing places
// it. Uploads go straight to the bucket (`components/videos`).
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type ChangeEvent, type SubmitEvent } from "react";
import { useSearchParams } from "react-router";

import {
  ApiProblem,
  Attention,
  Button,
  Card,
  Chip,
  Dialog,
  EmptyState,
  Field,
  Icon,
  Input,
  LoadError,
  Pill,
  SearchBox,
  useSession,
  useToast,
} from "@/kernel";

import { VIDEOS, api, useApiQuery, type Video, type VideoPage } from "../api";
import { ImagePicker } from "../components/ImagePicker";
import { StillGoing, useHere, useHold, type Held } from "../components/leaving";
import { VIDEO_ACCEPT, failure, replaceVideo, tooBig, uploadVideo } from "../components/videos";

const ONE = "/api/media/admin/videos/{video_id}";

/** A length as people read it: "3:12", or "1:02:05". */
export function length(ms: number): string {
  const total = Math.max(0, Math.round(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = String(total % 60).padStart(2, "0");
  return hours ? `${String(hours)}:${String(minutes).padStart(2, "0")}:${seconds}` : `${String(minutes)}:${seconds}`;
}

export function size(bytes: number): string {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
  if (bytes >= 1024 * 1024) return `${String(Math.round(bytes / (1024 * 1024)))} MB`;
  return `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
}

function captionsName(video: Video): string {
  const stem = video.filename.replace(/\.[^.]+$/, "") || "captions";
  return `${stem}.vtt`;
}

/** An upload in progress; `finishing` while its file is in the bucket and the video is being made, past cancelling. */
/** `waiting`: something dropped, and waits to be sent again (decision 0115). */
export type VideoUpload = { key: string; name: string; bytes: number; sent: number; finishing: boolean; waiting: boolean; cancel: () => void };

/** Media's uploads in progress, and the last file refused for its size, for the header's Upload and the tab. */
export function useVideoUploads(onMade: (video: Video) => void) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [uploads, setUploads] = useState<VideoUpload[]>([]);
  const [tooLarge, setTooLarge] = useState<string | null>(null);
  // What to do with a finished one as the page is now, not as it was when its file was picked.
  const made = useRef(onMade);
  useEffect(() => {
    made.current = onMade;
  });
  // They go on when the page is left, their rows gone with it: a note there names what failed.
  const here = useHere();

  function update(key: string, change: Partial<VideoUpload>) {
    setUploads((now) => now.map((each) => (each.key === key ? { ...each, ...change } : each)));
  }

  function forget(key: string) {
    setUploads((now) => now.filter((each) => each.key !== key));
  }

  async function start(file: File) {
    if (tooBig(file)) {
      setTooLarge(file.name);
      return;
    }
    setTooLarge(null);
    const key = `${file.name}-${String(Date.now())}-${String(Math.random())}`;
    const controller = new AbortController();
    setUploads((now) => [
      ...now,
      {
        key,
        name: file.name,
        bytes: file.size,
        sent: 0,
        finishing: false,
        waiting: false,
        // The row goes at once: what's still reading the file stops on the signal (CodeRabbit on #188).
        cancel: () => {
          controller.abort();
          forget(key);
        },
      },
    ]);
    try {
      const video = await uploadVideo(
        file,
        (sent) => {
          update(key, { sent });
        },
        controller.signal,
        (finishing) => {
          update(key, { finishing });
        },
        (waiting) => {
          update(key, { waiting });
        },
      );
      await queryClient.invalidateQueries({ queryKey: ["get", VIDEOS] });
      made.current(video);
      toast({ tone: "success", text: `${video.filename} is in the library.` });
    } catch (error) {
      if (!controller.signal.aborted) toast({ tone: "danger", text: here.current ? failure(error) : `${file.name} didn't go up. ${failure(error)}` });
    } finally {
      forget(key);
    }
  }

  return { uploads, tooLarge, start };
}

/** An upload's row: its name, its bar, how far it's got, and Cancel until its file is in the bucket.
 * `doing` names a replace in the panel ("Replacing video-4.webm"); the grid's rows say the name alone. */
function UploadRow({ upload, doing }: { upload: VideoUpload; doing?: string }) {
  const percent = upload.bytes ? Math.min(100, Math.round((upload.sent / upload.bytes) * 100)) : 0;
  return (
    <div className="mf-media-thumb mf-media-uploading">
      <span aria-hidden="true" className="mf-media-blank" />
      <span className="mf-media-thumb-name">{doing ? `${doing} ${upload.name}` : upload.name}</span>
      <span role="progressbar" aria-label={`${doing ?? "Uploading"} ${upload.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} className="mf-media-progress">
        <span style={{ width: `${String(percent)}%` }} />
      </span>
      <span className="mf-media-held">
        {/* Here from the start, empty: a screen reader says what's put into it, not one that comes with its words. */}
        <span role="status" className="mf-media-muted">
          {upload.waiting ? "Connection dropped. Trying again." : null}
        </span>
        <span className="mf-media-muted" aria-hidden={upload.waiting || undefined}>
          {percent}% of {size(upload.bytes)}
        </span>
      </span>
      {/* Once the file is in the bucket the video is being made, and a cancel can't stop that (CodeRabbit on #188). */}
      {!upload.finishing ? (
        <Button size="small" onClick={upload.cancel}>
          Cancel
        </Button>
      ) : (
        <span className="mf-media-muted">Finishing…</span>
      )}
    </div>
  );
}

type VideoQuery = { q?: string; no_captions?: boolean };

function useVideoList(query: VideoQuery) {
  const found = useInfiniteQuery({
    queryKey: ["get", VIDEOS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }): Promise<VideoPage> => {
      const { data } = await api.GET(VIDEOS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The library answered without its page.");
      return data;
    },
    getNextPageParam: (last: VideoPage) => last.next_cursor ?? undefined,
  });
  const items: Video[] = found.data?.pages.flatMap((page) => page.items) ?? [];
  return { found, items, missing: found.data?.pages[0]?.no_captions ?? 0, loaded: found.data !== undefined };
}

type VideoTabProps = {
  uploads: VideoUpload[];
  tooLarge: string | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
  /** What the open panel would lose, kept by the page, which asks before it's left. */
  held: Held | null;
  onHold: (held: Held | null) => void;
};

export function VideoTab({ uploads, tooLarge, selected, onSelect, held, onHold }: VideoTabProps) {
  const [search, setSearch] = useSearchParams();
  const onlyMissing = search.get("no_captions") === "1";
  const [q, setQ] = useState("");
  // The other video, picked while this one held something, and whether that was a file on its way.
  const [asking, setAsking] = useState<{ next: string; aboutFile: boolean } | null>(null);
  // Nothing to lose any more: a question about what's typed goes, and this video stays open. One that
  // began with a file waits for its answer, or a press meant for it lands on the page.
  if (asking && !asking.aboutFile && !held) setAsking(null);
  const list = useVideoList({ ...(q ? { q } : {}), no_captions: onlyMissing });
  const listed = list.found;
  const queryClient = useQueryClient();
  const items = list.items;
  // "Fix it": with the filter on and nothing picked, the first without captions is open.
  const shown = selected ?? (onlyMissing ? (items[0]?.id ?? null) : null);

  function choose(next: string) {
    if (held && next !== shown) {
      setAsking({ next, aboutFile: held.sending });
      return;
    }
    onSelect(next);
  }

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["get", VIDEOS] });
  }

  return (
    <>
      {list.missing > 0 ? (
        <Attention
          tone="warning"
          what={`${String(list.missing)} ${list.missing === 1 ? "video has" : "videos have"} no captions`}
          why="People who can't hear it miss what's said. Add a captions file (WebVTT) to each video with speech."
          action={{ label: "Fix it", to: "/admin/media?tab=video&no_captions=1" }}
        />
      ) : null}
      {tooLarge ? (
        <div role="alert" className="mf-media-alert">
          <Attention tone="danger" what={`${tooLarge} is over 500 MB, so it wasn't uploaded`} why="A video can be up to 500 MB. Export a smaller copy (MP4, H.264 and AAC) and upload that." />
        </div>
      ) : null}
      <div className="mf-media-filters">
        <SearchBox
          label="Search videos"
          value={q}
          onChange={(event) => {
            setQ(event.target.value);
          }}
        />
        <Chip
          pressed={onlyMissing}
          onPressedChange={(pressed) => {
            setSearch(pressed ? { tab: "video", no_captions: "1" } : { tab: "video" });
          }}
        >
          No captions
        </Chip>
        <span className="mf-media-muted">MP4 or WebM, up to 500 MB each.</span>
      </div>
      <div className="mf-media-layout">
        <section aria-label="The videos" className="mf-media-library">
          {listed.isError && !listed.data ? (
            <LoadError what="The videos" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : list.loaded && items.length === 0 && uploads.length === 0 ? (
            <EmptyState title={q || onlyMissing ? "Nothing matches" : "No videos yet"}>
              {q || onlyMissing ? "Try other words, or clear the filter." : "Upload the first one: it's then here for every player."}
            </EmptyState>
          ) : (
            <ul role="list" className="mf-media-grid mf-media-grid--video">
              {uploads.map((upload) => (
                <li key={upload.key}>
                  <UploadRow upload={upload} />
                </li>
              ))}
              {items.map((video) => (
                <li key={video.id}>
                  <button
                    type="button"
                    className="mf-media-thumb"
                    aria-pressed={shown === video.id}
                    // The words the tile shows, in the order it shows them (its length, its file, its pill), then
                    // the title: a name that holds the visible words (WCAG 2.5.3), which axe's
                    // label-content-name-mismatch found in a browser.
                    aria-label={`${length(video.duration_ms)} ${video.filename}${video.captions ? "" : " No captions"}, ${video.title}`}
                    onClick={() => {
                      choose(video.id);
                    }}
                  >
                    <span className="mf-media-still">
                      {video.poster ? <img src={video.poster.url} srcSet={video.poster.srcset} sizes="13rem" alt="" width={video.poster.width} height={video.poster.height} /> : <span className="mf-media-blank" />}
                      <span className="mf-media-length">{length(video.duration_ms)}</span>
                    </span>
                    {/* A space between the length and the file's name, as the name has it: the button is a flex column, so none is drawn. */}
                    {" "}
                    <span className="mf-media-thumb-name">{video.filename}</span>
                    {video.captions ? null : (
                      <>
                        {" "}
                        <Pill tone="warning">No captions</Pill>
                      </>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {listed.isFetchNextPageError ? (
            <LoadError what="The next videos" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
          ) : listed.error && listed.data ? (
            <LoadError what="The videos" error={listed.error} onRetry={() => void listed.refetch()} />
          ) : listed.hasNextPage ? (
            <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
              {listed.isFetchingNextPage ? "Loading…" : "Show more"}
            </Button>
          ) : null}
        </section>
        {shown ? (
          <VideoPanel
            key={shown}
            id={shown}
            onHold={onHold}
            onKeep={() => {
              onSelect(shown);
            }}
            onGone={() => {
              onSelect(null);
            }}
            onChanged={refresh}
          />
        ) : null}
      </div>
      {asking?.aboutFile ? (
        <StillGoing
          sending={held?.sending ?? false}
          changed={held?.changed ?? false}
          act="open the other video"
          go="Open it anyway"
          onStay={() => {
            setAsking(null);
          }}
          onGo={() => {
            onSelect(asking.next);
            setAsking(null);
          }}
        />
      ) : asking ? (
        <Dialog
          title="Your changes aren't saved"
          onClose={() => {
            setAsking(null);
          }}
        >
          <p className="mf-dialog-lead">Open the other video and leave this one as it was?</p>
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
                onSelect(asking.next);
                setAsking(null);
              }}
            >
              Leave it
            </Button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

type PanelProps = {
  id: string;
  onHold: (held: Held | null) => void;
  /** Picks this video, open only as the first without captions until now: it stays open while it holds something. */
  onKeep: () => void;
  onGone: () => void;
  onChanged: () => Promise<void>;
};

function VideoPanel({ id, onHold, onKeep, onGone, onChanged }: PanelProps) {
  const fields = useId();
  const one = useApiQuery("get", ONE, { params: { path: { video_id: id } } });
  const queryClient = useQueryClient();
  const toast = useToast();
  const captionsInput = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState<string | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const [problem, setProblem] = useState<{ title?: string; link?: string; form?: string }>({});
  const [busy, setBusy] = useState(false);
  // The version a draft was typed against: a refresh meanwhile mustn't turn it into a save over
  // another's change (CodeRabbit on #188, as the Images panel keeps it).
  const [base, setBase] = useState<number | null>(null);
  const [picking, setPicking] = useState(false);
  const [playing, setPlaying] = useState(false);
  const session = useSession();
  const mayReplace = session.status === "signed-in" && session.can("media.video.manage");
  const replaceInput = useRef<HTMLInputElement>(null);
  const [replacing, setReplacing] = useState<VideoUpload | null>(null);
  const replaceSignal = useRef<AbortController | null>(null);
  const video = one.data;
  const dirty = title !== null || link !== null;
  // Once the file is in the bucket the replace is made whether the panel is open or not.
  useHold(onHold, dirty, replacing !== null && !replacing.finishing, saveDraft);
  // While a replace is sending, the panel's other buttons wait for it.
  const locked = busy || replacing !== null;

  // A replace still sending when the panel closes is cancelled: its ticket and what landed go.
  useEffect(
    () => () => {
      replaceSignal.current?.abort();
    },
    [],
  );

  /** The video as it's saved now. A title or link typed but not saved stays, unless this was their save:
   * a poster or captions change answers the video without them (Codex on #188). */
  /** The panel's own poster or captions change moved the version on from `sent`: a draft typed on
   * that one goes with it, or its save would be refused for our own change (Codex on #188). Only
   * when ours was the one change since: the captions routes check no version, so an answer further
   * on means someone else saved too, and the draft keeps its own to meet theirs (CodeRabbit on #188). */
  function carry(sent: number, fresh: Video) {
    setBase((typed) => (typed === sent && fresh.version === sent + 1 ? fresh.version : typed));
  }

  async function settle(fresh: Video, keepDrafts = false) {
    queryClient.setQueryData(["get", ONE, { params: { path: { video_id: id } } }], fresh);
    if (!keepDrafts) {
      setTitle(null);
      setLink(null);
      setBase(null);
    }
    await onChanged();
  }

  async function change(
    body: { title?: string; youtube_url?: string | null; poster_image_id?: string | null },
    keepDrafts = false,
    version = video?.version ?? 1,
  ): Promise<string | null> {
    if (!video) return null;
    setBusy(true);
    setProblem({});
    try {
      const { data } = await api.PATCH(ONE, { params: { path: { video_id: video.id } }, body: { version, ...body } });
      if (data) {
        if (keepDrafts) carry(version, data);
        await settle(data, keepDrafts);
      }
      return null;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "media.changed") {
        // What was typed stays, to be checked against the new version and saved over it on purpose
        // (CodeRabbit on #188): the next save goes against the version just read.
        const fresh = await one.refetch();
        if (fresh.data && (title !== null || link !== null)) setBase(fresh.data.version);
        const said = "Someone changed this video since you opened it. What you typed is kept: save again to put it over theirs.";
        setProblem({ form: said });
        return said;
      }
      if (error instanceof ApiProblem && error.code === "media.not_youtube") {
        setProblem({ link: error.detail });
        return error.detail;
      }
      const said = error instanceof ApiProblem ? (error.errors["body.title"]?.[0] ?? error.detail) : "That didn't save. Try again.";
      setProblem({ form: said });
      return said;
    } finally {
      setBusy(false);
    }
  }

  async function saveDraft(): Promise<string | null> {
    if (!video) return null;
    const body: { title?: string; youtube_url?: string | null } = {};
    if (title !== null) body.title = title;
    if (link !== null) body.youtube_url = link.trim() ? link.trim() : null;
    return change(body, false, base ?? video.version);
  }

  if (one.isError) return <LoadError what="the video" error={one.error} onRetry={() => void one.refetch()} />;
  if (!video) return null;
  const uses = video.used_in ?? [];

  async function save(event: SubmitEvent) {
    event.preventDefault();
    if (busy) return;
    if ((await saveDraft()) === null) toast({ tone: "success", text: "Saved." });
  }

  async function captions(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !video) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const sent = video.version;
      const { data } = await api.PUT("/api/media/admin/videos/{video_id}/captions", {
        params: { path: { video_id: video.id } },
        body: form as never,
        bodySerializer: () => form,
      });
      if (data) {
        carry(sent, data);
        await settle(data, true);
      }
      toast({ tone: "success", text: "The captions are added." });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "The captions didn't upload. Try again." });
    } finally {
      setBusy(false);
    }
  }

  async function removeCaptions() {
    if (!video) return;
    setBusy(true);
    try {
      const sent = video.version;
      const { data } = await api.DELETE("/api/media/admin/videos/{video_id}/captions", { params: { path: { video_id: video.id } } });
      if (data) {
        carry(sent, data);
        await settle(data, true);
      }
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "That didn't go through. Try again." });
    } finally {
      setBusy(false);
    }
  }

  async function replace(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !video || replacing) return;
    const controller = new AbortController();
    replaceSignal.current = controller;
    const sent = video.version;
    onKeep();
    setPlaying(false);
    setReplacing({
      key: file.name,
      name: file.name,
      bytes: file.size,
      sent: 0,
      finishing: false,
      waiting: false,
      cancel: () => {
        controller.abort();
        setReplacing(null);
      },
    });
    try {
      const fresh = await replaceVideo(
        video.id,
        file,
        (bytes) => {
          setReplacing((now) => (now ? { ...now, sent: bytes } : now));
        },
        controller.signal,
        (finishing) => {
          setReplacing((now) => (now ? { ...now, finishing } : now));
        },
        (waiting) => {
          setReplacing((now) => (now ? { ...now, waiting } : now));
        },
      );
      // A title or link typed meanwhile stays, and saves on the version the replace gave.
      carry(sent, fresh);
      await settle(fresh, true);
      toast({ tone: "success", text: "Replaced: every page that places it plays the new file." });
    } catch (error) {
      if (!controller.signal.aborted) toast({ tone: "danger", text: failure(error) });
    } finally {
      // A replace cancelled while its ticket was asked for ends after the next one starts:
      // only the replace still sending may clear the row and the panel's buttons.
      if (replaceSignal.current === controller) {
        replaceSignal.current = null;
        setReplacing(null);
      }
    }
  }

  async function remove() {
    if (!video) return;
    try {
      await api.DELETE(ONE, { params: { path: { video_id: video.id } } });
      await onChanged();
      onGone();
      toast({ tone: "success", text: `${video.filename} is deleted.` });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof ApiProblem ? error.detail : "That didn't delete. Try again." });
    }
  }

  const shownTitle = title ?? video.title;
  const shownLink = link ?? video.youtube_url ?? "";
  return (
    <Card className="mf-media-panel">
      <div className="mf-media-stage">
        {replacing ? (
          <UploadRow upload={replacing} doing="Replacing" />
        ) : playing ? (
          // crossOrigin: the captions may be at the bucket's own address, which a <track> reads only with CORS (Codex on #188).
          <video className="mf-media-player" src={video.src} poster={video.poster?.url} crossOrigin="anonymous" controls autoPlay playsInline preload="metadata" aria-label={video.title}>
            {video.captions ? <track kind="captions" src={video.captions} srcLang="en" label="Captions" /> : null}
          </video>
        ) : (
          <>
            {video.poster ? <img src={video.poster.url} srcSet={video.poster.srcset} sizes="20rem" alt="" className="mf-media-preview mf-media-preview--video" /> : <span className="mf-media-blank" />}
            <button
              type="button"
              className="mf-media-play"
              aria-label={`Play ${video.title}`}
              onClick={() => {
                setPlaying(true);
              }}
            >
              <Icon name="play" />
            </button>
          </>
        )}
      </div>
      <form className="mf-media-describe mf-media-describe--video" onSubmit={(event) => void save(event)} noValidate>
        <Field id={`${fields}-title`} label="Title: what the site calls it" error={problem.title ?? problem.form}>
          <Input
            value={shownTitle}
            maxLength={200}
            disabled={busy}
            onChange={(event) => {
              if (base === null) setBase(video.version);
              setTitle(event.target.value);
              onKeep();
            }}
          />
        </Field>
        <div className="mf-media-part">
          <span className="mf-media-label">Poster: the picture before it plays</span>
          <div className="mf-media-poster-row">
            {video.poster ? <img src={video.poster.url} alt="" className="mf-media-poster" /> : <span className="mf-media-poster mf-media-blank" />}
            <span className="mf-media-actions">
              <Button
                size="small"
                disabled={locked}
                onClick={() => {
                  setPicking(true);
                }}
              >
                Pick from Media
              </Button>
              <Button size="small" disabled={locked || video.poster_image_id === null} onClick={() => void change({ poster_image_id: null }, true)}>
                Use the first frame
              </Button>
            </span>
          </div>
        </div>
        <div className="mf-media-part">
          <span className="mf-media-label">Captions (WebVTT)</span>
          <input ref={captionsInput} type="file" accept=".vtt,text/vtt" className="mf-media-file" aria-label="Captions file" tabIndex={-1} onChange={(event) => void captions(event)} />
          {video.captions ? (
            <div className="mf-media-captions">
              <span>{captionsName(video)}</span>
              <span className="mf-media-actions">
                {/* Short words, so the row fits; the panel has a Replace of its own, so each says the rest to a screen reader (0.2.8). */}
                <Button size="small" aria-label="Replace captions" disabled={locked} onClick={() => captionsInput.current?.click()}>
                  Replace
                </Button>
                <Button size="small" aria-label="Remove captions" disabled={locked} onClick={() => void removeCaptions()}>
                  Remove
                </Button>
              </span>
            </div>
          ) : (
            <>
              <div>
                <Button size="small" icon="upload" disabled={locked} onClick={() => captionsInput.current?.click()}>
                  Add captions
                </Button>
              </div>
              <p className="mf-media-hint">People who can't hear it miss what's said until it has captions.</p>
            </>
          )}
        </div>
        <Field id={`${fields}-youtube`} label="YouTube link (optional)" hint="With a link, the site plays YouTube's, and this file if the link goes." error={problem.link}>
          <Input
            type="url"
            placeholder="https://youtu.be/…"
            value={shownLink}
            maxLength={500}
            disabled={busy}
            onChange={(event) => {
              if (base === null) setBase(video.version);
              setLink(event.target.value);
              onKeep();
            }}
          />
        </Field>
        <div>
          <Button type="submit" variant="primary" disabled={locked}>
            {busy ? "Saving…" : "Save"}
          </Button>
        </div>
      </form>
      <dl className="mf-media-facts">
        <div>
          <dt>File</dt>
          <dd>{video.filename}</dd>
        </div>
        <div>
          <dt>Format</dt>
          <dd>{video.content_type === "video/mp4" ? "MP4: H.264 and AAC" : "WebM"}</dd>
        </div>
        <div>
          <dt>Length and size</dt>
          <dd>
            {length(video.duration_ms)}, {video.width} × {video.height}, {size(video.bytes)}
          </dd>
        </div>
        <div>
          <dt>Added</dt>
          <dd>
            {new Date(video.created_at).toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" })}
            {video.uploaded_by ? ` by ${video.uploaded_by.name}` : ""}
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
          disabled={replacing !== null}
          onClick={() => {
            void navigator.clipboard.writeText(video.src).then(() => {
              toast({ tone: "success", text: "The link is copied." });
            });
          }}
        >
          Copy link
        </Button>
        {mayReplace ? (
          <>
            <input ref={replaceInput} type="file" accept={VIDEO_ACCEPT} className="mf-media-file" aria-label="Replace the file" tabIndex={-1} onChange={(event) => void replace(event)} />
            <Button disabled={locked} onClick={() => replaceInput.current?.click()}>
              Replace
            </Button>
          </>
        ) : null}
        <Button disabled={uses.length > 0 || locked} onClick={() => void remove()}>
          Delete
        </Button>
      </div>
      {uses.length > 0 ? <p className="mf-media-muted">A file that's in use can't be deleted until it's removed from those pages.</p> : null}
      {picking ? (
        <ImagePicker
          title="Choose a poster"
          onPick={(image) => {
            setPicking(false);
            void change({ poster_image_id: image.id }, true);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </Card>
  );
}
