// Where the focus goes once a press is in: only when it's still where it was, or nowhere, since
// whoever pressed may be writing something else by then.

/** Notes where the focus is now; what it gives says, later, whether nobody has moved it since. */
export function leftAlone(): () => boolean {
  const before = document.activeElement;
  return () => [before, document.body, null].includes(document.activeElement);
}
