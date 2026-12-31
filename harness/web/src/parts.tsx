// The parts modules share, on the kit's page (decision 0155 and those after it;
// `kernel/tests/e2e/parts.spec.ts`): each opened and used as a module would,
// over sample things kept here. Nothing on this page asks a server.
import { useState } from "react";

import { Button, DatePicker, ItemPicker, SortList, UploadBar, UploadBox, type FoundItem, type ItemAsk, type ItemPage } from "@/kernel";

import art from "./art.svg";

// --- finding a thing and putting it in ---------------------------------------

const KINDS = [
  { type: "songs", label: "Songs" },
  { type: "products", label: "Products" },
  { type: "posts", label: "Posts" },
  { type: "photos", label: "Photos" },
];

const SHELF: Record<string, FoundItem[]> = {
  songs: ["Harbour lights", "Slow tide", "Night ferry", "Paper boats", "Low water", "Salt road", "The long pier", "Harbour rain"].map((title, at) => ({
    id: `song-${String(at)}`,
    title,
    line: "Ann Example",
    image: at % 3 === 2 ? null : art,
    live: at !== 3,
  })),
  products: [
    { id: "shirt", title: "Harbour T-shirt", line: "$24.00", image: art, live: true },
    { id: "print", title: "Harbour at night, a print with a name long enough to take a second line on a phone", line: "From $40.00", image: art, live: false },
  ],
  posts: [{ id: "post", title: "Recording by the harbour", line: "December 1, 2026", live: true }],
  photos: [],
};

const PAGE = 6;

function find({ type, q, cursor }: ItemAsk): Promise<ItemPage<FoundItem>> {
  const words = (q ?? "").toLowerCase();
  const all = (SHELF[type] ?? []).filter((each) => each.title.toLowerCase().includes(words));
  const from = Number(cursor ?? 0);
  return Promise.resolve({ items: all.slice(from, from + PAGE), next_cursor: from + PAGE < all.length ? String(from + PAGE) : null });
}

function Picking() {
  const [open, setOpen] = useState<"one" | "many" | null>(null);
  const [one, setOne] = useState<string | null>(null);
  const [many, setMany] = useState<readonly string[]>([]);
  const close = () => {
    setOpen(null);
  };
  return (
    <div className="kit-row" data-kit="picking">
      <Button
        onClick={() => {
          setOpen("one");
        }}
      >
        {"Choose what it's about"}
      </Button>
      <Button
        icon="plus"
        onClick={() => {
          setOpen("many");
        }}
      >
        Add to the list
      </Button>
      <p>{`About: ${one ?? "nothing yet"}. In the list: ${many.join(", ") || "nothing yet"}.`}</p>
      {open === "one" ? (
        <ItemPicker
          title="What's it about?"
          kinds={KINDS}
          queryKey={["kit"]}
          find={find}
          onPick={(item) => {
            setOne(item.title);
            close();
          }}
          onClose={close}
        />
      ) : null}
      {open === "many" ? (
        <ItemPicker
          title="Add to the list"
          kinds={KINDS}
          first="songs"
          queryKey={["kit"]}
          find={find}
          verb="Add"
          taken={(item) => many.includes(item.title)}
          full={many.length >= 3 ? "The list holds 3: take one out to add another." : null}
          onPick={(item) => {
            setMany([...many, item.title]);
          }}
          onClose={close}
        />
      ) : null}
    </div>
  );
}

// --- rows put in order by hand (decision 0156) --------------------------------

const TRACKS = ["Harbour lights", "Slow tide", "Night ferry", "Paper boats", "A song with a name long enough to take a second line on a phone", "Salt road"];

function Sorting({ asked = false }: { asked?: boolean }) {
  const [tracks, setTracks] = useState<readonly string[]>(TRACKS);
  return (
    <div data-kit={asked ? "sorting-asked" : "sorting"} style={{ border: "1px solid var(--mf-color-border)", borderRadius: "var(--mf-radius-card)" }}>
      <SortList
        label={asked ? "Channels, in order" : "Tracks, in order"}
        items={tracks}
        idOf={(track) => track}
        nameOf={(track) => track}
        steps={asked ? "asked" : "shown"}
        onMove={(from, to) => {
          const next = [...tracks];
          next.splice(to, 0, ...next.splice(from, 1));
          setTracks(next);
        }}
      >
        {(track, { index, grip, steps }) => (
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", padding: "0.625rem 0.75rem" }}>
            {grip}
            <span style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{`${String(index + 1)}. ${track}`}</span>
            {steps}
          </div>
        )}
      </SortList>
    </div>
  );
}

// --- files put in, and how far they've got (decision 0157) --------------------

const MB = 1024 ** 2;

function Uploading() {
  const [photos, setPhotos] = useState<readonly string[]>([]);
  const [song, setSong] = useState<string | null>(null);
  return (
    <div className="kit-grid" data-kit="uploading">
      <UploadBox
        label="Upload photos"
        kinds="PNG, JPEG or WebP"
        accept="image/png,image/jpeg,image/webp"
        maxBytes={MB}
        multiple
        hint="They go in by file name."
        onFiles={(files) => {
          setPhotos([...photos, ...files.map((file) => file.name)]);
        }}
      >
        <p>{`In: ${photos.join(", ") || "nothing yet"}.`}</p>
      </UploadBox>
      <UploadBox
        label="Upload a song"
        kinds="WAV, FLAC or MP3"
        accept=".wav,.flac,.mp3,audio/*"
        maxBytes={500 * MB}
        onFiles={([file]) => {
          setSong(file?.name ?? null);
        }}
      >
        <p>{song ?? "A song on its way, one whose connection dropped, and one that's in:"}</p>
        <UploadBar doing="Uploading harbour-lights.wav" bytes={118 * MB} sent={49.6 * MB} />
        <UploadBar doing="Uploading slow-tide.wav" bytes={118 * MB} sent={80 * MB} waiting />
        <UploadBar doing="Uploading night-ferry.wav" bytes={118 * MB} sent={118 * MB} finishing />
      </UploadBox>
    </div>
  );
}

// --- a day or a time, picked (decision 0158) ----------------------------------

function Dates() {
  const [goes, setGoes] = useState("");
  const [done, setDone] = useState("");
  return (
    <div className="kit-grid" data-kit="dates">
      <div>
        <DatePicker time ahead label="Goes live at" hint="The page is on the site from then." value={goes} onChange={setGoes} />
        <p>{`Given: ${goes || "nothing"}.`}</p>
      </div>
      <div>
        <DatePicker label="The day it was done" value={done} onChange={setDone} />
        <p>{`Day given: ${done || "none"}.`}</p>
      </div>
    </div>
  );
}

export function SharedParts() {
  return (
    <>
      <h3>Finding a thing and putting it in</h3>
      <Picking />
      <h3>Rows in an order of their own</h3>
      <div className="kit-grid">
        <Sorting />
        <Sorting asked />
      </div>
      <h3>Files put in</h3>
      <Uploading />
      <h3>A day or a time, picked</h3>
      <Dates />
    </>
  );
}
