// The picker's upload parts (VM Website `AdminPlayers.dc.html`, "Add track",
// "Uploading track", "Add video" and "Uploading"): an entry's button and its hint
// at the picker's top, and a row per file above the list, going up with its
// percent and Cancel, then the thing made, "Added" once it's in the player's list.
import { useRef } from "react";

import { Button } from "@/kernel";

import { MAX_PLACEMENTS, sizeOf, wide, type AdminRef } from "../api";
import type { Offer, Upload } from "./uploads";

/** "Upload a track", then what it takes and where it goes. */
export function UploadOffer({ offer, disabled, onFiles }: { offer: Offer; disabled: boolean; onFiles: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="mf-featured-offer">
      <Button icon="upload" disabled={disabled} onClick={() => input.current?.click()}>
        {offer.label}
      </Button>
      <span className="mf-featured-hint">{offer.hint}</span>
      <input
        ref={input}
        type="file"
        className="mf-visually-hidden"
        // The button above is the one a person uses; this only holds the chooser.
        tabIndex={-1}
        aria-hidden="true"
        aria-label={offer.multiple ? `${offer.label}: choose files` : `${offer.label}: choose a file`}
        accept={offer.accept}
        multiple={offer.multiple}
        disabled={disabled}
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = ""; // The same file may be chosen again.
          if (files.length) onFiles(offer.multiple ? files : files.slice(0, 1));
        }}
      />
    </div>
  );
}

/** A thing's picture in a list: its image, or a blank at its shape. */
export function Cover({ type, image }: { type: string; image: string | null }) {
  const shape = wide(type) ? "mf-featured-cover mf-featured-cover--wide" : "mf-featured-cover";
  return image ? (
    <img className={shape} src={image} alt="" width={wide(type) ? 78 : 44} height={44} loading="lazy" />
  ) : (
    <span className={`${shape} mf-featured-cover--none`} aria-hidden="true" />
  );
}

type RowProps = {
  upload: Upload;
  /** It's in the player's list now. */
  added: boolean;
  /** The list holds all it can. */
  full: boolean;
  onAdd: (ref: AdminRef) => void;
  onCancel: () => void;
};

export function UploadRow({ upload, added, full, onAdd, onCancel }: RowProps) {
  const { ref, readiness, stage } = upload;
  const dropped = stage === "sending" && upload.waiting;
  const title = stage === "made" && ref ? ref.title : upload.fileName;
  const sent = upload.fileSize ? Math.min(100, Math.floor((upload.sent / upload.fileSize) * 100)) : 0;
  let percent: number | null = null;
  let words: string;
  if (stage === "sending") {
    percent = sent;
    words = `${String(sent)}% of ${sizeOf(upload.fileSize)}. It's added to the list and to ${upload.into} when it's in.`;
  } else if (stage === "refused") {
    words = upload.words;
  } else {
    if (readiness && !readiness.failed) percent = readiness.percent;
    words = readiness ? readiness.words : ref?.line || `It's in ${upload.into}.`;
    if (!added && full) words += ` The player holds ${String(MAX_PLACEMENTS)} at most, so it isn't in the list.`;
  }
  const failed = stage === "refused" || Boolean(readiness?.failed);
  return (
    <li className="mf-featured-choice">
      <Cover type={upload.type} image={ref?.image ?? null} />
      <span className="mf-featured-words mf-featured-going">
        <span className="mf-featured-title">{title}</span>
        {percent === null ? null : (
          <span
            className="mf-featured-progress"
            role="progressbar"
            aria-label={stage === "sending" ? `Uploading ${title}` : `Getting ${title} ready`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
          >
            <span style={{ width: `${String(percent)}%` }} />
          </span>
        )}
        {stage === "sending" ? (
          <span className="mf-featured-held">
            {/* Here from the start, empty: a screen reader says what's put into it, not one that comes with its words. */}
            <span className="mf-featured-hint" role="status">
              {dropped ? "Connection dropped. Trying again." : null}
            </span>
            {/* Unseen and unheard meanwhile, it keeps its place: the row keeps its height, and Cancel stays put. */}
            <span className="mf-featured-hint" aria-hidden={dropped || undefined}>
              {words}
            </span>
          </span>
        ) : (
          <span className={failed ? "mf-featured-error" : "mf-featured-hint"} role={failed ? "alert" : undefined}>
            {words}
          </span>
        )}
      </span>
      {stage === "sending" ? (
        // Once every byte is in, the site is making the thing and nothing can stop it.
        <Button size="small" aria-label={`Cancel the upload of ${title}`} disabled={sent >= 100} onClick={onCancel}>
          Cancel
        </Button>
      ) : stage === "refused" || !ref ? (
        <Button size="small" aria-label={`Dismiss ${title}`} onClick={onCancel}>
          Dismiss
        </Button>
      ) : (
        <Button
          size="small"
          icon={added ? "check" : "plus"}
          aria-label={added ? `Added: ${title} is in the list` : `Add ${title}`}
          disabled={added || full}
          onClick={() => {
            onAdd(ref);
          }}
        >
          {added ? "Added" : "Add"}
        </Button>
      )}
    </li>
  );
}
