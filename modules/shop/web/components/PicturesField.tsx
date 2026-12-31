// A product's pictures in its editor (`dev plans/contracts/marketplace.md` §2 B):
// chosen from media's library with its picker, the first one the product's card,
// each moved earlier or later, or taken off. The library keeps the files.
import { useState } from "react";

import { Button } from "@/kernel";
import { ImagePicker, Picture as Shown, type Image } from "@/modules/media/public";

import type { Picture } from "../admin";
import { MAX_PICTURES } from "../editing";

/** media's image as a product's picture holds it. */
export function pictureOf(image: Image): Picture {
  return { id: image.id, url: image.url, srcset: image.srcset, width: image.width, height: image.height, alt: image.alt };
}

function moved(pictures: readonly Picture[], from: number, to: number): Picture[] {
  const next = [...pictures];
  const [taken] = next.splice(from, 1);
  if (taken) next.splice(to, 0, taken);
  return next;
}

export function PicturesField({ pictures, onChange, error }: { pictures: readonly Picture[]; onChange: (pictures: Picture[]) => void; error?: string | undefined }) {
  const [picking, setPicking] = useState(false);
  return (
    <fieldset className="mf-shop-pictures">
      {/* The card's title says it to the eye; the group keeps its name for a screen reader. */}
      <legend className="mf-visually-hidden">Pictures</legend>
      <p className="mf-shop-hint">The first is the product&rsquo;s card in the shop and on Stripe&rsquo;s page.</p>
      {error ? <p className="mf-field-error">{error}</p> : null}
      {pictures.length ? (
        <ol className="mf-shop-picture-list" aria-label="Pictures, in order">
          {pictures.map((picture, at) => {
            const name = picture.alt?.trim() || `Picture ${String(at + 1)}`;
            return (
              <li key={picture.id} className="mf-shop-picture">
                <Shown image={{ ...picture, decorative: true }} sizes="72px" className="mf-shop-picture-image" />
                <span className="mf-shop-words">
                  <span>{name}</span>
                  {picture.alt === null ? <span className="mf-shop-quiet">No alt text yet: write it in Media.</span> : null}
                </span>
                <span className="mf-shop-actions">
                  <Button
                    size="small"
                    disabled={at === 0}
                    aria-label={`Move ${name} earlier`}
                    onClick={() => {
                      onChange(moved(pictures, at, at - 1));
                    }}
                  >
                    Earlier
                  </Button>
                  <Button
                    size="small"
                    disabled={at === pictures.length - 1}
                    aria-label={`Move ${name} later`}
                    onClick={() => {
                      onChange(moved(pictures, at, at + 1));
                    }}
                  >
                    Later
                  </Button>
                  <Button
                    size="small"
                    aria-label={`Remove ${name}`}
                    onClick={() => {
                      onChange(pictures.filter((each) => each.id !== picture.id));
                    }}
                  >
                    Remove
                  </Button>
                </span>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="mf-shop-quiet">No pictures yet.</p>
      )}
      {pictures.length < MAX_PICTURES ? (
        <div>
          <Button
            size="small"
            icon="upload"
            onClick={() => {
              setPicking(true);
            }}
          >
            Add a picture
          </Button>
        </div>
      ) : null}
      {picking ? (
        <ImagePicker
          title="Choose a picture of the product"
          onPick={(image) => {
            setPicking(false);
            if (!pictures.some((each) => each.id === image.id)) onChange([...pictures, pictureOf(image)]);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </fieldset>
  );
}
