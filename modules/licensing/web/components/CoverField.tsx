// A beat's cover, chosen from media's library; the library keeps the file.
import { useState } from "react";

import { Button } from "@/kernel";
import { ImagePicker, Picture } from "@/modules/media/public";

import type { Cover } from "../editing";

export function CoverField({ cover, onChange, error }: { cover: Cover | null; onChange: (cover: Cover | null) => void; error?: string | undefined }) {
  const [picking, setPicking] = useState(false);
  return (
    <div className="mf-licensing-stack">
      {cover?.picture ? (
        <Picture image={{ ...cover.picture, decorative: true }} sizes="280px" className="mf-licensing-cover" />
      ) : (
        <p className="mf-licensing-hint">{cover ? "Its picture can't be shown right now." : "No cover yet."}</p>
      )}
      {cover?.picture && cover.picture.alt === null ? <p className="mf-licensing-quiet">No alt text yet: write it in Media.</p> : null}
      {error ? <p className="mf-field-error">{error}</p> : null}
      <div className="mf-licensing-actions">
        <Button
          size="small"
          icon="upload"
          onClick={() => {
            setPicking(true);
          }}
        >
          {cover ? "Change the cover" : "Choose a cover"}
        </Button>
        {cover ? (
          <Button
            size="small"
            onClick={() => {
              onChange(null);
            }}
          >
            Remove the cover
          </Button>
        ) : null}
      </div>
      {picking ? (
        <ImagePicker
          title="Choose the beat's cover"
          onPick={(image) => {
            setPicking(false);
            onChange({ id: image.id, picture: { url: image.url, srcset: image.srcset, width: image.width, height: image.height, alt: image.alt } });
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </div>
  );
}
