// A plain picker (`dev plans/contracts/swap-picker.md` §2), for a site with no
// design of its own for it yet: the title, the choices as buttons, and the
// picked one's picture, notes and allergen line, drawn in the theme's tokens.
// Nothing at all while the place has no picker on the site. A site's CSS
// colours it by `data-color`, on each choice's button and on the panel.
import { useId } from "react";
import { Link } from "react-router";

import { Picture } from "@/modules/media/public";

import type { SwapNote } from "../api";
import { useSwapPicker } from "../reads";
import "../swap.css";

export type SwapPickerProps = {
  /** The place's key, as the site's code names it in its options. */
  place: string;
  /** Its title's heading level; a choice's name is one deeper. */
  level?: 2 | 3;
  className?: string;
};

function Said({ note, className }: { note: SwapNote; className: string }) {
  return (
    <p className={className}>
      {note.heading ? (
        <>
          <strong>{`${note.heading}:`}</strong>{" "}
        </>
      ) : null}
      {note.text}
    </p>
  );
}

export function SwapPicker({ place, level = 2, className }: SwapPickerProps) {
  const id = useId();
  const { picker, picked, groupProps, choiceProps, panelProps } = useSwapPicker(place);
  if (!picker || !picked) return null;
  const Title = level === 2 ? "h2" : "h3";
  const Name = level === 2 ? "h3" : "h4";
  return (
    <section className={["mf-swap", className].filter(Boolean).join(" ")} aria-labelledby={id}>
      <Title id={id} className="mf-swap-title">
        {picker.title}
      </Title>
      {picker.lead ? <p className="mf-swap-lead">{picker.lead}</p> : null}
      <div {...groupProps} className="mf-swap-choices">
        {picker.choices.map((choice) => {
          // Taken apart so React sees the ref, as a page of the site's own would spread it.
          const { ref, ...props } = choiceProps(choice);
          return (
            <button key={choice.id} ref={ref} {...props} className="mf-swap-choice">
              {choice.name}
            </button>
          );
        })}
      </div>
      <div {...panelProps} className="mf-swap-panel">
        {/* The panel stays, so it's heard; what's in it is new for each choice, so it fades in. */}
        <div key={picked.id} className="mf-swap-shown">
          {picked.picture ? <Picture image={picked.picture} sizes="(min-width: 48rem) 24rem, 100vw" className="mf-swap-picture" /> : null}
          <div className="mf-swap-words">
            <Name className="mf-swap-name">{picked.name}</Name>
            {picked.notes.map((note, index) => (
              <Said key={index} note={note} className="mf-swap-note" />
            ))}
            <Said note={picked.allergens} className="mf-swap-allergens" />
            {picked.about?.path ? <Link to={picked.about.path}>{`More about ${picked.about.title}`}</Link> : null}
          </div>
        </div>
      </div>
    </section>
  );
}
