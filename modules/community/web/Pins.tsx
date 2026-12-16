// A channel's pinned messages (`dev plans/contracts/community-pins.md` §2, 0.4.0), as VM
// Website's Community board draws them (canvas 176): the "Pinned" button at the right end of
// the channel's head, with how many; and the list it opens, a panel over the feed's right side
// that fills the feed's box on a phone. Each row is the message as the feed draws it, with who
// pinned it, "Show in the channel" while the loaded feed holds it, and Unpin for those who may.
// Names and mentions in it open no card: the list is for reading. Escape closes it.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, type KeyboardEvent, type Ref } from "react";

import { Button, TimeAgo } from "@/kernel";

import { keys, readPins, type MessageView, type PinView } from "./api";
import { Mark } from "./icons";
import { Act, AnnouncementCard, AuthorMark, Words } from "./Message";
import { Badge, CardsContext } from "./Person";
import { usePinning } from "./pinning";

type ButtonProps = {
  /** How many are pinned; none while the list stays open after the last went. */
  pins: number;
  open: boolean;
  /** The list's id. */
  panel: string;
  onToggle: () => void;
  onClose: () => void;
  buttonRef: Ref<HTMLButtonElement>;
};

/** The channel's "Pinned" button. */
export function PinsButton({ pins, open, panel, onToggle, onClose, buttonRef }: ButtonProps) {
  return (
    <button
      ref={buttonRef}
      type="button"
      className="mf-community-pins-button"
      aria-expanded={open}
      aria-controls={open ? panel : undefined}
      onClick={onToggle}
      onKeyDown={(event) => {
        if (open && event.key === "Escape") onClose();
      }}
    >
      <Mark name="pin" />
      <span className="mf-community-pins-word">Pinned</span>
      {pins > 0 ? (
        <>
          <span className="mf-community-pins-count" aria-hidden="true">
            {pins}
          </span>
          <span className="mf-visually-hidden">{pins === 1 ? ", 1 message" : `, ${String(pins)} messages`}</span>
        </>
      ) : null}
    </button>
  );
}

type ListProps = {
  id: string;
  slug: string;
  canPin: boolean;
  artists: ReadonlySet<string>;
  /** Whether the feed has the message loaded, so it can be shown there. */
  inFeed: (id: string) => boolean;
  onShow: (id: string) => void;
  onClose: () => void;
};

export function PinsList({ id, slug, canPin, artists, inFeed, onShow, onClose }: ListProps) {
  const pins = useQuery({ queryKey: keys.pins(slug), queryFn: () => readPins(slug), staleTime: 0 });
  const title = useRef<HTMLHeadingElement>(null);
  const setPinned = usePinning(slug);
  // Opening it starts the reader at its title.
  useEffect(() => {
    title.current?.focus();
  }, []);
  const keyDown = (event: KeyboardEvent) => {
    if (event.key === "Escape") onClose();
  };
  const unpin = async (message: MessageView) => {
    // Its button goes with its row: focus goes back to the title, not to the page's top.
    if (await setPinned(message, false)) title.current?.focus();
  };
  const items = pins.data?.items ?? [];
  // With no button in it to stop at, the list itself takes the keyboard, so it can be scrolled.
  const still = items.length > 0 && !canPin && !items.some((each) => inFeed(each.message.id));
  return (
    <section id={id} className="mf-community-pins" aria-labelledby={`${id}-title`} onKeyDown={keyDown}>
      <div className="mf-community-pins-head">
        <h2 ref={title} id={`${id}-title`} tabIndex={-1}>
          Pinned messages
        </h2>
        <button type="button" className="mf-community-close" onClick={onClose} aria-label="Close the pinned messages">
          <Mark name="close" size={18} />
        </button>
      </div>
      <div className="mf-community-pins-body" {...(still ? { tabIndex: 0, role: "group", "aria-labelledby": `${id}-title` } : {})}>
        {pins.data ? (
          items.length ? (
            <CardsContext.Provider value={null}>
              <ul>
                {items.map((pin) => (
                  <Row
                    key={pin.message.id}
                    pin={pin}
                    artists={artists}
                    onShow={
                      inFeed(pin.message.id)
                        ? () => {
                            onShow(pin.message.id);
                          }
                        : null
                    }
                    onUnpin={canPin ? () => void unpin(pin.message) : null}
                  />
                ))}
              </ul>
            </CardsContext.Provider>
          ) : (
            <p className="mf-community-pins-none">Nothing is pinned here now.</p>
          )
        ) : pins.isError && !pins.isFetching ? (
          <div className="mf-community-pins-failed" role="alert">
            <p>The pinned messages couldn&rsquo;t be loaded.</p>
            <Button
              className="mf-community-cancel"
              onClick={() => {
                title.current?.focus();
                void pins.refetch();
              }}
            >
              Try again
            </Button>
          </div>
        ) : (
          <p className="mf-community-pins-loading" role="status">
            Loading…
          </p>
        )}
      </div>
    </section>
  );
}

type RowProps = {
  pin: PinView;
  artists: ReadonlySet<string>;
  onShow: (() => void) | null;
  onUnpin: (() => void) | null;
};

/** One pinned message. */
function Row({ pin, artists, onShow, onUnpin }: RowProps) {
  const { message } = pin;
  const { author, card } = message;
  return (
    <li className="mf-community-pin">
      <AuthorMark name={author?.name ?? ""} initialled={author !== null && author.id === null} />
      <div className="mf-community-main">
        <div className="mf-community-head">
          <span className="mf-community-name">{author?.name}</span>
          {author ? <Badge author={author} artists={artists} /> : null}
          <TimeAgo at={message.at} className="mf-community-time" />
          {message.edited ? <span className="mf-community-time">(edited)</span> : null}
        </div>
        {message.reply_to ? (
          <p className="mf-community-replying">
            {message.reply_to.name ? `Replying to ${message.reply_to.name}` : "Replying to a deleted message"}
          </p>
        ) : null}
        {card ? <AnnouncementCard card={card} /> : <Words html={message.html ?? ""} mentions={message.mentions} place={`pin-${message.id}`} />}
        <p className="mf-community-pinned">
          <Mark name="pin" size={14} />
          Pinned by {pin.by ?? "a former member"}
        </p>
        {onShow || onUnpin ? (
          <div className="mf-community-actions mf-community-actions--flush">
            {onShow ? <Act icon="hash" label="Show in the channel" wide onClick={onShow} /> : null}
            {onUnpin ? <Act icon="unpin" label="Unpin" wide onClick={onUnpin} /> : null}
          </div>
        ) : null}
      </div>
    </li>
  );
}
