// The composer (`dev plans/contracts/community.md` §2): the words, up to 2,000
// characters; "Replying to" with a way out; and the @mention picker, which looks up to 8
// people who may read the channel by name as the person types "@" and a few letters
// (a combobox: arrows move, Enter or Tab picks, Escape closes). Enter sends, Shift+Enter
// starts a new line. The count near the limit (and past it, CW1), slow mode's wait and any
// refusal show under it. The box stays a textbox, its picker tied to it by
// `aria-controls` and `aria-activedescendant`: a textarea takes no combobox role. Drawn as
// VM Website's Community board draws it (canvas 149): one row of words at a 14px radius,
// Send beside it with its icon (its icon only on a phone), the picker over the words.
// Only a reader who may write now gets one: the page says why not in its place.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";

import { ApiProblem, TextArea } from "@/kernel";

import { MOST, PAGE, PEOPLE, api, keys, type Author, type ChannelCard, type Community, type MessageView } from "./api";
import { Mark } from "./icons";
import { apply } from "./live";
import { Act, Badge } from "./Message";
import { mentionAt, sentLength, timedOutWords, toMentions, type Mention } from "./words";

type Props = {
  channel: ChannelCard;
  /** The channel message whose thread this composer writes in. */
  thread: string | null;
  replyTo: MessageView | null;
  /**
   * No more "Replying to": with nothing, the reader's Cancel; with `sent`, the reply a
   * message just went with (null: none), cleared only while it's still the one chosen.
   */
  onCancelReply: (sent?: string | null) => void;
  /** The reader is typing: the live socket says so to the others. */
  onTyping: (thread: string | null) => void;
  /** The Artists' accounts, for the picker's badges. */
  artists: ReadonlySet<string>;
};

/** Slow mode's end in a channel, and when it was set. */
type SlowWait = { until: number; at: number };

function waitWords(seconds: number): string {
  if (seconds < 60) return seconds === 1 ? "1 second" : `${String(seconds)} seconds`;
  const minutes = Math.ceil(seconds / 60);
  return minutes === 1 ? "1 minute" : `${String(minutes)} minutes`;
}

export function Composer({ channel, thread, replyTo, onCancelReply, onTyping, artists }: Props) {
  const client = useQueryClient();
  const ids = useId();
  const box = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [lookup, setLookup] = useState<{ start: number; query: string } | null>(null);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  // Slow mode's end, one per channel: the thread's composer and the channel's share it (CodeRabbit on #214).
  // With when it began, so a composer that sat idle counts from then (CodeRabbit on #214).
  const wait = useQuery<SlowWait>({
    queryKey: keys.wait(channel.slug),
    queryFn: () => ({ until: 0, at: 0 }),
    enabled: false,
    initialData: () => {
      const at = Date.now();
      return { until: channel.wait_seconds ? at + channel.wait_seconds * 1000 : 0, at };
    },
  });
  const waitUntil = wait.data.until;
  const setWaitUntil = (until: number) => {
    client.setQueryData<SlowWait>(keys.wait(channel.slug), { until, at: Date.now() });
  };
  const [now, setNow] = useState(() => Date.now());
  // The words as they stand, for a send that ends after more were typed.
  const typed = useRef(text);
  useEffect(() => {
    typed.current = text;
  });

  // Slow mode turned off ends a wait already counting (CodeRabbit on #214).
  const waiting = channel.slow_seconds ? Math.max(0, Math.ceil((waitUntil - Math.max(now, wait.data.at)) / 1000)) : 0;
  useEffect(() => {
    if (waitUntil <= Date.now()) return undefined;
    const timer = setInterval(() => {
      const at = Date.now();
      setNow(at);
      if (at >= waitUntil) clearInterval(timer); // over: no more ticks (CodeRabbit on #214)
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [waitUntil]);

  useEffect(() => {
    if (replyTo) box.current?.focus();
  }, [replyTo]);

  // Where the caret goes once a picked name is in the box: set as the words commit, before the
  // next key, so nothing typed straight after a pick lands behind it (CI on #217).
  const caretAt = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (caretAt.current === null) return;
    box.current?.setSelectionRange(caretAt.current, caretAt.current);
    caretAt.current = null;
  });

  const query = lookup?.query ?? "";
  const people = useQuery({
    queryKey: ["community", "people", channel.slug, query],
    queryFn: async (): Promise<Author[]> => {
      const { data } = await api.GET(PEOPLE, { params: { path: { slug: channel.slug }, query: query ? { q: query } : {} } });
      return data?.items ?? [];
    },
    enabled: lookup !== null,
    staleTime: 30_000,
    retry: false,
  });
  const choices = lookup ? (people.data ?? []) : [];
  const listId = `${ids}-people`;
  const open = choices.length > 0;

  const pick = (person: Author) => {
    // Still the name being typed where the caret is, or nothing to complete (CodeRabbit on #214).
    const here = box.current ? mentionAt(text, box.current.selectionStart) : null;
    if (!lookup || !person.id || !here || here.start !== lookup.start) {
      setLookup(null);
      return;
    }
    const before = text.slice(0, lookup.start);
    const after = text.slice(lookup.start + 1 + lookup.query.length);
    const next = `${before}@${person.name} ${after}`;
    setText(next);
    setMentions((now) => (now.some((each) => each.id === person.id) ? now : [...now, { id: person.id ?? "", name: person.name }]));
    setLookup(null);
    caretAt.current = before.length + person.name.length + 2;
  };

  const send = async () => {
    const body = toMentions(text, mentions);
    if (!body.trim()) {
      setFailed("Write a message first.");
      return;
    }
    // Too long: the line under the words says so (CW1), and nothing goes.
    if (sentLength(text, mentions) > MOST) return;
    setBusy(true);
    setFailed(null);
    const sentText = text;
    const sentReply = replyTo?.id;
    try {
      const { data } = await api.POST(PAGE, {
        params: { path: { slug: channel.slug } },
        body: { body, reply_to: sentReply ?? null, thread },
      });
      // Words typed while it went stay; so does a reply chosen meanwhile (CodeRabbit on #214).
      if (typed.current === sentText) {
        setText("");
        setMentions([]);
      }
      onCancelReply(sentReply ?? null);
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
      } else if (error instanceof ApiProblem && error.code === "kernel.timed_out" && typeof error.extra.until === "string") {
        // A time-out that began meanwhile: the page reads it again and says so in the composer's place.
        setFailed(timedOutWords(error.extra.until));
        void client.invalidateQueries({ queryKey: keys.overview });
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
    // An input method's Enter confirms its own words: nothing here sees it (CodeRabbit on #214).
    if (event.nativeEvent.isComposing) return;
    if (open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      setActive((now) => (now + (event.key === "ArrowDown" ? 1 : choices.length - 1)) % choices.length);
      return;
    }
    if (open && (event.key === "Tab" || (event.key === "Enter" && !event.shiftKey))) {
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
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!busy && !waiting) void send();
    }
  };

  const length = sentLength(text, mentions);
  const where = thread ? "the thread" : `#${channel.slug}`;
  const count =
    length > MOST
      ? `${(length - MOST).toLocaleString()} characters too long: a message is at most ${MOST.toLocaleString()}.`
      : length > MOST - 200
        ? `${String(MOST - length)} characters left`
        : "";
  const slow = channel.slow_seconds
    ? waiting
      ? `Slow mode: you can post again in ${waitWords(waiting)}.`
      : `Slow mode: one message every ${waitWords(channel.slow_seconds)}.`
    : "";
  const quiet = busy || waiting > 0;
  return (
    <form
      className="mf-community-composer"
      aria-label={thread ? "Write in the thread" : "Write a message"}
      onSubmit={(event) => {
        event.preventDefault();
        if (!quiet) void send();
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
          {`Message ${where}`}
        </label>
        <TextArea
          id={`${ids}-words`}
          ref={box}
          rows={1}
          className="mf-community-box"
          value={text}
          placeholder={`Message ${where}`}
          aria-autocomplete="list"
          aria-controls={listId}
          aria-activedescendant={open ? `${listId}-${String(active)}` : undefined}
          aria-describedby={count || slow ? `${ids}-foot` : undefined}
          onChange={(event) => {
            setText(event.target.value);
            setLookup(mentionAt(event.target.value, event.target.selectionStart));
            setActive(0);
            if (event.target.value) onTyping(thread);
          }}
          onKeyDown={keyDown}
          onSelect={(event) => {
            // The caret moved: the name being typed is where it is now, or none.
            const here = mentionAt(event.currentTarget.value, event.currentTarget.selectionStart);
            setLookup((was) => (here && was && here.start === was.start && here.query === was.query ? was : here));
          }}
          onBlur={() => {
            setLookup(null);
          }}
        />
        <button type="submit" className="mf-community-send" aria-disabled={quiet ? "true" : undefined}>
          <Mark name="send" size={18} />
          <span className="mf-community-send-label">{busy ? "Sending…" : "Send"}</span>
        </button>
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
              <Badge author={person} artists={artists} />
            </li>
          ))}
        </ul>
      </div>
      {count || slow ? (
        <p className="mf-community-composer-foot" id={`${ids}-foot`}>
          <span className={length > MOST ? "mf-community-over" : undefined}>{count}</span>
          <span>{slow}</span>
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
