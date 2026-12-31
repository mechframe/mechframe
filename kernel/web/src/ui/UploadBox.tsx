/**
 * Where files are put in, on every admin page that takes them, and how far one
 * on its way has got (decision 0157; `dev plans/contracts/upload-box.md`).
 *
 *     <UploadBox label="Upload photos" kinds="PNG, JPEG or WebP" accept={ACCEPT}
 *                maxBytes={15 * 1024 ** 2} multiple onFiles={send}>
 *       {going ? <UploadBar {...going} doing={`Uploading ${going.name}`} /> : null}
 *     </UploadBox>
 *
 * - A file is **chosen, dropped or pasted**, and on a phone or a tablet, where
 *   the box takes photos, **taken** with its camera there and then.
 * - What it can't take is said by name and left out: another kind of file, one
 *   over `maxBytes`, a folder, a second one where it takes one. The rest go in.
 * - A file dropped beside the box does nothing: a browser would open it in the
 *   page's place, and what was typed there would be gone.
 *
 * It sends nothing. `onFiles` has the files; `sendFile`
 * (`@/kernel/uploads/send`) sends a big one, and goes on by itself when the
 * connection drops: give what it tells to `UploadBar`.
 */
import { useEffect, useId, useRef, useState, type ReactNode, type Ref } from "react";

import { Button, type ButtonProps } from "./Button";
import { fileSize } from "./words";

export type UploadBoxProps = {
  /** What its button says: "Upload photos". */
  label: string;
  /** What it takes, in words: "PNG, JPEG or WebP". Any kind when it isn't said. */
  kinds?: string;
  /** The same for the browser, as an input's `accept`. */
  accept?: string;
  /** The most one file may be. */
  maxBytes?: number;
  multiple?: boolean;
  /** The files it took, in the order they were given; never none. */
  onFiles: (files: File[]) => void;
  /** Nothing goes in now: one is on its way where there's room for one, or there's no room left. */
  disabled?: boolean;
  /** More words after what it takes: "They go in by file name." */
  hint?: ReactNode;
  variant?: ButtonProps["variant"];
  /** Its button, for a page that gives the focus back to it. */
  startRef?: Ref<HTMLButtonElement>;
  /** More buttons beside its own: "From the library". */
  beside?: ReactNode;
  className?: string;
  /** What's under it: the files on their way. */
  children?: ReactNode;
};

const EDITABLE = "input, textarea, select, [contenteditable]";
/** How many files left out are named before the rest are counted. */
const NAMED = 3;

/** Whether an input with this `accept` offers the file. One whose kind the browser can't tell goes in: the server says. */
export function takes(accept: string | undefined, file: { name: string; type: string }): boolean {
  if (!accept) return true;
  const name = file.name.toLowerCase();
  const type = file.type.toLowerCase();
  const asked = accept.split(",").map((each) => each.trim().toLowerCase()).filter(Boolean);
  if (asked.some((each) => each.startsWith(".") && name.endsWith(each))) return true;
  const types = asked.filter((each) => !each.startsWith("."));
  if (!type) return types.length > 0;
  return types.some((each) => each === type || (each.endsWith("/*") && type.startsWith(each.slice(0, -1))));
}

/** The boxes on the page now, so a paste goes to the one it's meant for. */
const boxes = new Set<HTMLElement>();

/** Whether a paste made now is for `box`: the one with the focus in it, else the only one that can be reached. */
function pastedInto(box: HTMLElement): boolean {
  const active = document.activeElement;
  if (box.contains(active)) return true;
  if (active?.matches(EDITABLE)) return false;
  const open = [...document.querySelectorAll<HTMLElement>("dialog[open]")].at(-1) ?? null;
  const reached = [...boxes].filter((each) => each.closest("dialog") === open);
  return reached.length === 1 && reached[0] === box;
}

const holdsFiles = (data: DataTransfer | null) => data?.types.includes("Files") ?? false;

/** Whether the person's main way of pointing is a finger: a phone or a tablet, which has a camera to take one with. */
function byHand(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(hover: none) and (pointer: coarse)").matches;
}

export function UploadBox({ label, kinds, accept, maxBytes, multiple = false, onFiles, disabled = false, hint, variant = "secondary", startRef, beside, className, children }: UploadBoxProps) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const chooser = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [left, setLeft] = useState<string[]>([]);
  const [photo] = useState(byHand);
  const offersPhoto = photo && Boolean(accept?.includes("image/"));

  function take(files: readonly File[], folders: readonly string[] = []) {
    if (disabled) return;
    const out = folders.map((name) => `${name} is a folder. Open it and drop what's in it.`);
    const kept: File[] = [];
    for (const file of files) {
      if (!takes(accept, file)) out.push(`${file.name} isn't ${kinds ?? "a kind of file this takes"}.`);
      else if (maxBytes !== undefined && file.size > maxBytes) out.push(`${file.name} is over ${fileSize(maxBytes)}.`);
      else if (!multiple && kept.length > 0) out.push(`${file.name} was left out: this takes one file.`);
      else kept.push(file);
    }
    setLeft(out.length > NAMED + 1 ? [...out.slice(0, NAMED), `${String(out.length - NAMED)} more were left out.`] : out);
    if (kept.length > 0) onFiles(kept);
  }

  const taken = useRef(take);
  useEffect(() => {
    taken.current = take;
  });

  useEffect(() => {
    const mine = box.current;
    if (!mine) return;
    boxes.add(mine);
    const paste = (event: ClipboardEvent) => {
      const files = [...(event.clipboardData?.files ?? [])];
      if (event.defaultPrevented || files.length === 0 || !pastedInto(mine)) return;
      event.preventDefault();
      taken.current(files);
    };
    // Dropped beside the box, a file would be opened in the page's place.
    const beside = (event: DragEvent) => {
      if (event.defaultPrevented || !holdsFiles(event.dataTransfer)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "none";
    };
    document.addEventListener("paste", paste);
    window.addEventListener("dragover", beside);
    window.addEventListener("drop", beside);
    return () => {
      boxes.delete(mine);
      document.removeEventListener("paste", paste);
      window.removeEventListener("dragover", beside);
      window.removeEventListener("drop", beside);
    };
  }, []);

  const most = maxBytes === undefined ? "" : `up to ${fileSize(maxBytes)}${multiple ? " each" : ""}`;
  const what = [kinds, most].filter(Boolean).join(", ").replace(/^./, (first) => first.toUpperCase());
  const input = {
    type: "file",
    // The buttons are what a person uses; these only hold the browser's chooser and its camera.
    className: "mf-visually-hidden",
    tabIndex: -1,
    "aria-hidden": true,
    accept,
    disabled,
    onChange: (event: { target: HTMLInputElement }) => {
      const files = [...(event.target.files ?? [])];
      event.target.value = ""; // The same file may be chosen again.
      if (files.length > 0) take(files);
    },
  } as const;

  return (
    <div
      ref={box}
      className={["mf-upload", over ? "mf-upload--over" : "", className ?? ""].filter(Boolean).join(" ")}
      onDragOver={(event) => {
        if (!holdsFiles(event.dataTransfer)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = disabled ? "none" : "copy";
        setOver(!disabled);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={(event) => {
        if (!holdsFiles(event.dataTransfer)) return;
        event.preventDefault();
        setOver(false);
        const files: File[] = [];
        const folders: string[] = [];
        for (const item of event.dataTransfer.items) {
          if (item.kind !== "file") continue;
          const entry = item.webkitGetAsEntry();
          const file = item.getAsFile();
          // Not every browser gives a folder as a file: its entry has its name.
          if (entry?.isDirectory) folders.push(entry.name);
          else if (file) files.push(file);
        }
        take(files, folders);
      }}
    >
      <div className="mf-upload-ways">
        <Button ref={startRef} icon="upload" variant={variant} disabled={disabled} aria-describedby={`${id}-hint`} onClick={() => chooser.current?.click()}>
          {label}
        </Button>
        {offersPhoto ? (
          <Button disabled={disabled} onClick={() => camera.current?.click()}>
            Take a photo
          </Button>
        ) : null}
        {beside}
      </div>
      <input {...input} ref={chooser} multiple={multiple} aria-label={label} />
      {offersPhoto ? <input {...input} ref={camera} capture="environment" aria-label={`${label}: take a photo`} /> : null}
      <div>
        <p id={`${id}-hint`} className="mf-upload-hint">
          {what ? `${what}. ` : null}
          {/* A phone has nothing to drop from. */}
          {photo ? null : `Or drop ${multiple ? "them" : "it"} here, or paste ${multiple ? "them" : "it"}. `}
          {hint}
        </p>
        {/* Here from the start, empty: a screen reader says what's put into it. */}
        <div aria-live="assertive" className="mf-upload-left">
          {/* By place: two folders may hold a file of one name. */}
          {left.map((words, at) => (
            <p key={at} className="mf-field-error">
              {words}
            </p>
          ))}
        </div>
      </div>
      {children}
    </div>
  );
}

export type UploadBarProps = {
  /** What it is, for a screen reader: "Uploading harbour.wav". */
  doing: string;
  bytes: number;
  sent: number;
  /** Something dropped, and waits to be sent again (`sendFile`'s `waiting`). */
  waiting?: boolean;
  /** The bucket has it, and the site is making the thing: past cancelling. */
  finishing?: boolean;
  /** More to say than how far it's got: it's given "42% of 118 MB", and answers the whole line. */
  words?: (far: string) => string;
};

/** How far a file has got: its bar, and the words under it. */
export function UploadBar({ doing, bytes, sent, waiting = false, finishing = false, words = String }: UploadBarProps) {
  // Never 100% while there's more to send: that's the finish's to say.
  const percent = bytes ? Math.min(100, Math.floor((sent / bytes) * 100)) : 0;
  return (
    <span className="mf-upload-going">
      <span role="progressbar" aria-label={doing} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} className="mf-upload-bar">
        <span style={{ width: `${String(percent)}%` }} />
      </span>
      <span className="mf-upload-said">
        {/* Here from the start, empty: a screen reader says what's put into it, not one that comes with its words. */}
        <span role="status">{waiting ? "Connection dropped. Trying again." : null}</span>
        {/* Unseen and unheard meanwhile, it keeps its place, so nothing under it moves. */}
        <span aria-hidden={waiting || undefined}>{finishing ? "Finishing…" : words(`${String(percent)}% of ${fileSize(bytes)}`)}</span>
      </span>
    </span>
  );
}
