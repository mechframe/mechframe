// The composer (`dev plans/contracts/community.md` §2): the words, up to 2,000
// characters; "Replying to" with a way out; and the @mention picker, which looks up to 8
// people who may read the channel by name as the person types "@" and a few letters
// (a combobox: arrows move, Enter or Tab picks, Escape closes). Enter sends, Shift+Enter
// starts a new line. Slow mode's wait, the unverified and timed-out lines, and any
// refusal show under it.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router";

import { ApiProblem, Button, TextArea } from "@/kernel";

import { MOST, PAGE, PEOPLE, api, keys, type Author, type ChannelCard, type Community, type MessageView } from "./api";
import { apply } from "./live";
import { mentionAt, sentLength, toMentions, type Mention } from "./words";

type Props = {
  channel: ChannelCard;
  /** The channel message whose thread this composer writes in. */
  thread: string | null;
  replyTo: MessageView | null;
  onCancelReply: () => void;
  /** The reader is typing: the live socket says so to the others. */
  onTyping: (thread: string | null) => void;
  verified: boolean;
};

function waitWords(seconds: number): string {
  if (seconds < 60) return seconds === 1 ? "1 second" : `${String(seconds)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? "1 minute" : `${String(minutes)} minutes`;
}

export function Composer({ channel, thread, replyTo, onCancelReply, onTyping, verified }: Props) {
  const client = useQueryClient();
  const ids = useId();
  const box = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [lookup, setLookup] = useState<{ start: number; query: string } | null>(null);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [waitUntil, setWaitUntil] = useState(() => (channel.wait_seconds ? Date.now() + channel.wait_seconds * 1000 : 0));
  const [now, setNow] = useState(() => Date.now());

  const waiting = Math.max(0, Math.ceil((waitUntil - now) / 1000));
  useEffect(() => {
    if (waitUntil <= Date.now()) return undefined;
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [waitUntil]);

  useEffect(() => {
    if (replyTo) box.current?.focus();
  }, [replyTo]);

  const query = lookup?.query ?? "";
  const people = useQuery({
    queryKey: ["community", "people", channel.slug, query],
    queryFn: async (): Promise<Author[]> => {
      const { data } = await api.GET(PEOPLE, { params: { path: { slug: channel.slug }, query: query ? { q: query } : {} } });
      return data?.items ?? [];
    },
    enabled: lookup !== null && verified,
    staleTime: 30_000,
    retry: false,
  });
  const choices = lookup ? (people.data ?? []) : [];
  const listId = `${ids}-people`;
  const open = choices.length > 0;

  const pick = (person: Author) => {
    if (!lookup || !person.id) return;
    const before = text.slice(0, lookup.start);
    const after = text.slice(lookup.start + 1 + lookup.query.length);
    const next = `${before}@${person.name} ${after}`;
    setText(next);
    setMentions((now) => (now.some((each) => each.id === person.id) ? now : [...now, { id: person.id ?? "", name: person.name }]));
    setLookup(null);
    const caret = before.length + person.name.length + 2;
    requestAnimationFrame(() => {
      box.current?.setSelectionRange(caret, caret);
    });
  };

  const send = async () => {
    const body = toMentions(text, mentions);
    if (!body.trim()) {
      setFailed("Write a message first.");
      return;
    }
    if (sentLength(text, mentions) > MOST) {
      setFailed(`A message is at most ${MOST.toLocaleString()} characters.`);
      return;
    }
    setBusy(true);
    setFailed(null);
    try {
      const { data } = await api.POST(PAGE, {
        params: { path: { slug: channel.slug } },
        body: { body, reply_to: replyTo?.id ?? null, thread },
      });
      setText("");
      setMentions([]);
      onCancelReply();
      if (data) apply(client, channel.slug, { type: "message.new", message: data });
      if (channel.slow_seconds) {
        // Slow mode's wait starts now, as the channel read again says: none for a manager (CodeRabbit on #214).
        await client.invalidateQueries({ queryKey: keys.overview });
        const wait = client.getQueryData<Community>(keys.overview)?.channels.find((each) => each.slug === channel.slug)?.wait_seconds ?? 0;
        if (wait > 0) {
          setWaitUntil(Date.now() + wait * 1000);
          setNow(Date.now());
        }
      }
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "community.slow") {
        const seconds = Number(error.extra.wait_seconds ?? channel.slow_seconds);
        setWaitUntil(Date.now() + seconds * 1000);
        setNow(Date.now());
      } else if (error instanceof ApiProblem && error.code === "community.email_unverified") {
        setFailed("Confirm your email address to post: the link is in the mail we sent you.");
      } else if (error instanceof ApiProblem && error.status === 422 && error.errors["body.body"]) {
        setFailed(error.errors["body.body"].join(" "));
      } else if (error instanceof ApiProblem && error.status === 429) {
        setFailed("Too many messages in a short time. Wait a minute and try again.");
      } else if (error instanceof ApiProblem && error.detail) {
        setFailed(error.detail);
      } else {
        setFailed("Your message didn't send. Try again in a moment.");
      }
    } finally {
      setBusy(false);
    }
  };

  const keyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      setActive((now) => (now + (event.key === "ArrowDown" ? 1 : choices.length - 1)) % choices.length);
      return;
    }
    if (open && (event.key === "Enter" || event.key === "Tab")) {
      const chosen = choices[active];
      if (chosen) {
        event.preventDefault();
        pick(chosen);
        return;
      }
    }
    if (lookup && event.key === "Escape") {
      event.preventDefault();
      setLookup(null);
      return;
    }
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (!busy && !waiting) void send();
    }
  };

  if (!verified) {
    return (
      <p className="mf-community-note">
        Confirm your email address to post: the link is in the mail we sent you. <Link to="/account">Your account</Link>
      </p>
    );
  }

  const length = sentLength(text, mentions);
  const where = thread ? "the thread" : `#${channel.slug}`;
  return (
    <form
      className="mf-community-composer"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      {replyTo ? (
        <p className="mf-community-replying mf-community-replying--composer">
          Replying to {replyTo.author?.name ?? "a message"}
          <button type="button" className="mf-community-action" onClick={onCancelReply} aria-label="Stop replying">
            Cancel
          </button>
        </p>
      ) : null}
      <div className="mf-community-composer-row">
        <label className="mf-visually-hidden" htmlFor={`${ids}-words`}>
          {`Message ${where}`}
        </label>
        <TextArea
          id={`${ids}-words`}
          ref={box}
          rows={2}
          value={text}
          placeholder={`Message ${where}`}
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={open ? `${listId}-${String(active)}` : undefined}
          onChange={(event) => {
            setText(event.target.value);
            setLookup(mentionAt(event.target.value, event.target.selectionStart));
            setActive(0);
            if (event.target.value) onTyping(thread);
          }}
          onKeyDown={keyDown}
          onBlur={() => {
            setLookup(null);
          }}
        />
        <Button type="submit" variant="primary" disabled={busy || waiting > 0}>
          {busy ? "Sending…" : "Send"}
        </Button>
      </div>
      <ul id={listId} role="listbox" aria-label="People to mention" className="mf-community-picker" hidden={!open}>
        {choices.map((person, index) => (
          <li
            key={person.id ?? person.name}
            id={`${listId}-${String(index)}`}
            role="option"
            aria-selected={index === active}
            className="mf-community-picker-option"
            onMouseDown={(event) => {
              event.preventDefault();
              pick(person);
            }}
          >
            <span className="mf-community-name">{person.name}</span>
            {person.badge ? <span className="mf-community-badge">{person.badge}</span> : null}
          </li>
        ))}
      </ul>
      <p className="mf-community-composer-foot">
        <span className={length > MOST ? "mf-community-error" : undefined}>
          {length > MOST - 200 ? `${String(MOST - length)} characters left` : ""}
        </span>
        {channel.slow_seconds ? (
          <span>
            {waiting
              ? `Slow mode: you can post again in ${waitWords(waiting)}.`
              : `Slow mode: one message every ${waitWords(channel.slow_seconds)}.`}
          </span>
        ) : null}
      </p>
      {failed ? (
        <p className="mf-community-error" role="alert">
          {failed}
        </p>
      ) : null}
    </form>
  );
}
