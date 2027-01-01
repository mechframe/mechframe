// The picker (`dev plans/contracts/featured.md` §8, 7): what "Add track" opens. The
// kit's `ItemPicker` (decision 0155) over every type the player takes, drafts too
// (they go live with their own page). Where a module offers to make a thing from a
// file XX
import { ItemPicker, type ItemAsk } from "@/kernel";

import { api, singular, SLOT, type AdminRef, type TypeLabel } from "../api";
import { Cover, UploadOffer, UploadRow } from "./UploadRows";
import type { Offer, Upload } from "./uploads";

export type PickerProps = {
  slotKey: string;
  /** The types this player takes whose modules are on, by label. */
  types: readonly TypeLabel[];
  /** The type its button named. */
  first: string;
  /** What's in the list already, by `type:id`. */
  taken: ReadonlySet<string>;
  onAdd: (type: string, ref: AdminRef) => void;
  onClose: () => void;
  /** The offers to make a thing from a file that this person may use, of any type: the ones of `first`'s are drawn. */
  offers: readonly Offer[];
  /** This player's uploads, going up or in. */
  uploads: readonly Upload[];
  /** How many more the list holds. */
  room: number;
  onFiles: (offer: Offer, files: File[]) => void;
  onCancelUpload: (n: number) => void;
};

export function Picker({ slotKey, types, first, taken, onAdd, onClose, offers, uploads, room, onFiles, onCancelUpload }: PickerProps) {
  const label = types.find((each) => each.type === first)?.label ?? first;
  // A thing with a row of its own up top isn't listed twice.
  const shown = new Set(uploads.map((each) => (each.ref ? `${each.type}:${each.ref.id}` : "")));
  return (
    <ItemPicker
      title={`Add ${singular(label)}`}
      kinds={types}
      first={first}
      queryKey={["get", `${SLOT}/pick`, slotKey]}
      find={async ({ type, q, cursor }: ItemAsk) => {
        const { data } = await api.GET("/api/featured/admin/slots/{key}/pick", {
          params: { path: { key: slotKey }, query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } },
        });
        if (!data) throw new Error("The site answered without the list.");
        return data;
      }}
      verb="Add"
      taken={(ref, type) => taken.has(`${type}:${ref.id}`)}
      leaveOut={(ref, type) => shown.has(`${type}:${ref.id}`)}
      full={room <= 0 ? "The player holds all it can: take one out to add another." : null}
      notLive="Not on the site yet: it shows once it's live"
      picture={(ref, type) => <Cover type={type} image={ref.image} />}
      onPick={(ref, type) => {
        onAdd(type, ref);
      }}
      onClose={onClose}
    >
      {/* "Add track" offers a track's alone, whichever kinds are looked through: a video has its own button. */}
      {offers
        .filter((offer) => offer.type === first)
        .map((offer) => (
          <UploadOffer
            key={offer.key}
            offer={offer}
            disabled={room <= 0}
            onFiles={(files) => {
              onFiles(offer, files);
            }}
          />
        ))}
      {/* "Added" alone read as done (the owner's upload test). At the top, as a long list puts the foot out of view (VM Website's UP9). */}
      <p className="mf-featured-hint">What you add isn't in the site's player until you press Done, then Save and go live.</p>
      {uploads.length ? (
        <ul className="mf-featured-choices" aria-label="From your files">
          {uploads.map((upload) => (
            <UploadRow
              key={upload.n}
              upload={upload}
              added={upload.ref !== null && taken.has(`${upload.type}:${upload.ref.id}`)}
              full={room <= 0}
              onAdd={(ref) => {
                onAdd(upload.type, ref);
              }}
              onCancel={() => {
                onCancelUpload(upload.n);
              }}
            />
          ))}
        </ul>
      ) : null}
    </ItemPicker>
  );
}
