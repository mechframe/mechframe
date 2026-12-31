// What "Say which one it is" opens (`dev plans/contracts/swap-picker.md` §2):
// the site's things a choice may be, such as dishes' versions, drafts too, in
// the kit's `ItemPicker` (decision 0155). Each one's own allergen line is read
// here, before it's chosen.
import { ItemPicker, type ItemAsk } from "@/kernel";

import { ABOUT, api, type SwapThing, type SwapThingType } from "../api";

export type ThingPickerProps = {
  /** What it's for: "Oat base". */
  of: string;
  /** The types a choice may be: at least one. */
  types: readonly SwapThingType[];
  onPick: (thing: SwapThing) => void;
  onClose: () => void;
};

async function find({ type, q, cursor }: ItemAsk) {
  const { data } = await api.GET(ABOUT, { params: { query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the list.");
  return data;
}

export function ThingPicker({ of, types, onPick, onClose }: ThingPickerProps) {
  return <ItemPicker title={`What is ${of}?`} kinds={types} queryKey={["get", ABOUT]} find={find} note={(thing) => (thing.caution ? `Its own allergen line: ${thing.caution}` : null)} onPick={onPick} onClose={onClose} />;
}
