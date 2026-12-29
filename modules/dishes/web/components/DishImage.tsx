// A dish's or a part's picture on the admin's screens, whole on a well that shows
// what's see-through in it; an empty well when it has none.
import { Picture } from "@/modules/media/public";

import type { DishPicture } from "../api";

export function DishImage({ picture, size = "small" }: { picture: DishPicture | null; size?: "small" | "large" }) {
  return (
    <span className={`mf-dishes-image mf-dishes-image--${size}`} aria-hidden={picture ? undefined : "true"}>
      {picture ? <Picture image={{ ...picture, decorative: true }} sizes={size === "large" ? "160px" : "64px"} /> : null}
    </span>
  );
}
