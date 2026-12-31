// Choosing another module's thing for a product (hook 11's pick, `dev plans/contracts/marketplace.md`
// §2 B): About takes a thing of any type a module gives (the release behind
// "Listen first", the painting in portfolio); a variant's Delivers takes one of a
// module that acts on a paid order (downloads' files). Drafts too. The kit's
// `ItemPicker` draws it (decision 0155).
import { ItemPicker, type ItemAsk } from "@/kernel";

import { PICK, thingOf, type Thing, type ThingType } from "../admin";
import { api } from "../api";

export type ThingPickerProps = {
  title: string;
  types: readonly ThingType[];
  /** What's chosen already, by `type:id`. */
  taken: ReadonlySet<string>;
  onPick: (thing: Thing) => void;
  onClose: () => void;
};

async function find({ type, q, cursor }: ItemAsk) {
  const { data } = await api.GET(PICK, { params: { query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the list.");
  return data;
}

export function ThingPicker({ title, types, taken, onPick, onClose }: ThingPickerProps) {
  return (
    <ItemPicker
      title={title}
      kinds={types}
      queryKey={["get", PICK]}
      find={find}
      taken={(each) => taken.has(`${each.type}:${each.id}`)}
      onPick={(each) => {
        onPick(thingOf(each));
      }}
      onClose={onClose}
    />
  );
}
