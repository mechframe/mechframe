// A beat's files in its editor: the tagged preview anyone can play, and the three
// a license may come with, private. Each goes up by itself and is kept at once,
// with no Save: its row shows how far it's got, and goes on while other admin
// pages are used in this tab (`../uploads`).
import { useEffect, useRef } from "react";

import { Button, Card, failureWords, useToast, when } from "@/kernel";

import { FILES, sizeOf, type Beat, type BeatFormat } from "../admin";
import { upload, useUploads, type Upload } from "../uploads";

function Progress({ going }: { going: Upload }) {
  const percent = going.bytes ? Math.min(100, Math.round((going.sent / going.bytes) * 100)) : 0;
  return (
    <>
      <span role="progressbar" aria-label={`Uploading ${going.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} className="mf-licensing-progress">
        <span style={{ width: `${String(percent)}%` }} />
      </span>
      <span className="mf-licensing-hint">
        {/* Here from the start, empty: a screen reader says what's put into it, not one that comes with its words. */}
        <span role="status">{going.waiting ? "Connection dropped. Trying again." : null}</span>
        {going.waiting ? null : (
          <span>
            {going.name}: {going.finishing ? "finishing…" : `${String(percent)}% of ${sizeOf(going.bytes)}`}
          </span>
        )}
      </span>
    </>
  );
}

function FileRow({ beat, kind, going, onKept }: { beat: Beat; kind: (typeof FILES)[number]; going: Upload | undefined; onKept: (beat: Beat) => void }) {
  const toast = useToast();
  const picker = useRef<HTMLInputElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const kept = beat.files.find((each) => each.format === kind.format);
  const busy = going !== undefined;
  // The keyboard's place, as Add and Cancel take turns in one spot: the one that went had it, so the next has it.
  const mine = useRef(false);
  useEffect(() => {
    if (mine.current && document.activeElement === document.body) button.current?.focus({ preventScroll: true });
  }, [busy]);
  const held = {
    onFocus: () => {
      mine.current = true;
    },
    onBlur: () => {
      mine.current = false;
    },
  };

  async function send(format: BeatFormat, file: File) {
    try {
      const now = await upload(beat.id, format, file);
      if (!now) return;
      onKept(now);
      toast({ tone: "success", text: `${file.name} is ${beat.title}'s ${kind.name} now.` });
    } catch (error) {
      toast({ tone: "danger", text: `${file.name} wasn't kept. ${error instanceof Error ? failureWords(error) : "Try again."}` });
    }
  }

  return (
    <li className="mf-licensing-file">
      <span className="mf-licensing-words">
        <span className="mf-licensing-strong">{kind.name}</span>
        {kept ? (
          <span className="mf-licensing-quiet">
            <span className="mf-licensing-filename">{kept.filename}</span>, {sizeOf(kept.bytes)}, added {when(kept.added_at)}
          </span>
        ) : (
          <span className="mf-licensing-quiet">{kind.hint}</span>
        )}
      </span>
      {going ? (
        <Button key="cancel" {...held} ref={button} size="small" disabled={going.finishing} aria-label={`Cancel ${going.name}`} onClick={going.cancel}>
          Cancel
        </Button>
      ) : (
        <Button
          key="add"
          {...held}
          ref={button}
          size="small"
          icon="upload"
          aria-label={`${kept ? "Replace" : "Add"} the ${kind.name}`}
          onClick={() => {
            picker.current?.click();
          }}
        >
          {kept ? "Replace" : "Add"}
        </Button>
      )}
      <input
        ref={picker}
        type="file"
        hidden
        accept={kind.accept}
        aria-label={`${kind.name} file`}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = ""; // the same file can be picked again after a failure
          if (file) void send(kind.format, file);
        }}
      />
      {going ? <Progress going={going} /> : null}
    </li>
  );
}

export function FilesCard({ beat, onKept }: { beat: Beat | null; onKept: (beat: Beat) => void }) {
  const going = useUploads(beat?.id ?? null);
  return (
    <Card title="Files" level={2} description="Each is kept as soon as it's up. Replacing one changes what earlier buyers download too.">
      {beat ? (
        <ul className="mf-licensing-files">
          {FILES.map((kind) => (
            <FileRow key={kind.format} beat={beat} kind={kind} going={going.find((each) => each.format === kind.format)} onKept={onKept} />
          ))}
        </ul>
      ) : (
        <p className="mf-licensing-hint">Save the beat first, then add its files.</p>
      )}
    </Card>
  );
}
