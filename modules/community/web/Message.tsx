// One message as its reader sees it (`dev plans/contracts/community.md` §2), drawn as the
// Community board draws the feed (canvas 149): the author's mark (the site's initials in the
// accent's circle, or a member's dashed ring with the person in it), name, badge and time,
// "Replying to", the words or an announcement's card, and a row of actions: the Fire pill
// (reactions, through the kernel's `ReactionParts`, so community requires no module), the
// thread's link, Reply, Reply in thread, and on the reader's own Edit (for 15 minutes) and
// Delete, on anyone else's Report. Under 560px the actions are their icons, their names kept
// for screen readers. A held message says so under a lock, with Edit and Delete only. A
// deleted message a thread hangs on reads "This message was deleted.", its thread kept.
//
// In a conversation (`conversation`, 0.2.0) it's a direct message: Reply, Edit and Delete,
// or Reply and Report, no reactions or threads; its delete goes for both. In a channel, a
// member's name opens their card (`Person.tsx`) for a reader who may send a message, and so
// does an @mention in the words (DM2, 0.2.1), its card under them.
//
// A pinned one (0.4.0, canvas 176) says so beside its time; who may pin there has Pin or Unpin
// after Reply in thread, and on an announcement's card, which has no other action.
import { useQueryClient } from "@tanstack/react-query";
import { Fragment, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { ApiProblem, Button, Dialog, ReactionParts, TextArea, TimeAgo, useSlot, useToast } from "@/kernel";

import { DIRECT, DM_MESSAGE, MESSAGE, MOST, ONE, api, editable, type Author, type Card, type MessageView } from "./api";
import { Mark, type MarkName } from "./icons";
import { apply, applyDm } from "./live";
import { Badge, MentionName, PersonCard, PersonName } from "./Person";
import { usePinning } from "./pinning";
import { ReportButton } from "./Report";
import { fromMentions, initials, toMentions, type Mention } from "./words";

export const HELD = "Waiting for a moderator. Only you can see this.";
export const DELETED = "This message was deleted.";

type Props = {
  message: MessageView;
  slug: string;
  /** Whether the reader may write here now: Reply, Reply in thread and Edit show only then. */
  canPost: boolean;
  signedIn: boolean;
  /** Whether the reader may pin and unpin in the channel now. */
  canPin?: boolean;
  /** Just shown from the list of pinned messages: drawn on a ground of its own. */
  found?: boolean;
  /** The Artists' accounts: their badge's dot is the accent's. */
  artists: ReadonlySet<string>;
  /** In a thread's panel, where a message has no thread of its own. */
  inThread?: boolean;
  onReply?: (message: MessageView) => void;
  onThread?: (message: MessageView) => void;
  /** The conversation it's a direct message in, by id; none in a channel. */
  conversation?: string;
};

/** A message's action: its icon and its name, the name only for screen readers on a phone. */
export function Act({ icon, label, wide = false, onClick, ...rest }: { icon?: MarkName; label: ReactNode; wide?: boolean; onClick: () => void; "aria-label"?: string }) {
  return (
    <button type="button" className={wide ? "mf-community-act mf-community-act--wide" : "mf-community-act"} onClick={onClick} {...rest}>
      {icon ? <Mark name={icon} /> : null}
      <span className="mf-community-act-label">{label}</span>
    </button>
  );
}

export { Badge } from "./Person";

/** A node of the words' HTML as the page's own element: a paragraph, a line break, a link, a
 * mention (a button opening the member's card, while they're among `people`), else its text. */
function element(node: Node, people: ReadonlyMap<string, Author>, place: string, key: string): ReactNode {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent;
  if (node.nodeType !== Node.ELEMENT_NODE) return null;
  const found = node as Element;
  const inner = Array.from(found.childNodes, (child, k) => element(child, people, place, `${key}.${String(k)}`));
  switch (found.tagName) {
    case "P":
      return <p key={key}>{inner}</p>;
    case "BR":
      return <br key={key} />;
    case "A":
      return (
        <a key={key} href={found.getAttribute("href") ?? undefined} rel={found.getAttribute("rel") ?? undefined}>
          {inner}
        </a>
      );
    case "SPAN": {
      if (!found.classList.contains("mention")) return <Fragment key={key}>{inner}</Fragment>;
      const person = people.get(found.getAttribute("data-account") ?? "");
      return person?.id ? (
        <MentionName key={key} person={person} place={`${place}-${person.id}`}>
          {inner}
        </MentionName>
      ) : (
        <span key={key} className="mention">
          {inner}
        </span>
      );
    }
    default:
      return <Fragment key={key}>{inner}</Fragment>;
  }
}

/**
 * The words, drawn on the server for each read (escaped, paragraphs, links made links, mentions
 * named, cleaned by nh3), drawn here as the page's own elements: only those tags show, and a
 * mention of someone still there opens their card under the words (DM2). The same words keep
 * the same nodes, so a reader's selection stays as the page draws again.
 */
export function Words({ html, mentions, place }: { html: string; mentions: readonly Author[]; place: string }) {
  const drawn = useMemo(() => {
    const parsed = new DOMParser().parseFromString(html, "text/html").body;
    const people = new Map(mentions.flatMap((person) => (person.id ? [[person.id, person] as const] : [])));
    return Array.from(parsed.childNodes, (node, k) => element(node, people, place, String(k)));
  }, [html, mentions, place]);
  return (
    <div className="mf-community-words">
      {drawn}
      {mentions.map((person) => (person.id ? <PersonCard key={person.id} person={person} place={`${place}-${person.id}`} /> : null))}
    </div>
  );
}

/** The mark before a message: the author's initials in the accent's circle, or a member's ring with the person in it. */
export function AuthorMark({ name, initialled }: { name: string; initialled: boolean }) {
  return initialled ? (
    <span className="mf-community-mark mf-community-mark--site" aria-hidden="true">
      {initials(name)}
    </span>
  ) : (
    <span className="mf-community-mark" aria-hidden="true">
      <Mark name="person" size={20} />
    </span>
  );
}

/** An announcement: what went live, a link to it. */
export function AnnouncementCard({ card }: { card: Card }) {
  return (
    <a className="mf-community-card" href={card.path ?? undefined}>
      {card.image ? <img src={card.image} alt="" width={72} height={72} loading="lazy" /> : null}
      <span className="mf-community-card-words">
        <span className="mf-community-card-heading">{card.heading}</span>
        <span className="mf-community-card-title">{card.title}</span>
        {card.line ? <span className="mf-community-card-line">{card.line}</span> : null}
      </span>
    </a>
  );
}

export function Message({ message, slug, canPost, signedIn, canPin = false, found = false, artists, inThread = false, onReply, onThread, conversation }: Props) {
  const client = useQueryClient();
  const toast = useToast();
  const ids = useId();
  const [editing, setEditing] = useState<{ text: string; mentions: Mention[] } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const deleteRef = useRef<HTMLButtonElement>(null);
  const setPinned = usePinning(slug);
  // Whether anything on the site draws reactions: community requires no module that does.
  const reacts = useSlot("content.reactions").length > 0;
  const { author, card } = message;

  if (message.html === null && card === null) {
    return (
      <li className="mf-community-message mf-community-message--gone" id={`message-${message.id}`}>
        <span className="mf-community-mark mf-community-mark--gone" aria-hidden="true" />
        <div className="mf-community-main">
          <p className="mf-community-deleted">{DELETED}</p>
          {!inThread && message.thread ? (
            <div className="mf-community-actions">
              <ThreadLink message={message} onThread={onThread} />
            </div>
          ) : null}
        </div>
      </li>
    );
  }

  const name = author?.name ?? "";
  // Where this copy of the message is: a thread's root shows in the feed and the thread at
  // once, and each copy opens its own cards (CodeRabbit on #236).
  const copy = inThread ? "thread" : "feed";
  const site = author !== null && author.id === null;
  // CM23: in a conversation, an Artist's messages carry their mark, as the inbox and the head do.
  const initialled = site || Boolean(conversation && author?.id && artists.has(author.id));
  const save = async () => {
    if (!editing) return;
    const body = toMentions(editing.text, editing.mentions);
    if (!body.trim()) {
      setFailed("Write something, or delete the message.");
      return;
    }
    setBusy(true);
    setFailed(null);
    try {
      if (conversation) {
        const { data } = await api.PATCH(DM_MESSAGE, { params: { path: { id: conversation, message: message.id } }, body: { body } });
        if (data) applyDm(client, { type: "dm.changed", conversation, message: data });
      } else {
        const { data } = await api.PATCH(ONE, { params: { path: { id: message.id } }, body: { body } });
        if (data) apply(client, slug, { type: "message.changed", message: data });
      }
      setEditing(null);
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "community.too_late") {
        setFailed("It's too late to edit this message: 15 minutes have passed.");
      } else if (error instanceof ApiProblem && error.detail) {
        setFailed(error.detail);
      } else {
        setFailed("Your edit didn't save. Try again in a moment.");
      }
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      if (conversation) {
        await api.DELETE(DM_MESSAGE, { params: { path: { id: conversation, message: message.id } } });
        setAsking(false);
        applyDm(client, { type: "dm.gone", conversation, id: message.id });
        return;
      }
      await api.DELETE(ONE, { params: { path: { id: message.id } } });
      setAsking(false);
      if (message.thread || message.thread_id) {
        await client.invalidateQueries({ queryKey: ["community"] });
      } else {
        apply(client, slug, { type: "message.gone", id: message.id });
      }
    } catch {
      toast({ tone: "danger", text: "That message wasn't deleted. Try again in a moment." });
    } finally {
      setBusy(false);
    }
  };

  const startEditing = () => {
    setEditing(fromMentions(message.source ?? "", message.html ?? ""));
  };

  const pin =
    canPin && !inThread && !message.held && !conversation ? (
      <Act icon={message.pinned ? "unpin" : "pin"} label={message.pinned ? "Unpin" : "Pin"} onClick={() => void setPinned(message, !message.pinned)} />
    ) : null;

  return (
    <li
      className={card ? "mf-community-message mf-community-message--card" : "mf-community-message"}
      id={`message-${message.id}`}
      // Where "Show in the channel" puts the reader.
      tabIndex={(message.pinned || found) && !inThread ? -1 : undefined}
      data-found={found ? "true" : undefined}
    >
      <AuthorMark name={name} initialled={initialled} />
      <div className="mf-community-main">
        {/* The name row holds the member's card, under it (a div: the card is one). */}
        <div className="mf-community-head">
          {author && !conversation ? <PersonName person={author} place={`${copy}-message-${message.id}`} /> : <span className="mf-community-name">{name}</span>}
          {author ? <Badge author={author} artists={artists} /> : null}
          <TimeAgo at={message.at} className="mf-community-time" />
          {message.edited ? <span className="mf-community-time">(edited)</span> : null}
          {message.pinned ? (
            <span className="mf-community-pinned">
              <Mark name="pin" size={14} />
              Pinned
            </span>
          ) : null}
          {author && !conversation ? <PersonCard person={author} place={`${copy}-message-${message.id}`} /> : null}
        </div>
        {message.reply_to ? (
          <p className="mf-community-replying">
            {message.reply_to.name ? `Replying to ${message.reply_to.name}` : "Replying to a deleted message"}
          </p>
        ) : null}
        {editing ? (
          <div className="mf-community-edit">
            <label className="mf-visually-hidden" htmlFor={`${ids}-edit`}>
              Edit your message
            </label>
            <TextArea
              id={`${ids}-edit`}
              className="mf-community-edit-box"
              rows={3}
              maxLength={MOST * 2}
              value={editing.text}
              onChange={(event) => {
                setEditing({ ...editing, text: event.target.value });
              }}
            />
            {failed ? (
              <p className="mf-community-error" role="alert">
                {failed}
              </p>
            ) : null}
            <div className="mf-community-edit-end">
              <Button variant="primary" className="mf-community-save" disabled={busy} onClick={() => void save()}>
                {busy ? "Saving…" : "Save"}
              </Button>
              <Button
                className="mf-community-cancel"
                onClick={() => {
                  setEditing(null);
                  setFailed(null);
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        ) : card ? (
          <AnnouncementCard card={card} />
        ) : (
          <Words html={message.html ?? ""} mentions={message.mentions} place={`${copy}-mention-${message.id}`} />
        )}
        {message.held ? (
          <p className="mf-community-held">
            <Mark name="lock" size={14} />
            {HELD}
          </p>
        ) : null}
        {card && pin ? <div className="mf-community-actions mf-community-actions--flush">{pin}</div> : null}
        {!editing && !card ? (
          <div className="mf-community-actions">
            {reacts && !message.held && !conversation ? (
              // Its place is held till it comes: the part loads, then reads its count (CM38).
              <div className="mf-community-fire">
                <ReactionParts type={MESSAGE} id={message.id} keys={["fire"]} small />
              </div>
            ) : null}
            {!inThread && !message.held && message.thread ? <ThreadLink message={message} onThread={onThread} /> : null}
            {canPost && !message.held && onReply ? (
              <Act
                icon="reply"
                label="Reply"
                onClick={() => {
                  onReply(message);
                }}
              />
            ) : null}
            {canPost && !inThread && !message.held && onThread ? (
              <Act
                icon="thread"
                label="Reply in thread"
                onClick={() => {
                  onThread(message);
                }}
              />
            ) : null}
            {pin}
            {/* CM17: Edit only while the reader may write, as Reply. */}
            {canPost && editable(message) ? <Act icon="pencil" label="Edit" onClick={startEditing} /> : null}
            {message.mine ? (
              <button
                type="button"
                className="mf-community-act"
                ref={deleteRef}
                onClick={() => {
                  setAsking(true);
                }}
              >
                <Mark name="trash" />
                <span className="mf-community-act-label">Delete</span>
              </button>
            ) : null}
            {!message.mine && signedIn ? <ReportButton id={message.id} name={name} type={conversation ? DIRECT : MESSAGE} /> : null}
          </div>
        ) : null}
      </div>
      {asking ? (
        <Dialog
          title="Delete this message?"
          returnTo={deleteRef}
          onClose={() => {
            setAsking(false);
          }}
        >
          <p className="mf-community-dialog-words">
            {/* DW9: a direct message's goes for the two of them. */}
            {conversation ? "It goes for both of you, and this can't be undone." : "It goes for everyone, and this can't be undone."}
          </p>
          <div className="mf-community-dialog-end">
            <Button variant="primary" className="mf-community-dialog-go" disabled={busy} onClick={() => void remove()}>
              {busy ? "Deleting…" : "Delete"}
            </Button>
            <Button
              className="mf-community-dialog-stop"
              onClick={() => {
                setAsking(false);
              }}
            >
              Cancel
            </Button>
          </div>
        </Dialog>
      ) : null}
    </li>
  );
}

/** "[n] replies · last [time]", in the second accent: opens the thread. */
function ThreadLink({ message, onThread }: { message: MessageView; onThread?: ((message: MessageView) => void) | undefined }) {
  const thread = message.thread;
  if (!thread) return null;
  const words = thread.count === 1 ? "1 reply" : `${String(thread.count)} replies`;
  const last = (
    <span className="mf-community-last">
      {" · last "}
      <TimeAgo at={thread.last_at} />
    </span>
  );
  return onThread ? (
    <button
      type="button"
      className="mf-community-act mf-community-act--wide mf-community-thread-link"
      onClick={() => {
        onThread(message);
      }}
    >
      <Mark name="thread" />
      {words}
      {last}
    </button>
  ) : (
    <Link className="mf-community-act mf-community-act--wide mf-community-thread-link" to={`?thread=${message.id}`}>
      <Mark name="thread" />
      {words}
      {last}
    </Link>
  );
}
