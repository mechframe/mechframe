// One conversation (community 0.2.0; VM Website's Messages board, DW5 to DW10): the other's
// mark, name, badge and "Online now" under it; the options (Block or Unblock them, DW6), a
// disclosure; the messages, oldest first, with Earlier messages; who's typing; and the
// composer, or why not in its place: a block either way ("You can't message this member."),
// a departed member (DW8), an unconfirmed address (DW10) or a time-out. Their messages have
// Reply and Report, one's own Reply, Edit (15 minutes) and Delete: no mentions, threads or
// reactions. Opened, what came from them is marked read, and again as more comes while it's
// open. 760px and narrower it stands alone, with a way back to the conversations.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router";

import { ApiProblem, Button, Dialog, LoadError, TextArea, useToast } from "@/kernel";

import {
  BLOCK,
  BLOCKS,
  DM_MESSAGES,
  DM_READ,
  MESSAGES_PATH,
  MOST,
  api,
  keys,
  readConversation,
  readDms,
  newerPlace,
  type Blocked,
  type ConversationCard,
  type Earlier,
  type MessageView,
} from "./api";
import { siteWords } from "./failure";
import { Mark } from "./icons";
import { FORMER, OtherMark } from "./Inbox";
import { applyDm, typingWords, type DmTyping, type LiveStatus } from "./live";
import { Act, Message } from "./Message";
import { readTurn } from "./reads";
import { useStickToEnd } from "./stick";
import { timedOutWords } from "./words";

export const BLOCKED = "You can't message this member.";
export const GONE = "You can't reply: this member's account is gone.";
export const UNVERIFIED = "Confirm your email address to send messages: the link is in the mail we sent you.";
/** DW3, nothing open on a wide screen: its last word links Community. */
export function Choose() {
  return (
    <div className="mf-dm-choose">
      <p>
        Choose a conversation, or message someone from their name in{" "}
        <Link className="mf-community-link" to="/community">
          Community
        </Link>
        .
      </p>
    </div>
  );
}

type Props = {
  id: string;
  /** Whether the reader's address is confirmed. */
  verified: boolean;
  /** When the reader's time-out ends, if one runs. */
  timedOut: string | null;
  status: LiveStatus;
  /** The Artists' accounts: their mark is their initials, their badge's dot the accent's. */
  artists: ReadonlySet<string>;
  /** Who's online now, by account: the socket's word, newer than the card's. */
  online: ReadonlySet<string> | null;
  typing: DmTyping[];
  onTyping: (conversation: string) => void;
};

export function Conversation({ id, verified, timedOut, status, artists, online, typing, onTyping }: Props) {
  const client = useQueryClient();
  const card = useQuery({ queryKey: keys.conversation(id), queryFn: () => readConversation(id), retry: false });
  const page = useQuery({
    queryKey: keys.dm(id),
    queryFn: async () => {
      // Replaced by a newer read (the join's, a reconnect's), which cancels this one.
      const gone = readTurn(client, keys.dm(id));
      const fresh = await readDms(id);
      // Read again (a reconnect), the earlier pages loaded are read again too, back to where the
      // oldest of them started: an edit, a hold or a delete missed meanwhile is right (Codex on #233).
      const had = client.getQueryData<Earlier | null>(keys.dmEarlier(id));
      if (had) {
        let items: MessageView[] = [];
        let before = fresh.before;
        while (before && !gone() && (had.before === null || newerPlace(before, had.before))) {
          const found = await readDms(id, before);
          items = [...found.items, ...items];
          before = found.before;
        }
        // Replaced, it runs on, but its answer may be older than the newer read's: it reads no
        // more pages and writes nothing (CodeRabbit and cubic on #281).
        if (gone()) throw new Error("Read again since.");
        client.setQueryData<Earlier>(keys.dmEarlier(id), { items, before });
      }
      return fresh;
    },
    retry: false,
  });
  // The earlier pages loaded, apart from the newest: set by Earlier messages, the socket and a read again.
  const older = useQuery<Earlier | null>({ queryKey: keys.dmEarlier(id), queryFn: () => null, enabled: false });
  const [loading, setLoading] = useState(false);
  /** Earlier messages that didn't come, and in which conversation. */
  const [olderFailed, setOlderFailed] = useState<{ where: string; error: unknown } | null>(null);
  const [reply, setReply] = useState<{ id: string; message: MessageView } | null>(null);

  const gone = card.isError && card.error instanceof ApiProblem && card.error.status === 404;
  const unread = card.data?.unread ?? false;
  // What came from them is read once it's on screen, and again as more comes while it's open.
  useEffect(() => {
    if (!unread) return;
    void (async () => {
      try {
        await api.POST(DM_READ, { params: { path: { id } } });
        applyDm(client, { type: "dm.read", conversation: id });
      } catch {
        // Marked next time: nothing the reader needs to know.
      }
    })();
  }, [unread, id, client]);

  const newest = page.data?.items ?? [];
  const earlier = older.data ?? null;
  const items = earlier ? [...earlier.items.filter((each) => !newest.some((one) => one.id === each.id)), ...newest] : newest;
  const before = earlier ? earlier.before : (page.data?.before ?? null);
  const { feed, onScroll } = useStickToEnd(items.length, id, items.at(-1)?.id ?? null);

  if (gone || (page.isError && page.error instanceof ApiProblem && page.error.status === 404)) {
    return (
      <section className="mf-dm-conversation" aria-label="Conversation">
        <Back />
        <p className="mf-community-none">This conversation isn't here.</p>
      </section>
    );
  }

  const loadOlder = async () => {
    if (!before) return;
    setLoading(true);
    setOlderFailed(null);
    try {
      const found = await readDms(id, before);
      client.setQueryData<Earlier | null>(keys.dmEarlier(id), (now) => {
        const kept = now?.items ?? [];
        const held = new Set(kept.map((each) => each.id));
        return { items: [...found.items.filter((each) => !held.has(each.id)), ...kept], before: found.before };
      });
    } catch (error) {
      setOlderFailed({ where: id, error });
    } finally {
      setLoading(false);
    }
  };

  const other = card.data?.with ?? null;
  const name = other?.name ?? (card.data ? FORMER : "");
  const blocked = card.data?.blocked ?? false;
  const canWrite = Boolean(card.data) && !blocked && verified && timedOut === null;
  // No one is online across a block, either side's (CM28): not by the card, nor by the socket's word.
  const isOnline = other && !blocked ? (online ? online.has(other.id) : other.online) : false;
  const replyTo = reply && reply.id === id ? reply.message : null;
  const typingNames = typing.filter((each) => each.conversation === id && each.id === other?.id).map((each) => each.name);
  const typingLine = typingWords(typingNames);

  const cant = !card.data ? null : blocked ? (
    <p className="mf-community-cant">{other ? BLOCKED : GONE}</p>
  ) : timedOut ? (
    <p className="mf-community-cant">{timedOutWords(timedOut)}</p>
  ) : !verified ? (
    <p className="mf-community-cant">
      {UNVERIFIED}{" "}
      <Link className="mf-community-link" to="/account">
        Your account
      </Link>
    </p>
  ) : null;

  return (
    <section className="mf-dm-conversation" aria-label={name ? `Conversation with ${name}` : "Conversation"}>
      <div className="mf-dm-head">
        <Back />
        {/* CM24: no dot on the head's mark: "Online now" under the name says it. */}
        {card.data ? <OtherMark card={card.data} artists={artists} online={false} /> : null}
        <div className="mf-dm-head-words">
          <h2 className="mf-dm-name">{name}</h2>
          {isOnline ? (
            <p className="mf-community-online-now">
              <span className="mf-community-online-dot" aria-hidden="true" />
              Online now
            </p>
          ) : null}
        </div>
        {card.data && other ? <Options card={card.data} /> : null}
      </div>
      {card.isError ? <LoadError what="The conversation" error={card.error} onRetry={() => void card.refetch()} inline /> : null}
      <div className="mf-community-body">
        <div className="mf-community-feed" ref={feed} onScroll={onScroll}>
          {before ? (
            <Button size="small" className="mf-community-older" disabled={loading} onClick={() => void loadOlder()}>
              {loading ? "Loading…" : "Earlier messages"}
            </Button>
          ) : null}
          {before && olderFailed?.where === id ? <LoadError what="Earlier messages" error={olderFailed.error} onRetry={() => void loadOlder()} inline /> : null}
          {page.isError ? <LoadError what="The messages" error={page.error} onRetry={() => void page.refetch()} inline /> : null}
          {page.data && !items.length && !before ? <p className="mf-community-empty">{canWrite ? "No messages yet. Say hello." : "No messages yet."}</p> : null}
          <ul className="mf-community-messages" aria-label={name ? `Messages with ${name}` : "Messages"}>
            {items.map((message) => (
              <Message
                key={message.id}
                message={message}
                slug=""
                conversation={id}
                canPost={canWrite}
                signedIn
                artists={artists}
                onReply={(chosen) => {
                  setReply({ id, message: chosen });
                }}
              />
            ))}
          </ul>
        </div>
        <p className="mf-community-typing" aria-live="polite" data-typing={typingLine ? "true" : undefined}>
          {typingLine ?? ""}
        </p>
      </div>
      <div className="mf-community-foot">
        {status === "reconnecting" ? (
          <p className="mf-community-status" role="status">
            <span className="mf-community-status-dot" aria-hidden="true" />
            Reconnecting…
          </p>
        ) : null}
        {canWrite && card.data ? (
          <DmComposer
            key={id}
            card={card.data}
            replyTo={replyTo}
            onCancelReply={(sent) => {
              setReply((now) => (sent === undefined || (now !== null && now.message.id === sent) ? null : now));
            }}
            onTyping={() => {
              onTyping(id);
            }}
          />
        ) : (
          cant
        )}
      </div>
    </section>
  );
}

/** The way back to the conversations, on a phone (760px and narrower). */
function Back() {
  return (
    <Link className="mf-community-act mf-dm-back" to={MESSAGES_PATH} aria-label="Back to the conversations">
      <Mark name="back" size={16} />
    </Link>
  );
}

/** The conversation's options: Block or Unblock the other (DW6). */
function Options({ card }: { card: ConversationCard }) {
  const client = useQueryClient();
  const toast = useToast();
  const ids = useId();
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  // Only the reader's own block is theirs to lift: one on them reads the same, and isn't said.
  const blocks = useQuery({
    queryKey: keys.blocks,
    queryFn: async (): Promise<Blocked[]> => {
      const { data } = await api.GET(BLOCKS);
      return data?.items ?? [];
    },
  });
  const other = card.with;
  if (!other) return null;
  const mine = Boolean(blocks.data?.some((each) => each.id === other.id));
  const refresh = () => client.invalidateQueries({ queryKey: ["community", "dms"] });
  const unblock = async () => {
    setOpen(false);
    try {
      await api.DELETE(BLOCK, { params: { path: { account: other.id } } });
      await refresh();
    } catch {
      toast({ tone: "danger", text: `${other.name} wasn't unblocked. Try again in a moment.` });
    }
  };
  const block = async () => {
    setBusy(true);
    try {
      await api.PUT(BLOCK, { params: { path: { account: other.id } } });
      setAsking(false);
      await refresh();
    } catch {
      toast({ tone: "danger", text: `${other.name} wasn't blocked. Try again in a moment.` });
    } finally {
      setBusy(false);
    }
  };
  const keyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape" && open) {
      event.stopPropagation();
      setOpen(false);
      toggle.current?.focus();
    }
  };
  return (
    <div className="mf-dm-options" onKeyDown={keyDown}>
      <button
        type="button"
        ref={toggle}
        className="mf-community-act mf-dm-options-button"
        aria-label="Conversation options"
        aria-expanded={open}
        aria-controls={open ? `${ids}-options` : undefined}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <Mark name="more" size={20} />
      </button>
      {open ? (
        <div className="mf-dm-options-list" id={`${ids}-options`}>
          {mine ? (
            <Act icon="block" label={`Unblock ${other.name}`} wide onClick={() => void unblock()} />
          ) : (
            <Act
              icon="block"
              label={`Block ${other.name}`}
              wide
              onClick={() => {
                setOpen(false);
                setAsking(true);
              }}
            />
          )}
        </div>
      ) : null}
      {asking ? (
        <Dialog
          title={`Block ${other.name}?`}
          returnTo={toggle}
          onClose={() => {
            setAsking(false);
          }}
        >
          <p className="mf-community-dialog-words">Neither of you can message the other. They aren&apos;t told, and you can unblock them any time.</p>
          <div className="mf-community-dialog-end">
            <Button variant="primary" className="mf-community-dialog-go" disabled={busy} onClick={() => void block()}>
              {busy ? "Blocking…" : "Block"}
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
    </div>
  );
}

type ComposerProps = {
  card: ConversationCard;
  replyTo: MessageView | null;
  onCancelReply: (sent?: string | null) => void;
  onTyping: () => void;
};

/** A conversation's composer: the channels' look, without mentions or slow mode. */
function DmComposer({ card, replyTo, onCancelReply, onTyping }: ComposerProps) {
  const client = useQueryClient();
  const ids = useId();
  const box = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const typed = useRef(text);
  useEffect(() => {
    typed.current = text;
  });
  useEffect(() => {
    if (replyTo) box.current?.focus();
  }, [replyTo]);

  const send = async () => {
    if (!text.trim()) {
      setFailed("Write a message first.");
      return;
    }
    if (text.length > MOST) return;
    setBusy(true);
    setFailed(null);
    const sentText = text;
    const sentReply = replyTo?.id;
    try {
      const { data } = await api.POST(DM_MESSAGES, { params: { path: { id: card.id } }, body: { body: text, reply_to: sentReply ?? null } });
      if (typed.current === sentText) setText("");
      onCancelReply(sentReply ?? null);
      if (data) applyDm(client, { type: "dm.new", conversation: card.id, message: data });
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "community.dm_blocked") {
        // A block, or the other gone, meanwhile: the card read again says so in the composer's place.
        void client.invalidateQueries({ queryKey: keys.conversation(card.id) });
        setFailed(BLOCKED);
      } else if (error instanceof ApiProblem && error.code === "kernel.timed_out" && typeof error.extra.until === "string") {
        setFailed(timedOutWords(error.extra.until));
        void client.invalidateQueries({ queryKey: keys.overview });
      } else if (error instanceof ApiProblem && error.code === "community.email_unverified") {
        setFailed(UNVERIFIED);
      } else if (error instanceof ApiProblem && error.status === 422 && error.errors["body.body"]) {
        setFailed(error.errors["body.body"].join(" "));
      } else if (error instanceof ApiProblem && error.status === 429) {
        setFailed("Too many messages in a short time. Wait a minute and try again.");
      } else {
        setFailed(siteWords(error) || "Your message didn't send. Try again in a moment.");
      }
    } finally {
      setBusy(false);
    }
  };

  const keyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!busy) void send();
    }
  };

  const who = card.with?.name ?? FORMER;
  const length = text.length;
  const count =
    length > MOST
      ? `${(length - MOST).toLocaleString()} characters too long: a message is at most ${MOST.toLocaleString()}.`
      : length > MOST - 200
        ? `${String(MOST - length)} characters left`
        : "";
  return (
    <form
      className="mf-community-composer"
      aria-label="Write a message"
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy) void send();
      }}
    >
      {replyTo ? (
        <div className="mf-community-replying-to">
          <span className="mf-community-replying-mark" aria-hidden="true">
            <Mark name="reply" />
          </span>
          <span>Replying to {replyTo.author?.name ?? "a message"}</span>
          <Act
            label="Cancel"
            wide
            aria-label="Stop replying"
            onClick={() => {
              onCancelReply();
            }}
          />
        </div>
      ) : null}
      <div className="mf-community-composer-row">
        <label className="mf-visually-hidden" htmlFor={`${ids}-words`}>
          {`Message ${who}`}
        </label>
        <TextArea
          id={`${ids}-words`}
          ref={box}
          rows={1}
          className="mf-community-box"
          value={text}
          placeholder={`Message ${who}`}
          aria-describedby={count ? `${ids}-foot` : undefined}
          onChange={(event) => {
            setText(event.target.value);
            if (event.target.value) onTyping();
          }}
          onKeyDown={keyDown}
        />
        <button type="submit" className="mf-community-send" aria-disabled={busy ? "true" : undefined}>
          <Mark name="send" size={18} />
          <span className="mf-community-send-label">{busy ? "Sending…" : "Send"}</span>
        </button>
      </div>
      {count ? (
        <p className="mf-community-composer-foot" id={`${ids}-foot`}>
          <span className={length > MOST ? "mf-community-over" : undefined}>{count}</span>
        </p>
      ) : null}
      {failed ? (
        <p className="mf-community-error" role="alert">
          {failed}
        </p>
      ) : null}
    </form>
  );
}
