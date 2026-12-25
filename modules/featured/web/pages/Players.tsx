// Players, /admin/featured (`dev plans/contracts/featured.md` §2; VM Website
// `AdminPlayers.dc.html`): a tab per player with how many it holds, the strip with
// what's playing now and what's next, the list in order with its dates and pills,
// and one save bar for every player changed: "Save and go live" puts each list on
// the site at once. A save someone else got to first asks theirs or mine. The tab
// is in the address (`?slot=`), as the Dashboard's links name it. A file uploaded
// from the picker (`refs.upload`, 0.2.1) joins its player's list once it's in.
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useSearchParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Dialog,
  EmptyState,
  Icon,
  LoadError,
  SaveBar,
  SaveConflict,
  Tabs,
  UnsavedDialog,
  buttonClass,
  failureWords,
  useSession,
  useSlot,
  useToast,
  useUnsavedGuard,
  type SettingsConflict,
  type UnsavedGuard,
} from "@/kernel";

import {
  LIVE,
  MAX_PLACEMENTS,
  PLACE,
  SLOT,
  SLOTS,
  SLOT_MANAGE,
  YOUTUBE,
  api,
  apiQueryOptions,
  bodyOf,
  changesOf,
  intro,
  labelOf,
  rowOf,
  singular,
  statesOf,
  stripOf,
  titleOf,
  useApiQuery,
  type AdminRef,
  type AdminSlot,
  type FullSlot,
  type Row,
  type TypeLabel,
} from "../api";
import { DatesDialog } from "../components/DatesDialog";
import { PasteLinks, type PastedVideo } from "../components/PasteLinks";
import { Picker } from "../components/Picker";
import { PlacementRow } from "../components/PlacementRow";
import { SlotSettings } from "../components/SlotSettings";
import { useUploads, type Offer, type Uploads } from "../components/uploads";
import "../featured.css";

/** A list being changed: the version it was read at, and its rows. */
type Draft = { version: number; rows: Row[] };
type Conflict = { key: string; theirs: FullSlot; said: SettingsConflict };

let made = 0;
/** A key for a row that isn't saved yet. */
const newKey = () => `new-${String((made += 1))}`;

/** An item picked or uploaded, as a new row of a list. */
function rowFor(type: string, ref: AdminRef, key: string): Row {
  return { id: null, key, item: { type, id: ref.id }, ref, removed: false, link: null, kind: null, starts_at: null, ends_at: null };
}

/** A row a save answered, or what's been read since it was sent: its item made ready meanwhile. */
function readySince(now: readonly Row[], row: Row): Row {
  if (!row.item || !row.ref || row.ref.live) return row;
  const since = now.find((each) => each.item?.type === row.item?.type && each.item?.id === row.item?.id);
  return since?.ref?.live ? { ...row, ref: since.ref } : row;
}

function without(drafts: Record<string, Draft>, key: string): Record<string, Draft> {
  return Object.fromEntries(Object.entries(drafts).filter(([each]) => each !== key));
}

/** The question a move away waits on. One that began with a file is about it until it's answered, though it's up meanwhile. */
function LeaveQuestion({ guard, sending, changed }: { guard: UnsavedGuard; sending: boolean; changed: boolean }) {
  const [aboutFile, setAboutFile] = useState(false);
  const file = guard.asking && (aboutFile || sending);
  if (file !== aboutFile) setAboutFile(file);
  return file ? <StillGoing guard={guard} sending={sending} changed={changed} /> : <UnsavedDialog guard={guard} what="These players" several />;
}

/**
 * Words that may change while the question is open, over the most they come to
 * (`room`, or what they began as), unseen. So neither takes more or fewer lines,
 * in any font or width, and the buttons under them stay put.
 */
function Words({ children, room = children }: { children: string; room?: string }) {
  const [most] = useState(room);
  return (
    <span className="mf-featured-asking" data-room={most}>
      <span>{children}</span>
    </span>
  );
}

/**
 * The question while a file is on its way: leaving stops it. Its two buttons stay
 * where they are until it's answered, and only its words change once it's up: a
 * press meant for Stay must never be a leave (VM Website's UP5).
 */
function StillGoing({ guard, sending, changed }: { guard: UnsavedGuard; sending: boolean; changed: boolean }) {
  const lost = "the changes you haven't saved are lost";
  return (
    <Dialog title={<Words>{sending ? "A file is still going up" : "No file is going up"}</Words>} onClose={guard.stay}>
      <p className="mf-dialog-lead" aria-live="polite">
        {/* The file that lands is a change too, so with nothing else unsaved the words grow (cubic on #300). */}
        <Words room={changed ? `If you leave now, it stops, and ${lost}.` : `If you leave now, ${lost}.`}>
          {sending ? `If you leave now, it stops${changed ? `, and ${lost}` : ""}.` : changed ? `If you leave now, ${lost}.` : "Stay to see how it went."}
        </Words>
      </p>
      <div className="mf-dialog-actions">
        <Button variant="primary" onClick={guard.stay}>
          Stay
        </Button>
        <Button onClick={guard.leave}>Leave anyway</Button>
      </div>
    </Dialog>
  );
}

function problemOf(error: unknown): string {
  if (error instanceof ApiProblem) return Object.values(error.errors).flat().join(" ") || error.detail;
  return error instanceof Error ? failureWords(error) : "That didn't go through. Try again.";
}

/** The row a refusal's field points at: `items.3.link.title` is row 3. */
function rowRefused(error: unknown): number | null {
  if (!(error instanceof ApiProblem)) return null;
  for (const field of Object.keys(error.errors)) {
    const found = /^items\.(\d+)/.exec(field);
    if (found) return Number(found[1]);
  }
  return null;
}

type PanelProps = {
  slot: AdminSlot;
  full: FullSlot;
  rows: Row[];
  types: readonly TypeLabel[];
  mayMake: boolean;
  refused: { error: unknown; row: number | null } | null;
  conflict: Conflict | null;
  saving: boolean;
  onRows: (rows: Row[]) => void;
  onSettings: () => void;
  onResolve: (choice: "theirs" | "mine") => void;
  onCancelConflict: () => void;
  offers: readonly Offer[];
  uploads: Uploads;
};

function SlotPanel({ slot, full, rows, types, mayMake, refused, conflict, saving, onRows: edit, onSettings, onResolve, onCancelConflict, offers, uploads }: PanelProps) {
  // Nothing changes while a save is on its way, so its answer never drops an edit made meanwhile (Codex on #157).
  const onRows = (next: Row[]) => {
    if (!saving) edit(next);
  };
  const [picking, setPicking] = useState<string | null>(null);
  const [pasting, setPasting] = useState(false);
  const [dating, setDating] = useState<number | null>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  const states = statesOf(rows);
  const strip = stripOf(full);
  const onTypes = types.filter((each) => slot.accepts.includes(each.type));
  const room = MAX_PLACEMENTS - rows.length;
  const taken = new Set(rows.flatMap((row) => (row.item ? [`${row.item.type}:${row.item.id}`] : [])));

  const move = (from: number, to: number) => {
    if (to < 0 || to >= rows.length || from === to) return;
    const next = [...rows];
    const [moved] = next.splice(from, 1);
    if (moved) next.splice(to, 0, moved);
    onRows(next);
  };
  const change = (at: number, patch: Partial<Row>) => {
    onRows(rows.map((row, index) => (index === at ? { ...row, ...patch } : row)));
  };
  const addRef = (type: string, ref: AdminRef) => {
    if (rows.length >= MAX_PLACEMENTS) return;
    onRows([...rows, rowFor(type, ref, newKey())]);
  };
  const addVideos = (videos: PastedVideo[]) => {
    onRows([
      ...rows,
      ...videos.slice(0, room).map((video) => ({
        id: null,
        key: newKey(),
        item: null,
        ref: null,
        removed: false,
        link: { url: video.url, video_id: video.video_id, title: video.title, kind: video.kind },
        kind: null,
        starts_at: null,
        ends_at: null,
      })),
    ]);
    setPasting(false);
  };
  const dated = dating === null ? undefined : rows[dating];

  return (
    <div className="mf-featured-panel">
      <div className="mf-featured-strip">
        <span className="mf-featured-dot" aria-hidden="true" />
        <span>
          <b>Now playing:</b> {strip.now}
        </span>
        <span className="mf-featured-next">{strip.next}</span>
      </div>
      {conflict ? (
        <SaveConflict
          conflict={conflict.said}
          labels={{ list: `The ${slot.label}'s list` }}
          saving={saving}
          onResolve={(choices) => {
            onResolve(choices.list === "theirs" ? "theirs" : "mine");
          }}
          onCancel={onCancelConflict}
        />
      ) : null}
      {refused ? (
        <p className="mf-featured-error" role="alert">
          {refused.row !== null && rows[refused.row] ? `${titleOf(rows[refused.row] as Row)}: ` : ""}
          {problemOf(refused.error)}
        </p>
      ) : null}
      <Card>
        <div className="mf-featured-head">
          <div className="mf-featured-about">
            {slot.shows_on ? (
              <p className="mf-featured-shows">
                <Icon name="home" />
                <span>Shows on {slot.shows_on}.</span>
              </p>
            ) : null}
            <p className="mf-featured-intro">{intro(slot, types)}</p>
          </div>
          <span className="mf-featured-adds">
            {onTypes.map((each) => (
              <Button
                key={each.type}
                icon="plus"
                disabled={saving || room <= 0}
                onClick={() => {
                  setPicking(each.type);
                }}
              >
                Add {singular(each.label)}
              </Button>
            ))}
            {slot.accepts.includes(YOUTUBE) ? (
              <Button
                icon="plus"
                disabled={saving || room <= 0}
                onClick={() => {
                  setPasting(true);
                }}
              >
                Paste links
              </Button>
            ) : null}
            {mayMake ? (
              <Button icon="settings" aria-label={`${slot.label} settings`} onClick={onSettings} />
            ) : null}
          </span>
        </div>
        {rows.length === 0 ? (
          <p className="mf-featured-empty">Nothing in the {slot.label} yet: it's empty on the site.</p>
        ) : (
          <ol className="mf-featured-list" aria-label={`The ${slot.label}, in order`}>
            {rows.map((row, at) => (
              <PlacementRow
                key={row.key}
                row={row}
                state={states[at] ?? "live"}
                index={at}
                count={rows.length}
                kinds={slot.kinds}
                typeLabel={row.item ? labelOf(types, row.item.type) : ""}
                onMove={(to) => {
                  move(dragging ?? at, dragging === null ? to : at);
                }}
                onRemove={() => {
                  onRows(rows.filter((_, index) => index !== at));
                }}
                onDates={() => {
                  setDating(at);
                }}
                onKind={(kind) => {
                  change(at, row.link ? { link: { ...row.link, kind } } : { kind });
                }}
                dragging={dragging}
                onDragging={setDragging}
                disabled={saving}
              />
            ))}
          </ol>
        )}
        {room <= 0 ? <p className="mf-featured-hint">A player holds {String(MAX_PLACEMENTS)} at most.</p> : null}
      </Card>
      {picking ? (
        <Picker
          slotKey={slot.key}
          types={onTypes}
          first={picking}
          taken={taken}
          onAdd={addRef}
          onClose={() => {
            setPicking(null);
            uploads.prune(slot.key);
          }}
          offers={offers}
          uploads={uploads.all.filter((each) => each.slotKey === slot.key)}
          room={room}
          onFiles={(offer, files) => {
            uploads.start(slot.key, offer, files);
          }}
          onCancelUpload={uploads.cancel}
        />
      ) : null}
      {pasting ? (
        <PasteLinks
          kinds={slot.kinds}
          room={room}
          onAdd={addVideos}
          onClose={() => {
            setPasting(false);
          }}
        />
      ) : null}
      {dated && dating !== null ? (
        <DatesDialog
          title={titleOf(dated)}
          starts={dated.starts_at}
          ends={dated.ends_at}
          onSave={(starts, ends) => {
            change(dating, { starts_at: starts, ends_at: ends });
            setDating(null);
          }}
          onClose={() => {
            setDating(null);
          }}
        />
      ) : null}
    </div>
  );
}

export default function Players() {
  const session = useSession();
  const mayMake = session.status === "signed-in" && session.can(SLOT_MANAGE);
  const queryClient = useQueryClient();
  const toast = useToast();
  const listed = useApiQuery("get", SLOTS);
  const slots = listed.data?.items ?? [];
  // The site's code names its players (decision 0082): they come with the site, so none is made here.
  const types = listed.data?.types ?? [];
  const fulls = useQueries({ queries: slots.map((slot) => apiQueryOptions("get", SLOT, { params: { path: { key: slot.key } } })) });
  const [params, setParams] = useSearchParams();
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [refused, setRefused] = useState<{ key: string; error: unknown; row: number | null } | null>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<AdminSlot | "new" | null>(null);
  const busy = useRef(false);
  // An upload's offer shows to whoever may both make the thing (its entry's permission,
  // which useSlot checks) and change a player.
  const entries = useSlot("refs.upload");
  const offers = session.status === "signed-in" && session.can(PLACE) ? entries : [];

  const slotKeyOf = (key: string) => ["get", SLOT, { params: { path: { key } } }] as const;
  /** A thing made from a file joins its player's list, whatever's there now. */
  const place = (key: string, type: string, ref: AdminRef) => {
    const rowKey = newKey();
    setDrafts((now) => {
      const full = queryClient.getQueryData<FullSlot>(slotKeyOf(key));
      const draft = now[key];
      const rows = draft?.rows ?? (full?.items ?? []).map(rowOf);
      if (rows.length >= MAX_PLACEMENTS || rows.some((row) => row.item?.type === type && row.item.id === ref.id)) return now;
      return { ...now, [key]: { version: draft?.version ?? full?.version ?? 1, rows: [...rows, rowFor(type, ref, rowKey)] } };
    });
  };
  /** A thing made is ready: its row reads it again, saved or not. */
  const readAgain = (key: string, type: string, ref: AdminRef) => {
    setDrafts((now) => {
      const draft = now[key];
      if (!draft) return now;
      const rows = draft.rows.map((row) => (row.item?.type === type && row.item.id === ref.id ? { ...row, ref, removed: false } : row));
      return { ...now, [key]: { ...draft, rows } };
    });
    void queryClient.invalidateQueries({ queryKey: slotKeyOf(key) });
    void queryClient.invalidateQueries({ queryKey: ["get", SLOTS] });
    void queryClient.invalidateQueries({ queryKey: ["get", LIVE] });
  };
  const uploads = useUploads({ onMade: place, onReady: readAgain });

  const fullOf = (key: string): FullSlot | undefined => fulls[slots.findIndex((slot) => slot.key === key)]?.data;
  const savedRows = (key: string): Row[] => (fullOf(key)?.items ?? []).map(rowOf);
  const rowsOf = (key: string): Row[] => drafts[key]?.rows ?? savedRows(key);
  const changed = slots.flatMap((slot) => {
    const draft = drafts[slot.key];
    if (!draft) return [];
    const words = changesOf(savedRows(slot.key), draft.rows);
    return words.length ? [{ slot, draft, words }] : [];
  });
  const count = changed.reduce((sum, each) => sum + each.words.length, 0);
  const what = changed.map((each) => (changed.length > 1 ? `${each.slot.label}: ${each.words.join(", ")}` : each.words.join(", "))).join("; ");
  const selected = params.get("slot") ?? slots[0]?.key ?? "";

  const drop = (key: string) => {
    setDrafts((now) => without(now, key));
  };
  const setRows = (key: string, rows: Row[]) => {
    setRefused(null);
    // A list back as it's saved is no draft: a later read of the slot shows through again (cubic on #157).
    if (changesOf(savedRows(key), rows).length === 0) {
      drop(key);
      return;
    }
    const version = drafts[key]?.version ?? fullOf(key)?.version ?? 1;
    setDrafts((now) => ({ ...now, [key]: { version, rows } }));
  };
  /** The tab in the address; none (the first) once its player is removed. */
  const select = (key: string | null) => {
    setParams(
      (now) => {
        const next = new URLSearchParams(now);
        if (key) next.set("slot", key);
        else next.delete("slot");
        return next;
      },
      { replace: true },
    );
  };

  /** Each changed list in turn; true once all are saved. */
  async function saveAll(only: { key: string; draft: Draft }[] = changed.map((each) => ({ key: each.slot.key, draft: each.draft }))): Promise<boolean> {
    if (busy.current) return false;
    busy.current = true;
    setSaving(true);
    setRefused(null);
    try {
      for (const { key, draft } of only) {
        try {
          const { data } = await api.PUT("/api/featured/admin/slots/{key}/placements", {
            params: { path: { key } },
            body: { version: draft.version, items: bodyOf(draft.rows) },
          });
          if (data) queryClient.setQueryData(["get", SLOT, { params: { path: { key } } }], data);
          // The draft this save sent goes. Only an upload changes a list while it saves:
          // what it added goes on the saved list, at its version, to be saved next.
          setDrafts((now) => {
            const current = now[key];
            if (!current || !data) return now;
            const added = current.rows.filter((row) => !draft.rows.some((sent) => sent.key === row.key));
            if (!added.length) return without(now, key);
            const saved = data.items.map((item) => readySince(current.rows, rowOf(item)));
            return { ...now, [key]: { version: data.version, rows: [...saved, ...added] } };
          });
          if (conflict?.key === key) setConflict(null);
          // The answer may be older than a read made meanwhile, or hold an item that's ready since.
          void queryClient.invalidateQueries({ queryKey: slotKeyOf(key) });
          void queryClient.invalidateQueries({ queryKey: ["get", SLOTS] });
          void queryClient.invalidateQueries({ queryKey: ["get", LIVE] });
        } catch (error) {
          select(key);
          const theirs = error instanceof ApiProblem && error.code === "featured.changed" ? (error.extra.slot as FullSlot | undefined) : undefined;
          if (theirs) {
            setConflict({
              key,
              theirs,
              said: {
                detail: error instanceof ApiProblem ? error.detail : "",
                version: theirs.version,
                conflicts: [{ field: "list", yours: draft.rows.map(titleOf), theirs: theirs.items.map((each) => titleOf(rowOf(each))) }],
                at: null,
              },
            });
          } else {
            setRefused({ key, error, row: rowRefused(error) });
          }
          return false;
        }
      }
      toast({ tone: "success", text: only.length === 1 ? "Saved. It's live on the site." : "Saved. They're live on the site." });
      return true;
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  function resolve(choice: "theirs" | "mine") {
    if (!conflict) return;
    const { key, theirs } = conflict;
    queryClient.setQueryData(["get", SLOT, { params: { path: { key } } }], theirs);
    setConflict(null);
    if (choice === "theirs") {
      drop(key);
      return;
    }
    // Mine, at their version: a placement they removed is added again as new.
    const there = new Set(theirs.items.map((each) => each.id));
    const rows = rowsOf(key).map((row) => (row.id && !there.has(row.id) ? { ...row, id: null } : row));
    const draft = { version: theirs.version, rows };
    setDrafts((now) => ({ ...now, [key]: draft }));
    void saveAll([{ key, draft }]);
  }

  const guard = useUnsavedGuard(count > 0 || uploads.sending, async () => ((await saveAll()) ? null : ""));

  const lead = "Choose what plays in the homepage's players, in what order, and when.";
  const actions = (
    <>
      <a className={buttonClass({})} href="/" target="_blank" rel="noreferrer">
        Open homepage <Icon name="external" />
      </a>
      {/* Only once the list answers: while it loads, the site may yet name its players. */}
      {mayMake && listed.data?.site_names === false ? (
        <Button
          icon="plus"
          onClick={() => {
            setSettings("new");
          }}
        >
          New player
        </Button>
      ) : null}
    </>
  );

  let body;
  if (listed.error) body = <LoadError what="The players" error={listed.error} onRetry={() => void listed.refetch()} />;
  else if (!listed.data) body = null;
  else if (slots.length === 0)
    body = (
      <EmptyState
        title="No players yet"
        action={
          mayMake ? (
            <Button
              variant="primary"
              icon="plus"
              onClick={() => {
                setSettings("new");
              }}
            >
              Make the first player
            </Button>
          ) : undefined
        }
      >
        {mayMake ? "A player is one of the homepage's lists, such as the Spotlight's tracks. Its key is what the site's code reads." : "An admin makes the homepage's players. Ask one to, and they'll show here."}
      </EmptyState>
    );
  else
    body = (
      <Tabs
        label="Players"
        selected={selected}
        onSelect={select}
        tabs={slots.map((slot, at) => {
          const full = fulls[at];
          const rows = rowsOf(slot.key);
          return {
            id: slot.key,
            label: (
              <>
                {slot.label} <span className="mf-featured-count">{full?.data ? rows.length : ""}</span>
              </>
            ),
            panel: full?.error ? (
              <LoadError what={`The ${slot.label}`} error={full.error} onRetry={() => void full.refetch()} />
            ) : full?.data ? (
              <SlotPanel
                slot={slot}
                full={full.data}
                rows={rows}
                types={types}
                mayMake={mayMake}
                refused={refused?.key === slot.key ? refused : null}
                conflict={conflict?.key === slot.key ? conflict : null}
                saving={saving}
                onRows={(next) => {
                  setRows(slot.key, next);
                }}
                onSettings={() => {
                  setSettings(slot);
                }}
                onResolve={resolve}
                onCancelConflict={() => {
                  setConflict(null);
                }}
                offers={offers}
                uploads={uploads}
              />
            ) : null,
          };
        })}
      />
    );

  return (
    <AdminPage page="Players" title="Players" lead={lead} actions={actions}>
      {body}
      <SaveBar
        changes={count}
        what={what}
        saving={saving}
        saveLabel="Save and go live"
        onSave={() => void saveAll()}
        onDiscard={() => {
          setDrafts({});
          setRefused(null);
          setConflict(null);
        }}
      />
      <LeaveQuestion guard={guard} sending={uploads.sending} changed={count > 0} />
      {settings ? (
        <SlotSettings
          slot={settings === "new" ? null : settings}
          types={types}
          first={slots.length === 0}
          onDone={(key) => {
            // No key back is a player removed: its draft goes, and the address names none (cubic on #157).
            if (!key && settings !== "new") drop(settings.key);
            setSettings(null);
            select(key);
          }}
          onClose={() => {
            setSettings(null);
          }}
        />
      ) : null}
    </AdminPage>
  );
}

