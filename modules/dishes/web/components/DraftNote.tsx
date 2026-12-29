// The mark a site puts on a dish's page while it's a draft: who can see it, and
// the way back to its editor. Nothing for a published dish.
import { Link } from "react-router";

import { editorPath } from "../api";
import "../dishes.css";

export type DraftNoteProps = {
  /** The dish `useDish` answered. */
  dish: { id: string; draft: boolean };
};

export function DraftNote({ dish }: DraftNoteProps) {
  if (!dish.draft) return null;
  return (
    <aside className="mf-dishes-draft" aria-label="Draft">
      <span>
        <strong>This is a draft.</strong> Only people who work on dishes can see it.
      </span>
      <Link to={editorPath(dish.id)}>Back to the editor</Link>
    </aside>
  );
}
