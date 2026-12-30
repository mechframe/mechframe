/**
 * The button that switches a site between light and dark (decision 0148): a
 * moon while it's light, a sun while it's dark, named for what a press does.
 * The kernel's own frames draw it; a site's own header puts it where it likes.
 * On a site that offers one theme it draws nothing.
 */
import { Icon } from "../ui/Icon";
import { useColorScheme } from "./colorScheme";

export type ColorSchemeButtonProps = {
  /** In place of the site's 44px look: the admin's top bar gives its own. */
  className?: string;
  /** The icon's size in pixels; 22 by default. */
  size?: number;
};

export function ColorSchemeButton({ className = "mf-scheme-button", size }: ColorSchemeButtonProps) {
  const choice = useColorScheme();
  if (!choice) return null;
  const next = choice.scheme === "dark" ? "light" : "dark";
  const words = `Switch to ${next}`;
  return (
    <button
      type="button"
      className={className}
      aria-label={words}
      title={words}
      onClick={() => {
        choice.choose(next);
      }}
    >
      <Icon name={next === "dark" ? "moon" : "sun"} {...(size ? { size } : {})} />
    </button>
  );
}
