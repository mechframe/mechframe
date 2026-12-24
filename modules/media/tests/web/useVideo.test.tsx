/**
 * media 0.2.1's player, `useVideo` (`dev plans/contracts/video-and-players.md`
 * §2 E and §7): the controls, the cue (its tags removed), the captions, full
 * screen and the turns through `onPlay`. jsdom plays nothing, so the `<video>`
 * and its captions track are stand-ins: the page's events are fired by hand,
 * as a browser fires them, and the element's reads are what the test sets.
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect, useLayoutEffect, useRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicVideo } from "../../web/api";
import { useVideo as useVideoFromFile, type VideoControls } from "../../web/components/useVideo";
import { useVideo } from "../../web/public";

const VIDEO: PublicVideo = {
  id: "11111111-1111-4111-8111-111111111111",
  title: "Live at the Paradise",
  src: "https://bucket.example/media/videos/1/a.mp4",
  type: "video/mp4",
  poster: { url: "https://bucket.example/media/videos/1/frame-1-1280.webp", srcset: "", width: 1280, height: 720 },
  captions: "https://bucket.example/media/videos/1/a.vtt",
  duration_ms: 192_000,
  width: 1920,
  height: 1080,
  youtube_id: null,
};

const OTHER: PublicVideo = {
  ...VIDEO,
  id: "22222222-2222-4222-8222-222222222222",
  title: "Second night",
  src: "https://bucket.example/media/videos/2/b.mp4",
  captions: null,
  poster: null,
  duration_ms: 60_000,
};

let latest: VideoControls;

function Probe({ video, onPlay, again }: { video: PublicVideo | null; onPlay?: (() => void) | undefined; again?: boolean }) {
  const controls = useVideo(video, { onPlay });
  useEffect(() => {
    latest = controls;
  });
  const { stageRef, videoRef, props, seekProps, volumeProps } = controls;
  return (
    <div ref={stageRef} data-testid="stage">
      <video key={again ? "again" : "first"} data-testid="video" ref={videoRef} {...props} />
      <div data-testid="seek" {...seekProps} />
      <div data-testid="volume" {...volumeProps} />
    </div>
  );
}

/** A site that gives no stage: its full screen holds the video alone. */
function Bare({ video }: { video: PublicVideo | null }) {
  const controls = useVideo(video);
  useEffect(() => {
    latest = controls;
  });
  const { videoRef, props } = controls;
  return <video data-testid="video" ref={videoRef} {...props} />;
}

const element = () => screen.getByTestId<HTMLVideoElement>("video");
const stage = () => screen.getByTestId("stage");

/** A press on Play: play() answers in a later tick, as a browser's does. */
async function press() {
  await act(async () => {
    latest.toggle();
    await Promise.resolve();
  });
}

/** What a playing element reports: jsdom gives it none of these. */
function media(video: HTMLVideoElement, length = NaN) {
  let time = 0;
  let muted = false;
  let duration = length;
  Object.defineProperty(video, "currentTime", {
    configurable: true,
    get: () => time,
    set: (value: number) => {
      time = value;
    },
  });
  Object.defineProperty(video, "duration", { configurable: true, get: () => duration });
  Object.defineProperty(video, "muted", {
    configurable: true,
    get: () => muted,
    set: (value: boolean) => {
      muted = value;
      video.dispatchEvent(new Event("volumechange"));
    },
  });
  return {
    time: () => time,
    at(seconds: number) {
      time = seconds;
      fireEvent(video, new Event("timeupdate"));
    },
    lasts(seconds: number) {
      duration = seconds;
      fireEvent(video, new Event("durationchange"));
    },
  };
}

type Cue = { text: string };
type Captions = EventTarget & { mode: string; activeCues: Cue[] | null };

/** The captions `<track>`'s TextTrack: jsdom has no `track` on a `<track>`. */
function captionsTrack(): Captions {
  const track = Object.assign(new EventTarget(), { mode: "disabled", activeCues: null as Cue[] | null });
  Object.defineProperty(HTMLTrackElement.prototype, "track", { configurable: true, get: () => track });
  return track;
}

function say(track: Captions, ...cues: string[]) {
  track.activeCues = cues.map((text) => ({ text }));
  act(() => {
    track.dispatchEvent(new Event("cuechange"));
  });
}

const fire = (name: string) => {
  fireEvent(element(), new Event(name));
};

const documentExtras: string[] = [];
function onDocument(name: string, value: unknown) {
  Object.defineProperty(document, name, { configurable: true, value, writable: true });
  documentExtras.push(name);
}

let play: ReturnType<typeof vi.fn>;
let pause: ReturnType<typeof vi.fn>;
let load: ReturnType<typeof vi.fn>;

beforeEach(() => {
  play = vi.fn().mockResolvedValue(undefined);
  pause = vi.fn();
  load = vi.fn();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(play as () => Promise<void>);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(pause as () => void);
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(load as () => void);
});

afterEach(() => {
  Reflect.deleteProperty(HTMLTrackElement.prototype, "track");
  for (const name of documentExtras.splice(0)) Reflect.deleteProperty(document, name);
});

describe("the player's props", () => {
  it("is exported from media's public.ts", () => {
    expect(useVideo).toBe(useVideoFromFile);
  });

  it("gives the <video> its file, poster and a hidden captions track", () => {
    render(<Probe video={VIDEO} />);
    const video = element();
    expect(video).toHaveAttribute("src", VIDEO.src);
    expect(video).toHaveAttribute("poster", VIDEO.poster?.url);
    expect(video).toHaveAttribute("preload", "metadata");
    expect(video).toHaveAttribute("crossorigin", "anonymous");
    expect(video.playsInline).toBe(true);
    // The site draws the controls and the cue: the browser's own are off.
    expect(video).not.toHaveAttribute("controls");
    expect(video).not.toHaveAttribute("autoplay");
    const track = video.querySelector("track");
    expect(track).toHaveAttribute("kind", "captions");
    expect(track).toHaveAttribute("src", VIDEO.captions);
    expect(track).not.toHaveAttribute("default");
  });

  it("has no poster and no track for a video without them", () => {
    render(<Probe video={OTHER} />);
    expect(element()).not.toHaveAttribute("poster");
    expect(element().querySelector("track")).toBeNull();
  });

  it("has no file for no video, and its controls do nothing", async () => {
    render(<Probe video={null} />);
    expect(element()).not.toHaveAttribute("src");
    expect(latest.state).toBe("idle");
    expect(latest.duration_ms).toBeNull();
    await press();
    expect(play).not.toHaveBeenCalled();
    expect(latest.state).toBe("idle");
    // Nothing was playing: nothing to stop or let go of.
    expect(pause).not.toHaveBeenCalled();
    expect(load).not.toHaveBeenCalled();
  });

  it("stops a video taken away while the element stays, and ignores what the element says after", async () => {
    const onPlay = vi.fn();
    const { rerender } = render(<Probe video={VIDEO} onPlay={onPlay} />);
    const clock = media(element(), 192);
    await press();
    fire("playing");
    clock.at(40);
    expect(latest.state).toBe("playing");
    expect(onPlay).toHaveBeenCalledTimes(1);

    rerender(<Probe video={null} onPlay={onPlay} />);
    // Removing src doesn't stop the loaded file: the hook pauses it and lets it go.
    expect(pause).toHaveBeenCalledTimes(1);
    expect(load).toHaveBeenCalledTimes(1);
    expect(latest.state).toBe("idle");
    expect(latest.position_ms).toBe(0);

    // The element's last events, from the file let go of, change nothing.
    clock.at(41);
    fire("playing");
    fire("timeupdate");
    fire("durationchange");
    expect(latest.state).toBe("idle");
    expect(latest.position_ms).toBe(0);
    expect(latest.duration_ms).toBeNull();
    expect(onPlay).toHaveBeenCalledTimes(1);

    // And the next video plays as a first one: its events count again.
    rerender(<Probe video={OTHER} onPlay={onPlay} />);
    fire("playing");
    expect(latest.state).toBe("playing");
    expect(onPlay).toHaveBeenCalledTimes(2);
    // Going from one video to another never stops the element: the new src loads over the old.
    expect(load).toHaveBeenCalledTimes(1);
  });
});

describe("the controls", () => {
  it("plays: loading at the press, playing when the page says so", async () => {
    render(<Probe video={VIDEO} />);
    expect(latest.state).toBe("idle");
    await press();
    expect(play).toHaveBeenCalledTimes(1);
    expect(latest.state).toBe("loading");
    fire("playing");
    expect(latest.state).toBe("playing");
  });

  it("pauses while it plays or loads, and plays again from a pause", async () => {
    render(<Probe video={VIDEO} />);
    await press();
    // Pressed again while still loading: cancels the start.
    await press();
    expect(pause).toHaveBeenCalledTimes(1);
    fire("pause");
    expect(latest.state).toBe("paused");
    await press();
    expect(play).toHaveBeenCalledTimes(2);
    fire("playing");
    await press();
    expect(pause).toHaveBeenCalledTimes(2);
    fire("pause");
    expect(latest.state).toBe("paused");
  });

  it("loads again while the file stalls, and ends where the page says it ends", async () => {
    render(<Probe video={VIDEO} />);
    await press();
    fire("playing");
    fire("waiting");
    expect(latest.state).toBe("loading");
    fire("playing");
    expect(latest.state).toBe("playing");
    // A browser fires pause, then ended.
    fire("pause");
    fire("ended");
    expect(latest.state).toBe("ended");
    // From the end, a press plays it again.
    await press();
    expect(play).toHaveBeenCalledTimes(2);
    expect(latest.state).toBe("loading");
  });

  it("fails when the file does, and tries the file again at the next press", async () => {
    render(<Probe video={VIDEO} />);
    await press();
    fire("error");
    expect(latest.state).toBe("failed");
    await press();
    expect(load).toHaveBeenCalledTimes(1);
    expect(play).toHaveBeenCalledTimes(2);
    expect(latest.state).toBe("loading");
  });

  it("is paused, not failed, when the browser won't start it without a press", async () => {
    play.mockRejectedValueOnce(new DOMException("blocked", "NotAllowedError"));
    render(<Probe video={VIDEO} />);
    await press();
    expect(latest.state).toBe("paused");
  });

  it("fails when play() itself fails, and ignores a start cut short by a pause", async () => {
    play.mockRejectedValueOnce(new DOMException("nothing to play", "NotSupportedError"));
    render(<Probe video={VIDEO} />);
    await press();
    expect(latest.state).toBe("failed");
    play.mockRejectedValueOnce(new DOMException("interrupted", "AbortError"));
    await press();
    // The pause that cut it short says what the state is.
    expect(latest.state).toBe("loading");
    fire("pause");
    expect(latest.state).toBe("paused");
  });

  it("doesn't buffer a video that was paused: only one that plays loads again", async () => {
    render(<Probe video={VIDEO} />);
    await press();
    fire("playing");
    fire("pause");
    fire("waiting");
    expect(latest.state).toBe("paused");
  });

  it("ignores a failed start that comes after another video was chosen", async () => {
    let refuse: (problem: unknown) => void = () => undefined;
    play.mockReturnValueOnce(
      new Promise((_resolve, reject) => {
        refuse = reject as (problem: unknown) => void;
      }),
    );
    const { rerender } = render(<Probe video={VIDEO} />);
    await press();
    rerender(<Probe video={OTHER} />);
    await act(async () => {
      refuse(new DOMException("nothing to play", "NotSupportedError"));
      await Promise.resolve();
    });
    expect(latest.state).toBe("idle");
  });

  it("goes back to idle for another video, and keeps nothing of the last one's time", async () => {
    const { rerender } = render(<Probe video={VIDEO} />);
    const clock = media(element(), 192);
    await press();
    fire("playing");
    clock.at(40);
    expect(latest.position_ms).toBe(40_000);
    rerender(<Probe video={OTHER} />);
    expect(latest.state).toBe("idle");
    expect(latest.position_ms).toBe(0);
    expect(latest.duration_ms).toBe(60_000);
  });
});

describe("the position and the seek bar", () => {
  it("follows the page's clock, and its length once the file tells it", () => {
    render(<Probe video={VIDEO} />);
    const clock = media(element());
    expect(latest.duration_ms).toBe(192_000);
    clock.lasts(190.5);
    expect(latest.duration_ms).toBe(190_500);
    clock.at(12.25);
    expect(latest.position_ms).toBe(12_250);
    // A stream's Infinity, or NaN before the file is read, is not a length.
    clock.lasts(Infinity);
    expect(latest.duration_ms).toBe(192_000);
  });

  it("seeks within the video", () => {
    render(<Probe video={VIDEO} />);
    const clock = media(element(), 192);
    act(() => {
      latest.seek(30_000);
    });
    expect(clock.time()).toBe(30);
    expect(latest.position_ms).toBe(30_000);
    act(() => {
      latest.seek(-5);
    });
    expect(clock.time()).toBe(0);
    act(() => {
      latest.seek(999_999);
    });
    expect(clock.time()).toBe(192);
    expect(latest.position_ms).toBe(192_000);
  });

  it("draws audio-player's slider: its words and its keys", () => {
    render(<Probe video={VIDEO} />);
    const clock = media(element(), 192);
    clock.at(65);
    const seek = screen.getByTestId("seek");
    expect(seek).toHaveAttribute("role", "slider");
    expect(seek).toHaveAttribute("tabindex", "0");
    expect(seek).toHaveAttribute("aria-label", "Seek");
    expect(seek).toHaveAttribute("aria-valuemin", "0");
    expect(seek).toHaveAttribute("aria-valuemax", "192");
    expect(seek).toHaveAttribute("aria-valuenow", "65");
    expect(seek).toHaveAttribute("aria-valuetext", "1:05 of 3:12");

    fireEvent.keyDown(seek, { key: "ArrowRight" });
    expect(clock.time()).toBe(70);
    fireEvent.keyDown(seek, { key: "ArrowUp" });
    expect(clock.time()).toBe(75);
    fireEvent.keyDown(seek, { key: "ArrowLeft" });
    expect(clock.time()).toBe(70);
    fireEvent.keyDown(seek, { key: "ArrowDown" });
    expect(clock.time()).toBe(65);
    fireEvent.keyDown(seek, { key: "End" });
    expect(clock.time()).toBe(192);
    fireEvent.keyDown(seek, { key: "Home" });
    expect(clock.time()).toBe(0);
    // Another key is the page's.
    expect(fireEvent.keyDown(seek, { key: "a" })).toBe(true);
    expect(clock.time()).toBe(0);
  });
});

describe("the captions", () => {
  it("says a video has them only when it does", () => {
    const { rerender } = render(<Probe video={VIDEO} />);
    expect(latest.captions).toBe(true);
    rerender(<Probe video={OTHER} />);
    expect(latest.captions).toBe(false);
  });

  it("keeps the track off until asked, then reads its cue with the tags removed", () => {
    const track = captionsTrack();
    render(<Probe video={VIDEO} />);
    expect(latest.captionsOn).toBe(false);
    expect(latest.cue).toBeNull();
    expect(track.mode).toBe("disabled");

    act(() => {
      latest.toggleCaptions();
    });
    expect(latest.captionsOn).toBe(true);
    // Hidden loads the cues and fires cuechange, and the browser draws none.
    expect(track.mode).toBe("hidden");

    say(track, "<c.yellow>Hello</c> <i>there</i>");
    expect(latest.cue).toBe("Hello there");
    say(track, "<v Ann>Hi <00:00:02.000>again</v>");
    expect(latest.cue).toBe("Hi again");
    say(track, "Tom &amp; Jerry &lt;3&nbsp;&lrm;");
    expect(latest.cue).toBe("Tom & Jerry <3");
    // Decoded once: a typed "&amp;lt;" is the five characters &lt;, not a "<".
    say(track, "&amp;lt;b&amp;gt;");
    expect(latest.cue).toBe("&lt;b&gt;");
    say(track, "First line\nSecond line");
    expect(latest.cue).toBe("First line\nSecond line");
    say(track, "Voice one", "Voice two");
    expect(latest.cue).toBe("Voice one\nVoice two");
    // A cue of nothing but tags shows nothing.
    say(track, "<c></c>");
    expect(latest.cue).toBeNull();
    say(track);
    expect(latest.cue).toBeNull();
  });

  it("reads a cue already showing when they are switched on, and drops it when switched off", () => {
    const track = captionsTrack();
    render(<Probe video={VIDEO} />);
    track.activeCues = [{ text: "Already <b>here</b>" }];
    act(() => {
      latest.toggleCaptions();
    });
    expect(latest.cue).toBe("Already here");
    act(() => {
      latest.toggleCaptions();
    });
    expect(latest.captionsOn).toBe(false);
    expect(latest.cue).toBeNull();
    expect(track.mode).toBe("disabled");
  });

  it("shows no cue while they are off, whatever the track says", () => {
    const track = captionsTrack();
    render(<Probe video={VIDEO} />);
    say(track, "Spoken");
    expect(latest.cue).toBeNull();
  });

  it("turns on for a video that has none as nothing, and carries the choice to the next video that has", () => {
    captionsTrack();
    const { rerender } = render(<Probe video={OTHER} />);
    act(() => {
      latest.toggleCaptions();
    });
    expect(latest.captionsOn).toBe(false);
    rerender(<Probe video={VIDEO} />);
    expect(latest.captionsOn).toBe(false);
    act(() => {
      latest.toggleCaptions();
    });
    expect(latest.captionsOn).toBe(true);
    rerender(<Probe video={OTHER} />);
    expect(latest.captionsOn).toBe(false);
    rerender(<Probe video={VIDEO} />);
    expect(latest.captionsOn).toBe(true);
  });

  it("shows no cue of the last video for one without captions", () => {
    const track = captionsTrack();
    const { rerender } = render(<Probe video={VIDEO} />);
    act(() => {
      latest.toggleCaptions();
    });
    say(track, "From the first");
    expect(latest.cue).toBe("From the first");
    rerender(<Probe video={OTHER} />);
    expect(latest.cue).toBeNull();
  });
});

describe("the sound", () => {
  it("mutes and unmutes the element, and follows it when the browser changes it", () => {
    render(<Probe video={VIDEO} />);
    media(element());
    expect(latest.muted).toBe(false);
    act(() => {
      latest.toggleMute();
    });
    expect(element().muted).toBe(true);
    expect(latest.muted).toBe(true);
    act(() => {
      latest.toggleMute();
    });
    expect(element().muted).toBe(false);
    expect(latest.muted).toBe(false);
    // The page's own volume control, or the phone's switch.
    act(() => {
      element().muted = true;
    });
    expect(latest.muted).toBe(true);
  });

  it("sets how loud it is, within silence and full, and follows the page when it changes it", () => {
    render(<Probe video={VIDEO} />);
    expect(latest.volume).toBe(1);
    act(() => {
      latest.setVolume(0.4);
    });
    expect(element().volume).toBeCloseTo(0.4);
    expect(latest.volume).toBeCloseTo(0.4);
    act(() => {
      latest.setVolume(7);
    });
    expect(latest.volume).toBe(1);
    act(() => {
      latest.setVolume(NaN);
    });
    expect(latest.volume).toBe(1);
    act(() => {
      element().volume = 0.25;
      fire("volumechange");
    });
    expect(latest.volume).toBeCloseTo(0.25);
  });

  it("is at nothing while it's muted, and Unmute brings back how loud it was", () => {
    render(<Probe video={VIDEO} />);
    act(() => {
      latest.setVolume(0.6);
    });
    act(() => {
      latest.toggleMute();
      fire("volumechange");
    });
    expect([latest.muted, latest.volume]).toEqual([true, 0]);
    act(() => {
      latest.toggleMute();
      fire("volumechange");
    });
    expect(latest.muted).toBe(false);
    expect(latest.volume).toBeCloseTo(0.6);
  });

  it("is muted by a slider taken to nothing, and unmuted by one raised", () => {
    render(<Probe video={VIDEO} />);
    act(() => {
      latest.setVolume(0);
    });
    expect([element().muted, latest.muted, latest.volume]).toEqual([true, true, 0]);
    act(() => {
      latest.setVolume(0.3);
    });
    expect([element().muted, latest.muted]).toEqual([false, false]);
    expect(latest.volume).toBeCloseTo(0.3);
  });

  it("can be heard after Unmute, even when a slider passed its quietest step on the way to nothing", () => {
    render(<Probe video={VIDEO} />);
    for (const level of [0.5, 0.01, 0]) {
      act(() => {
        latest.setVolume(level);
      });
    }
    act(() => {
      latest.toggleMute();
    });
    expect(latest.muted).toBe(false);
    expect(latest.volume).toBeCloseTo(0.1);
  });

  it("draws a slider: its words and its keys", () => {
    render(<Probe video={VIDEO} />);
    const slider = screen.getByRole("slider", { name: "Volume" });
    act(() => {
      latest.setVolume(0.5);
    });
    expect(slider).toHaveAttribute("aria-valuemin", "0");
    expect(slider).toHaveAttribute("aria-valuemax", "100");
    expect(slider).toHaveAttribute("aria-valuenow", "50");
    expect(slider).toHaveAttribute("aria-valuetext", "50%");
    const now = () => slider.getAttribute("aria-valuenow");
    const after = (key: string) => {
      const kept = fireEvent.keyDown(slider, { key });
      return [now(), kept];
    };
    expect(after("ArrowRight")).toEqual(["55", false]);
    expect(after("ArrowUp")).toEqual(["60", false]);
    expect(after("ArrowLeft")).toEqual(["55", false]);
    expect(after("ArrowDown")).toEqual(["50", false]);
    expect(after("End")).toEqual(["100", false]);
    expect(after("Home")).toEqual(["0", false]);
    expect(latest.muted).toBe(true);
    // Another key is the page's own.
    expect(after("Tab")).toEqual(["0", true]);
  });

  it("keeps how loud it was, and whether it was muted, for the next <video> the site draws", () => {
    const { rerender } = render(<Probe key="kept" video={VIDEO} />);
    const first = element();
    act(() => {
      latest.setVolume(0.3);
    });
    rerender(<Probe key="kept" video={OTHER} again />);
    expect(element()).not.toBe(first);
    expect(element().volume).toBeCloseTo(0.3);
    expect(latest.volume).toBeCloseTo(0.3);
    act(() => {
      latest.toggleMute();
    });
    rerender(<Probe key="kept" video={VIDEO} />);
    expect(element().muted).toBe(true);
    expect([latest.muted, latest.volume]).toEqual([true, 0]);
  });

  it("goes by the sound as it is now when one handler changes it twice (CodeRabbit on #295)", () => {
    render(<Probe video={VIDEO} />);
    act(() => {
      latest.setVolume(0.3);
      latest.setVolume(0);
    });
    act(() => {
      latest.toggleMute();
    });
    expect(latest.volume).toBeCloseTo(0.3);
    act(() => {
      latest.toggleMute();
      latest.toggleMute();
    });
    expect([element().muted, latest.muted]).toEqual([false, false]);
    const slider = screen.getByRole("slider", { name: "Volume" });
    act(() => {
      latest.setVolume(0.5);
      for (const key of ["ArrowUp", "ArrowUp"]) slider.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    });
    expect(latest.volume).toBeCloseTo(0.6);
  });

  it("gives the next <video> what the page just did to the last one, its event not come yet (CodeRabbit on #295)", () => {
    const { rerender } = render(<Probe key="kept" video={VIDEO} />);
    act(() => {
      latest.setVolume(0.3);
    });
    element().volume = 0.1;
    rerender(<Probe key="kept" video={OTHER} again />);
    expect(element().volume).toBeCloseTo(0.1);
    expect(latest.volume).toBeCloseTo(0.1);
    element().muted = true;
    rerender(<Probe key="kept" video={VIDEO} />);
    expect([element().muted, latest.muted]).toEqual([true, true]);
  });

  it("leaves the next <video> as the site drew it while nobody has changed the sound", () => {
    function Quiet({ next }: { next?: boolean }) {
      const { videoRef, props, muted } = useVideo(VIDEO);
      return (
        <>
          <video key={next ? "next" : "first"} data-testid="video" ref={videoRef} muted={!next} {...props} />
          <p>{muted ? "Muted" : "Heard"}</p>
        </>
      );
    }
    const { rerender } = render(<Quiet />);
    expect(screen.getByText("Muted")).toBeInTheDocument();
    // A browser says so of the `muted` it was drawn with too, once the page is listening
    // (seen in Chromium; CodeRabbit on #297). jsdom doesn't.
    fire("volumechange");
    expect(screen.getByText("Muted")).toBeInTheDocument();
    rerender(<Quiet next />);
    expect(element().muted).toBe(false);
    expect(screen.getByText("Heard")).toBeInTheDocument();
  });

  it("takes nothing from a <video> already swapped for the next, however late its word comes", () => {
    function Quiet({ next }: { next?: boolean }) {
      const { videoRef, props, muted } = useVideo(VIDEO);
      // The moment between the swap and the hook's listeners leaving the last one (cubic on #297).
      const last = useRef<HTMLElement | null>(null);
      useLayoutEffect(() => {
        last.current?.dispatchEvent(new Event("volumechange"));
        last.current = element();
      }, [next]);
      return (
        <>
          <video key={next ? "next" : "first"} data-testid="video" ref={videoRef} muted={!next} {...props} />
          <p>{muted ? "Muted" : "Heard"}</p>
        </>
      );
    }
    const { rerender } = render(<Quiet />);
    expect(screen.getByText("Muted")).toBeInTheDocument();
    rerender(<Quiet next />);
    expect(element().muted).toBe(false);
    expect(screen.getByText("Heard")).toBeInTheDocument();
  });

  it("gives the next <video> the viewer's own mute, though it's how the first one began", () => {
    function Quiet({ next }: { next?: boolean }) {
      const { videoRef, props, muted, toggleMute } = useVideo(VIDEO);
      return (
        <>
          <video key={next ? "next" : "first"} data-testid="video" ref={videoRef} muted={!next} {...props} />
          <button onClick={toggleMute}>{muted ? "Unmute" : "Mute"}</button>
        </>
      );
    }
    const { rerender } = render(<Quiet />);
    for (const name of ["Unmute", "Mute"]) {
      fireEvent.click(screen.getByRole("button", { name }));
      fire("volumechange");
    }
    rerender(<Quiet next />);
    expect(element().muted).toBe(true);
    expect(screen.getByRole("button", { name: "Unmute" })).toBeInTheDocument();
  });

  it("says when the page can set it, and when it can't, as on an iPhone", async () => {
    const own = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, "volume");
    const { unmount } = render(<Probe video={VIDEO} />);
    await waitFor(() => {
      expect(latest.canSetVolume).toBe(true);
    });
    unmount();
    // An iPhone takes what was set, then puts it back at full in a later task.
    let read = 1;
    Object.defineProperty(HTMLMediaElement.prototype, "volume", {
      configurable: true,
      get: () => read,
      set: (value: number) => {
        read = value;
        setTimeout(() => {
          read = 1;
        }, 5);
      },
    });
    try {
      render(<Probe video={VIDEO} />);
      await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 120));
      });
      expect(latest.canSetVolume).toBe(false);
    } finally {
      if (own) Object.defineProperty(HTMLMediaElement.prototype, "volume", own);
    }
  });
});

describe("full screen", () => {
  it("takes the stage full screen, follows the page, and leaves", () => {
    const request = vi.fn().mockResolvedValue(undefined);
    const exit = vi.fn().mockResolvedValue(undefined);
    render(<Probe video={VIDEO} />);
    Object.assign(stage(), { requestFullscreen: request });
    onDocument("exitFullscreen", exit);
    onDocument("fullscreenElement", null);

    expect(latest.fullScreen).toBe(false);
    act(() => {
      latest.toggleFullScreen();
    });
    expect(request).toHaveBeenCalledTimes(1);
    expect(exit).not.toHaveBeenCalled();

    onDocument("fullscreenElement", stage());
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(latest.fullScreen).toBe(true);
    act(() => {
      latest.toggleFullScreen();
    });
    expect(exit).toHaveBeenCalledTimes(1);

    // The Escape key, which the page doesn't see: only the event.
    onDocument("fullscreenElement", null);
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(latest.fullScreen).toBe(false);
  });

  it("is not full screen when something else is", () => {
    render(<Probe video={VIDEO} />);
    onDocument("fullscreenElement", document.body);
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(latest.fullScreen).toBe(false);
  });

  it("takes the video itself when the stage can't, as an iPhone does", () => {
    const enter = vi.fn();
    const leave = vi.fn();
    render(<Probe video={VIDEO} />);
    Object.assign(element(), { webkitEnterFullscreen: enter, webkitExitFullscreen: leave });
    act(() => {
      latest.toggleFullScreen();
    });
    expect(enter).toHaveBeenCalledTimes(1);
    fire("webkitbeginfullscreen");
    expect(latest.fullScreen).toBe(true);
    act(() => {
      latest.toggleFullScreen();
    });
    expect(leave).toHaveBeenCalledTimes(1);
    fire("webkitendfullscreen");
    expect(latest.fullScreen).toBe(false);
  });

  it("lets the browser draw the captions where the video is full screen alone, and the site where its stage is", () => {
    const track = captionsTrack();
    const { unmount } = render(<Probe video={VIDEO} />);
    Object.assign(stage(), { requestFullscreen: vi.fn().mockResolvedValue(undefined) });
    onDocument("exitFullscreen", vi.fn());
    act(() => {
      latest.toggleCaptions();
    });
    expect(track.mode).toBe("hidden");
    // The stage is full screen, with the site's own cue drawn in it: the browser draws none.
    onDocument("fullscreenElement", stage());
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(latest.fullScreen).toBe(true);
    expect(track.mode).toBe("hidden");
    // An iPhone takes the video from inside the stage: the site's cue isn't there to be seen.
    onDocument("fullscreenElement", null);
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    fire("webkitbeginfullscreen");
    expect(track.mode).toBe("showing");
    fire("webkitendfullscreen");
    expect(track.mode).toBe("hidden");
    // Off stays off, wherever the video is.
    fire("webkitbeginfullscreen");
    act(() => {
      latest.toggleCaptions();
    });
    expect(track.mode).toBe("disabled");
    unmount();

    // A site that gives no stage: full screen is the video's own.
    track.mode = "disabled";
    render(<Bare video={VIDEO} />);
    Object.assign(element(), { requestFullscreen: vi.fn().mockResolvedValue(undefined) });
    act(() => {
      latest.toggleCaptions();
    });
    expect(track.mode).toBe("hidden");
    onDocument("fullscreenElement", element());
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(latest.fullScreen).toBe(true);
    expect(track.mode).toBe("showing");
    onDocument("fullscreenElement", null);
    act(() => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(track.mode).toBe("hidden");
  });

  it("does nothing where there is no full screen at all", () => {
    render(<Probe video={VIDEO} />);
    act(() => {
      latest.toggleFullScreen();
    });
    expect(latest.fullScreen).toBe(false);
  });
});

describe("taking turns", () => {
  it("calls onPlay at each start, and not when it plays on after stalling", async () => {
    const onPlay = vi.fn();
    render(<Probe video={VIDEO} onPlay={onPlay} />);
    await press();
    expect(onPlay).not.toHaveBeenCalled();
    fire("playing");
    expect(onPlay).toHaveBeenCalledTimes(1);
    // Buffering, then going on: the same start.
    fire("waiting");
    fire("playing");
    expect(onPlay).toHaveBeenCalledTimes(1);
    // A pause and a play is another.
    fire("pause");
    fire("playing");
    expect(onPlay).toHaveBeenCalledTimes(2);
    // The end and a replay is another.
    fire("pause");
    fire("ended");
    fire("playing");
    expect(onPlay).toHaveBeenCalledTimes(3);
    // A failure, then a try again.
    fire("error");
    fire("playing");
    expect(onPlay).toHaveBeenCalledTimes(4);
  });

  it("calls the onPlay it was last given", () => {
    const first = vi.fn();
    const second = vi.fn();
    const { rerender } = render(<Probe video={VIDEO} onPlay={first} />);
    rerender(<Probe video={VIDEO} onPlay={second} />);
    fire("playing");
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("plays without an onPlay", () => {
    render(<Probe video={VIDEO} />);
    fire("playing");
    expect(latest.state).toBe("playing");
  });

  it("is paused by whoever took the turn, through a pause that outlives renders", async () => {
    // What audio-player's useExclusive does: the other player's start calls the pause it was given.
    const { rerender } = render(<Probe video={VIDEO} />);
    const claim = latest.pause;
    await press();
    fire("playing");
    rerender(<Probe video={VIDEO} />);
    rerender(<Probe video={VIDEO} onPlay={() => undefined} />);
    claim();
    expect(pause).toHaveBeenCalledTimes(1);
    fire("pause");
    expect(latest.state).toBe("paused");
  });

  it("lets go of the page's events when it unmounts", () => {
    const onPlay = vi.fn();
    const { unmount } = render(<Probe video={VIDEO} onPlay={onPlay} />);
    const video = element();
    unmount();
    video.dispatchEvent(new Event("playing"));
    expect(onPlay).not.toHaveBeenCalled();
  });
});
