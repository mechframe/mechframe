// The parts modules share, on the kit's page (decision 0155 and those after it;
// `kernel/tests/e2e/parts.spec.ts`): each opened and used as a module would,
// over sample things kept here. Nothing on this page asks a server.
import { useState } from "react";

import { Button, ItemPicker, type FoundItem, type ItemAsk, type ItemPage } from "@/kernel";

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

export function SharedParts() {
  return (
    <>
      <h3>Finding a thing and putting it in</h3>
      <Picking />
    </>
  );
}
