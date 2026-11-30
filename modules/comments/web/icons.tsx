// The Post board's line icons (VM Website `site_kit.py`'s ICONS): a comment's Reply and
// Report at 16px, the person in a picture, and the check before a comment that waits.
// Drawn for the eye alone: what each goes with says it in words.
const PATHS = {
  reply: (
    <>
      <path d="M9 14L4 9l5-5" />
      <path d="M4 9h10a6 6 0 0 1 6 6v5" />
    </>
  ),
  flag: <path d="M5 21V4M5 4h11l-2 4 2 4H5" />,
  user: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21a8 8 0 0 1 16 0" />
    </>
  ),
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
} as const;

export function CommentIcon({ name, size = 16, weight = 1.9 }: { name: keyof typeof PATHS; size?: number; weight?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" className="mf-comment-icon" strokeWidth={weight}>
      {PATHS[name]}
    </svg>
  );
}
