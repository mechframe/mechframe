// media 0.2.1's player (`dev plans/contracts/video-and-players.md` §2 E): the
// state and the controls of an uploaded video, for the site to draw. media
// gives the logic, not the look: a site draws its own bar, big Play and
// captions over the picture, from `VideoControls`.
//
//     const controls = useVideo(video, { onPlay: claim });
//     <div ref={controls.stageRef}>
//       <video ref={controls.videoRef} {...controls.props} />
//       {controls.cue ? <p>{controls.cue}</p> : null}
//       <button onClick={controls.toggle}>…</button>
//       <div {...controls.seekProps} />
//     </div>
//
// Taking turns with the music and YouTube (audio-player's `useExclusive`, as
// embeds' `VideoPlaylist` does): `onPlay` is called at each start, and `pause`
// stays the same function for as long as the video's element does.
//
//     const claim = useExclusive(() => {
//       controls.pause();
//     });
//     const controls = useVideo(video, { onPlay: claim });
//
// media doesn't require audio-player: the slider's keys and words below are
// copied from its `seekProps`, so the two bars read the same to a screen reader.
import { createElement, useCallback, useEffect, useRef, useState, useSyncExternalStore, type ComponentProps, type KeyboardEvent } from "react";

import type { PublicVideo } from "../api";

export type VideoState = "idle" | "loading" | "playing" | "paused" | "ended" | "failed";

export type UseVideoOptions = {
  /** Called each time the video starts playing: not when it plays on after buffering. */
  onPlay?: (() => void) | undefined;
};

/** What goes on the `<video>`; its `ref` is `videoRef`. */
export type VideoProps = Pick<ComponentProps<"video">, "src" | "poster" | "preload" | "playsInline" | "crossOrigin" | "children">;

export type VideoControls = {
  /** The `<video>`'s ref, and the element that goes full screen (the video itself when there is none). */
  videoRef: (node: HTMLVideoElement | null) => void;
  stageRef: (node: HTMLElement | null) => void;
  props: VideoProps;
  state: VideoState;
  /** Plays, or pauses what plays or loads; plays again from the end, and tries a failed file again. */
  toggle: () => void;
  pause: () => void;
  position_ms: number;
  /** The file's own length once it's known, else the library's; null with no video. */
  duration_ms: number | null;
  seek: (ms: number) => void;
  /** A slider's words and keys, as audio-player's bar has them: spread them on the bar. */
  seekProps: {
    role: "slider";
    tabIndex: 0;
    "aria-label": string;
    "aria-valuemin": 0;
    "aria-valuemax": number;
    "aria-valuenow": number;
    "aria-valuetext": string;
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
  };
  /** Whether the video has captions at all: whether to offer the button. */
  captions: boolean;
  captionsOn: boolean;
  toggleCaptions: () => void;
  /** The caption showing now, its tags removed, for the site to draw over the picture. */
  cue: string | null;
  muted: boolean;
  toggleMute: () => void;
  fullScreen: boolean;
  toggleFullScreen: () => void;
};

/** How far a seek key moves (audio-player's `SEEK_STEP_MS`). */
const SEEK_STEP_MS = 5000;

/** A time as people read it: "3:12", or "1:02:05". */
function clock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = String(total % 60).padStart(2, "0");
  return hours ? `${String(hours)}:${String(minutes).padStart(2, "0")}:${secs}` : `${String(minutes)}:${secs}`;
}

const ENTITIES: Record<string, string> = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&nbsp;": " ", "&lrm;": "", "&rlm;": "" };

/** A WebVTT cue's text as plain words: its tags (`<c.yellow>`, `<v Ann>`, `<00:00:02.000>`) removed, its entities read once. */
function plain(raw: string): string {
  return raw
    .replace(/<[^>]*>/g, "")
    .replace(/&(?:amp|lt|gt|nbsp|lrm|rlm);/g, (entity) => ENTITIES[entity] ?? entity)
    .trim();
}

/** The cues showing now, a line each; null when there are none, or none with words. */
function cueText(cues: TextTrackCueList | null): string | null {
  if (!cues) return null;
  const lines: string[] = [];
  for (let at = 0; at < cues.length; at += 1) {
    const cue = cues[at];
    const words = cue && "text" in cue && typeof cue.text === "string" ? plain(cue.text) : "";
    if (words) lines.push(words);
  }
  return lines.length ? lines.join("\n") : null;
}

/**
 * What the player writes to the page's own objects. The element and its track are the browser's,
 * not React's state to keep, so the writes live out here.
 */
function setTime(element: HTMLVideoElement, seconds: number) {
  element.currentTime = seconds;
}
function setSound(element: HTMLVideoElement, muted: boolean) {
  element.muted = muted;
}
function setCaptionMode(track: TextTrack, mode: TextTrackMode) {
  track.mode = mode;
}

/** The video's captions track, once its `<track>` is in the page. */
function captionTrack(element: HTMLVideoElement | null): TextTrack | null {
  const found: TextTrack | undefined = element?.querySelector("track")?.track;
  return found ?? null;
}

/** The full screen API's two shapes: the standard one on an element, and an iPhone's on the video alone. */
type FullScreenApi = {
  requestFullscreen?: () => Promise<void>;
  webkitEnterFullscreen?: () => void;
  webkitExitFullscreen?: () => void;
};

export function useVideo(video: PublicVideo | null, { onPlay }: UseVideoOptions = {}): VideoControls {
  const [element, setElement] = useState<HTMLVideoElement | null>(null);
  const [stage, setStage] = useState<HTMLElement | null>(null);
  const [state, setState] = useState<VideoState>("idle");
  const [position, setPosition] = useState(0);
  const [length, setLength] = useState<number | null>(null);
  const [wantCaptions, setWantCaptions] = useState(false);
  const [muted, setMuted] = useState(false);
  const [fullScreen, setFullScreen] = useState(false);
  // An iPhone's full screen holds the video alone, never the site's stage around it.
  const [videoAlone, setVideoAlone] = useState(false);

  // Another video is another start: its own time and state, in this render. The viewer's
  // choices (captions, sound) stay with the element.
  const key = video?.id ?? null;
  const [seen, setSeen] = useState(key);
  if (seen !== key) {
    setSeen(key);
    setState("idle");
    setPosition(0);
    setLength(null);
  }
  // Read when the page's events and a play() that fails come, after this render.
  const current = useRef(key);
  const started = useRef(false);
  useEffect(() => {
    current.current = key;
    started.current = false;
  }, [key]);
  const onPlayRef = useRef(onPlay);
  useEffect(() => {
    onPlayRef.current = onPlay;
  }, [onPlay]);

  const videoRef = useCallback((node: HTMLVideoElement | null) => {
    setElement(node);
    setMuted(node ? node.muted : false);
  }, []);
  const stageRef = useCallback((node: HTMLElement | null) => {
    setStage(node);
  }, []);

  // The page's events: what the state, the clock and the sound are.
  useEffect(() => {
    if (!element) return;
    const stops = () => {
      started.current = false;
    };
    const handlers: Record<string, () => void> = {
      playing: () => {
        setState("playing");
        if (started.current) return;
        started.current = true;
        onPlayRef.current?.();
      },
      // Playing on after buffering is the same start, so `started` stays.
      waiting: () => {
        setState((was) => (was === "playing" ? "loading" : was));
      },
      pause: () => {
        stops();
        setState("paused");
      },
      ended: () => {
        stops();
        setState("ended");
      },
      error: () => {
        stops();
        setState("failed");
      },
      timeupdate: () => {
        setPosition(Math.round(element.currentTime * 1000));
      },
      durationchange: () => {
        setLength(Number.isFinite(element.duration) && element.duration > 0 ? Math.round(element.duration * 1000) : null);
      },
      volumechange: () => {
        setMuted(element.muted);
      },
      webkitbeginfullscreen: () => {
        setFullScreen(true);
        setVideoAlone(true);
      },
      webkitendfullscreen: () => {
        setFullScreen(false);
        setVideoAlone(false);
      },
    };
    handlers["loadedmetadata"] = handlers["durationchange"] ?? (() => undefined);
    // With no video chosen, what the element still says is the last file's, let go of: it changes nothing.
    const listeners = Object.entries(handlers).map(([name, handler]) => {
      const listener = () => {
        if (current.current !== null) handler();
      };
      element.addEventListener(name, listener);
      return [name, listener] as const;
    });
    return () => {
      for (const [name, listener] of listeners) element.removeEventListener(name, listener);
    };
  }, [element]);

  // A video taken away while the <video> stays: it stops and lets its file go. Removing `src`
  // doesn't (the loaded file plays on), and nothing else calls `pause` on this path.
  const had = useRef(false);
  useEffect(() => {
    if (key !== null) {
      had.current = true;
    } else if (had.current && element) {
      had.current = false;
      element.pause();
      element.load();
    }
  }, [key, element]);

  // Full screen, by the standard API: the page says when it begins and ends, as Escape ends it too.
  const area = stage ?? element;
  useEffect(() => {
    if (!area) return;
    const changed = () => {
      setFullScreen(document.fullscreenElement === area);
    };
    document.addEventListener("fullscreenchange", changed);
    return () => {
      document.removeEventListener("fullscreenchange", changed);
    };
  }, [area]);

  // The captions: the track stays disabled, so nothing loads, until they're switched on; then
  // hidden, which loads its cues and fires `cuechange` without the browser drawing them. In a
  // full screen of the video alone (no stage given, or an iPhone's) the site's cue isn't there
  // to be seen, so the browser draws them: showing (CodeRabbit on #196).
  const hasCaptions = Boolean(video?.captions);
  const captionsOn = wantCaptions && hasCaptions;
  const nativeCaptions = fullScreen && (videoAlone || !stage);
  useEffect(() => {
    const track = hasCaptions ? captionTrack(element) : null;
    if (track) setCaptionMode(track, captionsOn ? (nativeCaptions ? "showing" : "hidden") : "disabled");
  }, [element, hasCaptions, captionsOn, nativeCaptions]);
  // The track's cues are the page's to change, so they're read as an external store.
  const watch = useCallback(
    (changed: () => void) => {
      const track = hasCaptions ? captionTrack(element) : null;
      if (!track) return () => undefined;
      track.addEventListener("cuechange", changed);
      return () => {
        track.removeEventListener("cuechange", changed);
      };
    },
    [element, hasCaptions],
  );
  const cue = useSyncExternalStore(watch, () => (captionsOn ? cueText(captionTrack(element)?.activeCues ?? null) : null));

  const duration = length ?? video?.duration_ms ?? null;

  const pause = useCallback(() => {
    element?.pause();
  }, [element]);

  const toggle = () => {
    if (!element || !video) return;
    if (state === "playing" || state === "loading") {
      element.pause();
      return;
    }
    // A file that failed is read again; one at its end plays from the start by itself.
    if (state === "failed") element.load();
    setState("loading");
    const mine = video.id;
    Promise.resolve(element.play()).catch((problem: unknown) => {
      const name = problem instanceof DOMException ? problem.name : "";
      // A pause or another file cut it short: the page's events say where it stands.
      if (name === "AbortError" || current.current !== mine) return;
      // The browser wants the viewer's own press: nothing is wrong with the file.
      setState(name === "NotAllowedError" ? "paused" : "failed");
    });
  };

  const seek = (ms: number) => {
    if (!element) return;
    const to = Math.max(0, duration ? Math.min(ms, duration) : ms);
    setTime(element, to / 1000);
    setPosition(to);
  };

  const length_ = duration ?? 0;
  const at = Math.min(position, length_ || position);
  const seekProps: VideoControls["seekProps"] = {
    role: "slider",
    tabIndex: 0,
    "aria-label": "Seek",
    "aria-valuemin": 0,
    "aria-valuemax": Math.round(length_ / 1000),
    "aria-valuenow": Math.round(at / 1000),
    "aria-valuetext": length_ ? `${clock(at)} of ${clock(length_)}` : clock(at),
    onKeyDown: (event) => {
      const moves: Record<string, number> = {
        ArrowRight: at + SEEK_STEP_MS,
        ArrowUp: at + SEEK_STEP_MS,
        ArrowLeft: at - SEEK_STEP_MS,
        ArrowDown: at - SEEK_STEP_MS,
        Home: 0,
        End: length_,
      };
      const to = moves[event.key];
      if (to === undefined) return;
      event.preventDefault();
      seek(to);
    },
  };

  const toggleFullScreen = () => {
    if (!element || !area) return;
    const phone: FullScreenApi = element;
    if (fullScreen) {
      if (document.fullscreenElement) void document.exitFullscreen();
      else phone.webkitExitFullscreen?.();
      return;
    }
    const standard: FullScreenApi = area;
    if (standard.requestFullscreen) {
      // Refused (a frame that doesn't allow it): the page stays as it is.
      standard.requestFullscreen().catch(() => undefined);
    } else {
      phone.webkitEnterFullscreen?.();
    }
  };

  const props: VideoProps = {
    ...(video ? { src: video.src } : {}),
    ...(video?.poster ? { poster: video.poster.url } : {}),
    preload: "metadata",
    playsInline: true,
    crossOrigin: "anonymous",
    children: video?.captions ? createElement("track", { kind: "captions", src: video.captions, label: "Captions" }) : undefined,
  };

  return {
    videoRef,
    stageRef,
    props,
    state,
    toggle,
    pause,
    position_ms: position,
    duration_ms: duration,
    seek,
    seekProps,
    captions: hasCaptions,
    captionsOn,
    toggleCaptions: () => {
      if (hasCaptions) setWantCaptions((was) => !was);
    },
    cue,
    muted,
    toggleMute: () => {
      if (element) setSound(element, !element.muted);
    },
    fullScreen,
    toggleFullScreen,
  };
}
