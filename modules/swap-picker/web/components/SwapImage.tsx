// A choice's picture on the admin's screens, whole on a well that shows what's
// see-through in it; an empty well when it has none (dishes').
import { Picture } from "@/modules/media/public";

import type { SwapPicture } from "../api";

export function SwapImage({ picture, size = "small" }: { picture: SwapPicture | null; size?: "small" | "large" }) {
  return (
    <span className={`mf-swap-image mf-swap-image--${size}`} aria-hidden={picture ? undefined : "true"}>
      {picture ? <Picture image={{ ...picture, decorative: true }} sizes={size === "large" ? "160px" : "64px"} /> : null}
    </span>
  );
}
