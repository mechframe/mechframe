// One message as its reader sees it (`dev plans/contracts/community.md` §2), drawn as
// the Community board draws the feed: the author's mark, name, badge and time, "Replying
// to", the words or an announcement's card, and the Fire pill (reactions, through the
// kernel's `ReactionParts`, so community requires no module). The reader's own message
// says when it's held for a moderator, and may be edited for 15 minutes and deleted any
// time; anyone else's may be reported. A deleted message a thread hangs on reads "This
// message was deleted.", its thread kept.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { Link } from "react-router";

import { ApiProblem, Button, Dialog, ReactionParts, TextArea, TimeAgo, useToast } from "@/kernel";

import { MESSAGE, MOST, ONE, api, editable, type MessageView } from "./api";
import { apply } from "./live";
import { ReportButton } from "./Report";
import { fromMentions, toMentions, type Mention } from "./words";

export const HELD = "Waiting for a moderator. Only you can see this.";
export const DELETED = "This message was deleted.";

type Props = {
  message: MessageView;
  slug: string;
  /** Whether the reader may post here: Reply shows only then. */
  canPost: boolean;
  signedIn: boolean;
  /** In a thread's panel, where a message has no thread of its own. */
  inThread?: boolean;
  onReply?: (message: MessageView) => void;
  onThread?: (message: MessageView) => void;
};

function initials(name: string): string {
  const words = name.trim().split(/\s+/);
  const letters = words.length > 1 ? `${words[0]?.[0] ?? ""}${words[1]?.[0] ?? ""}` : name.slice(0, 2);
  return letters.toUpperCase();
}

export function Message({ message, slug, canPost, signedIn, inThread = false, onReply, onThread }: Props) {
  const client = useQueryClient();
  const toast = useToast();
  const ids = useId();
  const [editing, setEditing] = useState<{ text: string; mentions: Mention[] } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const deleteRef = useRef<HTMLButtonElement>(null);
  const { author, card } = message;

  if (message.html === null && card === null) {
    return (
      <li className="mf-community-message mf-community-message--gone" id={`message-${message.id}`}>
        <span className="mf-community-mark mf-community-mark--empty" aria-hidden="true" />
        <div className="mf-community-main">
          <p className="mf-community-deleted">{DELETED}</p>
          {!inThread && message.thread ? <ThreadLink message={message} onThread={onThread} /> : null}
        </div>
      </li>
    );
  }

  const name = author?.name ?? "";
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
      const { data } = await api.PATCH(ONE, { params: { path: { id: message.id } }, body: { body } });
      if (data) apply(client, slug, { type: "message.changed", message: data });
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

  return (
    <li className={message.held ? "mf-community-message mf-community-message--held" : "mf-community-message"} id={`message-${message.id}`}>
      <span className={author?.id ? "mf-community-mark" : "mf-community-mark mf-community-mark--site"} aria-hidden="true">
        {initials(name)}
      </span>
      <div className="mf-community-main">
        <p className="mf-community-head">
          <span className="mf-community-name">{name}</span>
          {author?.badge ? (
            <span className="mf-community-badge">
              <span className="mf-community-badge-dot" aria-hidden="true" />
              {author.badge}
            </span>
          ) : null}
          <TimeAgo at={message.at} className="mf-community-time" />
          {message.edited ? <span className="mf-community-time">(edited)</span> : null}
        </p>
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
              <Button variant="primary" size="small" disabled={busy} onClick={() => void save()}>
                {busy ? "Saving…" : "Save"}
              </Button>
              <Button
                size="small"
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
          <a className="mf-community-card" href={card.path ?? undefined}>
            {card.image ? <img src={card.image} alt="" width={72} height={72} loading="lazy" /> : null}
            <span className="mf-community-card-words">
              <span className="mf-community-card-heading">{card.heading}</span>
              <span className="mf-community-card-title">{card.title}</span>
              {card.line ? <span className="mf-community-card-line">{card.line}</span> : null}
            </span>
          </a>
        ) : (
          // The words are drawn on the server for each read: escaped, links made links and cleaned by nh3.
          <div className="mf-community-words" dangerouslySetInnerHTML={{ __html: message.html ?? "" }} />
        )}
        {message.held ? <p className="mf-community-held">{HELD}</p> : null}
        {!editing ? (
          <div className="mf-community-actions">
            {!message.held && !card ? <ReactionParts type={MESSAGE} id={message.id} keys={["fire"]} small /> : null}
            {canPost && !message.held && onReply ? (
              <button
                type="button"
                className="mf-community-action"
                onClick={() => {
                  onReply(message);
                }}
              >
                Reply
              </button>
            ) : null}
            {!inThread && !message.held && !card && onThread && (canPost || message.thread) ? (
              message.thread ? (
                <ThreadLink message={message} onThread={onThread} />
              ) : (
                <button
                  type="button"
                  className="mf-community-action"
                  onClick={() => {
                    onThread(message);
                  }}
                >
                  Reply in thread
                </button>
              )
            ) : null}
            {editable(message) ? (
              <button
                type="button"
                className="mf-community-action"
                onClick={() => {
                  setEditing(fromMentions(message.source ?? "", message.html ?? ""));
                }}
              >
                Edit
              </button>
            ) : null}
            {message.mine ? (
              <button
                type="button"
                className="mf-community-action"
                ref={deleteRef}
                onClick={() => {
                  setAsking(true);
                }}
              >
                Delete
              </button>
            ) : null}
            {!message.mine && !card && signedIn ? <ReportButton id={message.id} name={name} /> : null}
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
          <p>It goes for everyone, and this can&rsquo;t be undone.</p>
          <div className="mf-community-dialog-end">
            <Button variant="primary" disabled={busy} onClick={() => void remove()}>
              {busy ? "Deleting…" : "Delete"}
            </Button>
            <Button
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

function ThreadLink({ message, onThread }: { message: MessageView; onThread?: ((message: MessageView) => void) | undefined }) {
  const thread = message.thread;
  if (!thread) return null;
  const words = thread.count === 1 ? "1 reply" : `${String(thread.count)} replies`;
  return onThread ? (
    <button
      type="button"
      className="mf-community-thread-link"
      onClick={() => {
        onThread(message);
      }}
    >
      {words}
      <span className="mf-community-time">
        {" · last "}
        <TimeAgo at={thread.last_at} />
      </span>
    </button>
  ) : (
    <Link className="mf-community-thread-link" to={`?thread=${message.id}`}>
      {words}
    </Link>
  );
}
