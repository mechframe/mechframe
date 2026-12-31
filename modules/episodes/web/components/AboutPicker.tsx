// What "Choose what it's about" opens (`dev plans/contracts/episodes.md` §2): the
// site's things of every type an episode may be about, drafts too, in the kit's
// `ItemPicker` (decision 0155).
import { ItemPicker, type ItemAsk } from "@/kernel";

import { ABOUT, api, type AboutThing, type AboutType } from "../api";

export type AboutPickerProps = {
  /** The types an episode may be about: at least one. */
  types: readonly AboutType[];
  onPick: (thing: AboutThing) => void;
  onClose: () => void;
};

async function find({ type, q, cursor }: ItemAsk) {
  const { data } = await api.GET(ABOUT, { params: { query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the list.");
  return data;
}

export function AboutPicker({ types, onPick, onClose }: AboutPickerProps) {
  return <ItemPicker title="What's it about?" kinds={types} queryKey={["get", ABOUT]} find={find} notLive="Not on the site yet: the link shows once it's live" onPick={onPick} onClose={onClose} />;
}
