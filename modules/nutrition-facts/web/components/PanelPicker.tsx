// What "Add a panel" opens (`dev plans/contracts/nutrition-facts.md` §2): the
// site's things a panel may be for, drafts too, in the kit's `ItemPicker`
// (decision 0155). One that has a panel already opens it.
import { ItemPicker, LinkButton, type ItemAsk } from "@/kernel";

import { ABOUT, api, editorPath, type PanelChoice, type PanelType } from "../api";

export type PanelPickerProps = {
  /** The types a panel may be for: at least one. */
  types: readonly PanelType[];
  busy: boolean;
  onPick: (thing: PanelChoice) => void;
  onClose: () => void;
};

async function find({ type, q, cursor }: ItemAsk) {
  const { data } = await api.GET(ABOUT, { params: { query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the list.");
  return data;
}

export function PanelPicker({ types, busy, onPick, onClose }: PanelPickerProps) {
  return (
    <ItemPicker
      title="What's the panel for?"
      kinds={types}
      queryKey={["get", ABOUT]}
      find={find}
      busy={busy}
      instead={(thing) =>
        thing.panel ? (
          <LinkButton size="small" to={editorPath(thing.panel)} aria-label={`Open ${thing.title}'s panel`}>
            Open its panel
          </LinkButton>
        ) : null
      }
      onPick={onPick}
      onClose={onClose}
    />
  );
}
