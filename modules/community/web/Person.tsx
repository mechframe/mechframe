// A member's card (community 0.2.0; VM Website's Community board, DW12 and DM1): for a reader
// who may send a message (signed in, verified, not timed out, direct messages on), a member's
// name is a button that opens their card under it: their mark, name, badge, "Online now" when
// they are, and Message, which opens the one conversation with them. An Artist's name in the
// card links their page (hook 11's account pages, decision 0090); a visitor keeps that link on
// the name itself. One card is open at a time, the page's (`CardsContext`); the reader's own
// name, and everyone's for anyone else, stay as they were. An @mention in a message's words
// opens the mentioned member's card the same way (DM2, 0.2.1), under the words.
import { createContext, useContext, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { ApiProblem, Button, useToast } from "@/kernel";

import { MESSAGES_PATH, startDm, type Author } from "./api";
import { Mark } from "./icons";
import { initials } from "./words";

/** The page's cards: which is open (by its place), and what a card needs to know. */
export type Cards = {
  open: string | null;
  setOpen: (place: string | null) => void;
  /** Whether the reader may send a message now: names open cards only then. */
  canDm: boolean;
  /** The reader's own account, whose name opens nothing. */
  me: string | null;
  /** Who's online now, by account. */
  online: ReadonlySet<string>;
  /** The Artists' accounts: their badge's dot is the accent's. */
  artists: ReadonlySet<string>;
};

export const CardsContext = createContext<Cards | null>(null);

/** An author's badge, its dot the accent's for an Artist, the second accent's for the site's own. */
export function Badge({ author, artists }: { author: Author; artists: ReadonlySet<string> }) {
  if (!author.badge) return null;
  const tone = author.id === null ? " mf-community-badge-dot--site" : artists.has(author.id) ? " mf-community-badge-dot--artist" : "";
  return (
    <span className="mf-community-badge">
      <span className={`mf-community-badge-dot${tone}`} aria-hidden="true" />
      {author.badge}
    </span>
  );
}

function opens(cards: Cards | null, person: Author): cards is Cards {
  return Boolean(cards?.canDm && person.id && person.id !== cards.me);
}

/**
 * A member's name: a button that opens their card where the reader may send them a message,
 * else as it was (an Artist's a link to their page, `linked`).
 */
export function PersonName({
  person,
  place,
  linked = false,
  className = "mf-community-name",
}: {
  person: Author;
  place: string;
  linked?: boolean;
  /** The name's own look: a message's name row's, or the people column's plain words (""). */
  className?: string;
}) {
  const cards = useContext(CardsContext);
  if (!opens(cards, person)) {
    return linked && person.page ? (
      <Link className={`${className} mf-community-name-link`.trim()} to={person.page}>
        {person.name}
      </Link>
    ) : (
      <span className={className || undefined}>{person.name}</span>
    );
  }
  const open = cards.open === place;
  return (
    <button
      type="button"
      className={`${className} mf-community-name-button`.trim()}
      aria-expanded={open}
      aria-controls={open ? `${place}-card` : undefined}
      onClick={() => {
        cards.setOpen(open ? null : place);
      }}
    >
      {person.name}
    </button>
  );
}

/**
 * An @mention in a message's words (DM2): a button that opens the member's card where the
 * reader may send them a message, else the words as the server drew them.
 */
export function MentionName({ person, place, children }: { person: Author; place: string; children: ReactNode }) {
  const cards = useContext(CardsContext);
  if (!opens(cards, person)) return <span className="mention">{children}</span>;
  const open = cards.open === place;
  return (
    <button
      type="button"
      className="mention mf-community-name-button"
      aria-expanded={open}
      aria-controls={open ? `${place}-card` : undefined}
      onClick={() => {
        cards.setOpen(open ? null : place);
      }}
    >
      {children}
    </button>
  );
}

/** The card of `person` at `place`, while it's the one open. */
export function PersonCard({ person, place }: { person: Author; place: string }) {
  const cards = useContext(CardsContext);
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!opens(cards, person) || cards.open !== place) return null;
  const close = () => {
    cards.setOpen(null);
  };
  const message = async () => {
    if (!person.id) return;
    setBusy(true);
    try {
      const card = await startDm(person.id);
      close();
      void navigate(`${MESSAGES_PATH}/${card.id}`);
    } catch (error) {
      toast({
        tone: "danger",
        text: error instanceof ApiProblem && error.detail ? error.detail : "That didn't open. Try again in a moment.",
      });
    } finally {
      setBusy(false);
    }
  };
  const keyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
  };
  const artist = Boolean(person.id && cards.artists.has(person.id));
  return (
    <div className="mf-community-person-card" id={`${place}-card`} role="group" aria-label={person.name} onKeyDown={keyDown}>
      <div className="mf-community-person-card-top">
        {artist ? (
          <span className="mf-community-mark mf-community-mark--site" aria-hidden="true">
            {initials(person.name)}
          </span>
        ) : (
          <span className="mf-community-mark" aria-hidden="true">
            <Mark name="person" size={20} />
          </span>
        )}
        <div className="mf-community-person-card-words">
          {person.page ? (
            <Link className="mf-community-link mf-community-person-card-name" to={person.page}>
              {person.name}
            </Link>
          ) : (
            <span className="mf-community-person-card-name">{person.name}</span>
          )}
          <Badge author={person} artists={cards.artists} />
          {person.id && cards.online.has(person.id) ? (
            <span className="mf-community-online-now">
              <span className="mf-community-online-dot" aria-hidden="true" />
              Online now
            </span>
          ) : null}
        </div>
      </div>
      <Button variant="primary" size="small" className="mf-community-message-button" disabled={busy} onClick={() => void message()}>
        <Mark name="mail" size={16} />
        Message
      </Button>
    </div>
  );
}
