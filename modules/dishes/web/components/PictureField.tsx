// A picture's place in the editor, a dish's or a part's (`dev plans/contracts/dishes.md`
// §2): one of the site's own renders, where its code names any, or a photo from
// the media library with a second frame, its blink, of exactly the same size. A
// render brings its own blink, so only a photo offers one.
import { useState } from "react";

import { Button, Dialog } from "@/kernel";
import { ImagePicker, type Image } from "@/modules/media/public";

import type { DishPicture, RenderChoice } from "../api";
import type { Chosen } from "../editing";
import { DishImage } from "./DishImage";

export type PictureFieldProps = {
  /** What it's a picture of, for its buttons' names: "the dish", "Rye crust". */
  of: string;
  picture: Chosen | null;
  renders: readonly RenderChoice[];
  onChange: (picture: Chosen | null) => void;
  error?: string | undefined;
  size?: "small" | "large";
};

type Frame = NonNullable<DishPicture["blink"]>;

function frameOf(image: Image): Frame {
  return { url: image.url, srcset: image.srcset, width: image.width, height: image.height };
}

/** A photo from the library as the form holds it, with no second frame yet. */
export function photo(image: Image): Chosen {
  return {
    choice: { render: null, image_id: image.id, blink_image_id: null },
    shown: { kind: "photo", id: image.id, ...frameOf(image), alt: image.alt ?? "", decorative: image.decorative, blink: null },
  };
}

/** Why `image` can't be the second frame of `picture`, if it can't: every pixel has to land on its own. */
export function blinkProblem(picture: DishPicture, image: { width: number; height: number }): string | null {
  if (picture.width === image.width && picture.height === image.height) return null;
  return `The blink picture has to be exactly the same size, ${String(picture.width)} by ${String(picture.height)}. That one is ${String(image.width)} by ${String(image.height)}.`;
}

export function PictureField({ of, picture, renders, onChange, error, size = "small" }: PictureFieldProps) {
  const [open, setOpen] = useState<"renders" | "photo" | "blink" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const shown = picture?.shown ?? null;
  const isPhoto = shown?.kind === "photo";
  const close = () => {
    setOpen(null);
  };
  const choose = (next: Chosen | null) => {
    setProblem(null);
    onChange(next);
    close();
  };
  const wrong = problem ?? error;
  return (
    <div className={`mf-dishes-picture mf-dishes-picture--${size}`}>
      <DishImage picture={shown} size={size} />
      <div className="mf-dishes-picture-words">
        <span className="mf-dishes-hint">
          {picture === null ? "No picture yet" : shown === null ? "This picture is gone from the site: choose another" : isPhoto ? "A photo" : (renders.find((each) => each.key === shown.id)?.label ?? "From the site")}
          {shown?.blink ? ", with a blink" : ""}
        </span>
        <div className="mf-dishes-actions">
          <Button
            size="small"
            aria-label={`${picture ? "Change the" : "Choose a"} picture of ${of}`}
            onClick={() => {
              setOpen(renders.length ? "renders" : "photo");
            }}
          >
            {picture ? "Change" : "Choose a picture"}
          </Button>
          {isPhoto ? (
            <Button
              size="small"
              aria-label={shown.blink ? `Change the blink of the picture of ${of}` : `Add a blink to the picture of ${of}`}
              onClick={() => {
                setOpen("blink");
              }}
            >
              {shown.blink ? "Change the blink" : "Add a blink"}
            </Button>
          ) : null}
          {isPhoto && shown.blink && picture ? (
            <Button
              size="small"
              aria-label={`Remove the blink from the picture of ${of}`}
              onClick={() => {
                choose({ choice: { ...picture.choice, blink_image_id: null }, shown: { ...shown, blink: null } });
              }}
            >
              Remove the blink
            </Button>
          ) : null}
          {picture ? (
            <Button
              size="small"
              aria-label={`Remove the picture of ${of}`}
              onClick={() => {
                choose(null);
              }}
            >
              Remove the picture
            </Button>
          ) : null}
        </div>
      </div>
      {wrong ? (
        <p className="mf-field-error" role="alert">
          {wrong}
        </p>
      ) : null}
      {open === "renders" ? (
        <Dialog title={`Choose a picture of ${of}`} onClose={close} wide>
          <ul className="mf-dishes-renders" aria-label="From the site">
            {renders.map((each) => (
              <li key={each.key}>
                <button
                  type="button"
                  className="mf-dishes-render"
                  aria-pressed={picture?.choice.render === each.key}
                  onClick={() => {
                    choose({ choice: { render: each.key, image_id: null, blink_image_id: null }, shown: each.picture });
                  }}
                >
                  <DishImage picture={each.picture} size="large" />
                  <span>{each.label}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="mf-dialog-actions">
            <Button onClick={close}>Cancel</Button>
            <Button
              variant="primary"
              onClick={() => {
                setOpen("photo");
              }}
            >
              Use a photo instead
            </Button>
          </div>
        </Dialog>
      ) : null}
      {open === "photo" ? (
        <ImagePicker
          title={`Choose a photo of ${of}`}
          onPick={(image) => {
            choose(photo(image));
          }}
          onClose={close}
        />
      ) : null}
      {open === "blink" && shown && picture ? (
        <ImagePicker
          title="Choose the blink picture"
          onPick={(image) => {
            const refused = blinkProblem(shown, image);
            if (refused) {
              setProblem(refused);
              close();
              return;
            }
            choose({ choice: { ...picture.choice, blink_image_id: image.id }, shown: { ...shown, blink: frameOf(image) } });
          }}
          onClose={close}
        />
      ) : null}
    </div>
  );
}
