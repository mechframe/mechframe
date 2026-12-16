// community's own marks, drawn as VM Website's Community board draws them (canvas 149): a
// 24-unit box, a 1.9 stroke in the words' colour, round ends. Each is hidden from screen
// readers: the words beside it, or its button's name, say what it means. `data-icon` names
// the mark, for the board checks.
import type { ReactNode } from "react";

const MARKS = {
  /** #announcements and any channel that posts by itself. */
  megaphone: (
    <>
      <path d="M4 10v4h3l7 4V6L7 10H4z" />
      <path d="M18 9a4 4 0 0 1 0 6" />
    </>
  ),
  /** A channel people chat in. */
  hash: <path d="M5 9h15M4 15h15M10 3L8 21M16 3l-2 18" />,
  lock: (
    <>
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </>
  ),
  /** A member's mark: no picture, the person drawn. */
  person: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21a8 8 0 0 1 16 0" />
    </>
  ),
  reply: (
    <>
      <path d="M9 14L4 9l5-5" />
      <path d="M4 9h10a6 6 0 0 1 6 6v5" />
    </>
  ),
  thread: <path d="M4 5h16v11H9l-5 4V5z" />,
  flag: <path d="M5 21V4M5 4h11l-2 4 2 4H5" />,
  pencil: (
    <>
      <path d="M4 20h4L19 9l-4-4L4 16v4z" />
      <path d="M13.5 6.5l4 4" />
    </>
  ),
  // Pinned messages (0.4.0, canvas 176).
  pin: (
    <>
      <path d="M9 4h6l-1 6 4 4H6l4-4-1-6z" />
      <path d="M12 14v7" />
    </>
  ),
  unpin: (
    <>
      <path d="M9 4h6l-1 6 4 4H6l4-4-1-6z" />
      <path d="M12 14v7" />
      <path d="M4 4l16 16" />
    </>
  ),
  trash: <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />,
  send: <path d="M4 12l16-8-6 16-2.5-6.5L4 12z" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  // Direct messages (0.2.0), as the Messages board draws them.
  more: <path d="M5 12h.01M12 12h.01M19 12h.01" />,
  back: <path d="M15 5l-7 7 7 7" />,
  block: (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M6.5 6.5l11 11" />
    </>
  ),
  mail: (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="M3 7l9 6 9-6" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type MarkName = keyof typeof MARKS;

export function Mark({ name, size = 16 }: { name: MarkName; size?: number }) {
  return (
    <svg
      className="mf-community-icon"
      data-icon={name}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {MARKS[name]}
    </svg>
  );
}
