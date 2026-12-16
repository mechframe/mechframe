// The Community page, `/community` (the first channel) and `/community/:slug`
// (`dev plans/contracts/community.md` §2, The web), as VM Website's Community board draws
// it (canvas 149, its 23 states): the display heading, its lead and Join free beside it;
// then the chat's box, the channels, the feed with its foot under it (the composer, or what
// the reader may do instead), and the people beside it: the Artists, the fans' count and
// who's online. A thread opens in the people's place (`?thread=`), 380px wide, and takes the
// messages' place below 1100px. New messages, edits, deletes, threads and typing arrive
// through the live socket while the page is open (`live.ts`).
//
// Direct messages (0.2.0): a signed-in member's Messages button where a visitor's Join free
// is, its unread mark lit by the socket; and for a reader who may send one, a member's name
// opens their card (`Person.tsx`), one at a time. With the switch off both leave the page.
//
// Unread counts (0.3.0, `community-unread.md`): how many messages are new to a member beside
// each channel they've opened, and a "New" line where those in the one they open start. A
// channel is read while its newest message shows in the tab in front (`reads.ts`).
//
// Pinned messages (0.4.0, `community-pins.md`; canvas 176): a "Pinned" button in the channel's
// head while something is pinned, opening the list of them over the feed (`Pins.tsx`).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";

import { ApiProblem, Button, LinkButton, LoadError, NotFound, Seo, signInFor, useSession, useSite } from "@/kernel";

import { MESSAGES_PATH, SAID_FOR, keys, newerPlace, readOverview, readPage, readThread, readUnread, type ChannelCard, type Community as Overview, type Earlier, type MessageView, type Messages, type Said } from "../api";
import { Composer } from "../Composer";
import { Mark } from "../icons";
import { caughtUp, typingWords, useLive, type Typing } from "../live";
import { Message } from "../Message";
import { CardsContext, PersonCard, PersonName, type Cards } from "../Person";
import { PinsButton, PinsList } from "../Pins";
import { MOST_UNREAD, newLineAt, recount, useMarkRead, usePhone, useTabVisible } from "../reads";
import { initials, timedOutWords } from "../words";
import "../community.css";

/** How long to wait before asking again whether a time-out past its end has ended. */
const TIME_OUT_AGAIN = 5_000;
/** A channel's newest page, and which read of it this is: the first since the reader opened the channel says where its "New" line goes. */
type PageRead = Messages & { read: number };
let reads = 0;

function joinPath(slug: string): string {
  return `/sign-up?next=${encodeURIComponent(`/community/${slug}`)}`;
}

function Locked({ channel, signedIn, signIn, open }: { channel: ChannelCard; signedIn: boolean; signIn: string; open: boolean }) {
  return (
    <div className="mf-community-locked">
      <span className="mf-community-lock" aria-hidden="true">
        <Mark name="lock" size={28} />
      </span>
      {channel.offers.length ? (
        <>
          <p>#{channel.slug} is for members of a plan.</p>
          <div className="mf-community-row">
            {channel.offers.map((offer) => (
              <LinkButton key={`${offer.module}-${offer.link}`} to={offer.link} variant="primary" className="mf-community-button">
                {offer.label}
              </LinkButton>
            ))}
          </div>
        </>
      ) : signedIn ? (
        <p>#{channel.slug} is for some members only.</p>
      ) : (
        // CW4: the words, with Sign in and Join free.
        <>
          <p>Sign in to read #{channel.slug}.</p>
          <div className="mf-community-row">
            <LinkButton to={signIn} variant="primary" className="mf-community-button">
              Sign in
            </LinkButton>
            {open ? (
              <LinkButton to={joinPath(channel.slug)} className="mf-community-button">
                Join free
              </LinkButton>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}

/** Who's typing, in the feed's foot over its padding, so nothing moves. */
function TypingLine({ typing }: { typing: Typing[] }) {
  const words = typingWords(typing.map((each) => each.name));
  return (
    <p className="mf-community-typing" aria-live="polite" data-typing={words ? "true" : undefined}>
      {words ?? ""}
    </p>
  );
}

/** What a channel posts by itself, as the board's foot says it: "New releases, posts and drops". */
const ANNOUNCED: Record<string, string> = { "discography.release": "releases", "blog.post": "posts", "shop.product": "drops" };

function byThemselves(types: readonly string[]): string {
  const words = [...new Set(types.map((type) => ANNOUNCED[type] ?? "things"))];
  const last = words.pop() ?? "things";
  return `New ${words.length ? `${words.join(", ")} and ${last}` : last}`;
}

/** Who posts there, for a reader who can't: a visitor asked to join, or a line saying who does. */
function Footer({ channel, overview, signedIn, signIn }: { channel: ChannelCard; overview: Overview; signedIn: boolean; signIn: string }) {
  const automatic = channel.announces.length ? ` ${byThemselves(channel.announces)} appear by themselves.` : "";
  if (!signedIn && channel.post === "members") {
    // CM5: Join free alone; Sign in where nobody may join.
    return overview.sign_up === "open" ? (
      <>
        <span className="mf-community-foot-words">Join free to chat in #{channel.slug}.</span>
        <LinkButton to={joinPath(channel.slug)} variant="primary" className="mf-community-button">
          Join free
        </LinkButton>
      </>
    ) : (
      <>
        <span className="mf-community-foot-words">Sign in to chat in #{channel.slug}.</span>
        <LinkButton to={signIn} variant="primary" className="mf-community-button">
          Sign in
        </LinkButton>
      </>
    );
  }
  // CM4: under a channel only its roles post in, the site's words for them or community's (0.3.1, `options.py`).
  return (
    <span className="mf-community-quiet">
      {channel.post === "nobody" ? `Nobody writes here.${automatic}` : channel.post === "roles" ? `${overview.some_post}${automatic}` : `Only some members can post here.${automatic}`}
    </span>
  );
}

/** What a signed-in reader who may post sees in the composer's place while they can't yet. */
function Unverified() {
  return (
    <p className="mf-community-cant">
      Confirm your email address to post: the link is in the mail we sent you.{" "}
      <Link className="mf-community-link" to="/account">
        Your account
      </Link>
    </p>
  );
}

function useStickToEnd(count: number, where: string | null, newest: string | null) {
  const feed = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  const shown = useRef(where);
  // How tall the feed's content and the feed itself were when last read, to tell the reader's
  // scroll from the browser's.
  const size = useRef({ content: 0, feed: 0 });
  // For what counts as read: the channel the reader scrolled in last and whether to its end, and
  // whether its newest message shows on the screen. The feed's top alone isn't it: the window may
  // end above the newest, a thread may lie over it, or the page be scrolled elsewhere (Codex on #259).
  const [scrolled, setScrolled] = useState<{ where: string | null; end: boolean } | null>(null);
  const [seen, setSeen] = useState<{ where: string | null; newest: string; on: boolean } | null>(null);
  useEffect(() => {
    const last = newest === null ? null : feed.current?.querySelector(".mf-community-messages > li:last-child");
    if (!last || newest === null || typeof IntersectionObserver === "undefined") return;
    const watch = new IntersectionObserver((entries) => {
      setSeen({ where, newest, on: entries.at(-1)?.isIntersecting ?? false });
    });
    watch.observe(last);
    return () => {
      watch.disconnect();
    };
  }, [where, newest]);
  useLayoutEffect(() => {
    const box = feed.current;
    // Another channel starts at its newest, wherever the last was read (CodeRabbit on #214).
    if (shown.current !== where) {
      shown.current = where;
      atEnd.current = true;
    }
    if (box && atEnd.current) box.scrollTop = box.scrollHeight;
    if (box) size.current = { content: box.scrollHeight, feed: box.clientHeight };
  }, [count, where]);
  // The messages grow after they arrive (their reactions, a card's picture), and the feed itself is
  // shorter once its foot comes or grows: it follows while it was at its end (VM Website's CM16).
  useEffect(() => {
    const box = feed.current;
    if (!box || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => {
      if (atEnd.current) box.scrollTop = box.scrollHeight;
      size.current = { content: box.scrollHeight, feed: box.clientHeight };
    });
    watch.observe(box);
    for (const child of Array.from(box.children)) watch.observe(child);
    return () => {
      watch.disconnect();
    };
  }, [count, where]);
  const onScroll = () => {
    const box = feed.current;
    if (!box) return;
    // A scroll the browser made as the content grew (its scroll anchoring keeps what's in view
    // still) isn't the reader's: whether they were at the end stays as it was (CM16). Nor is one
    // told only as the feed gets shorter, its foot having grown: following it there is next.
    if (box.scrollHeight !== size.current.content || box.clientHeight !== size.current.feed) {
      size.current = { content: box.scrollHeight, feed: box.clientHeight };
      return;
    }
    atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    setScrolled({ where, end: atEnd.current });
  };
  const atFoot = scrolled?.where !== where || scrolled.end;
  // An empty channel has nothing left to see.
  const unwatched = newest === null || typeof IntersectionObserver === "undefined";
  const inView = seen !== null && seen.where === where && seen.on;
  return {
    feed,
    onScroll,
    /** Whether the newest message shows. */
    atNewest: atFoot && (unwatched || (inView && seen.newest === newest)),
    /** The same, or one that just came under it while it did: where it landed is known a frame later. */
    following: atFoot && (unwatched || inView),
  };
}

/** Whether the head is still the one the server wrote for `path`: on the first page read. Another page's says where it is in its canonical. */
function headIsFor(path: string): boolean {
  const canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')?.href;
  return canonical !== undefined && canonical !== "" && new URL(canonical).pathname === path;
}

export default function Community() {
  const { slug: asked } = useParams();
  const [search, setSearch] = useSearchParams();
  const threadId = search.get("thread");
  const { pathname } = useLocation();
  const [served] = useState(() => headIsFor(pathname));
  const session = useSession();
  const site = useSite();
  const client = useQueryClient();
  const signedIn = session.status === "signed-in";
  const verified = session.status === "signed-in" && session.user.verified;
  const signIn = signInFor(`${pathname}${threadId ? `?thread=${threadId}` : ""}`);

  const overview = useQuery({ queryKey: keys.overview, queryFn: readOverview, staleTime: 30_000 });
  // The heading alone till the page's line is known: how wide it is says whether the buttons fit beside it,
  // and the chat sits under both, so nothing drawn moves (VM Website's WD5). Not till who's reading is: that's
  // asked first, and should it stall, an open channel still shows (CodeRabbit on #260).
  const ready = overview.data;
  const channels = overview.data?.channels ?? [];
  const channel = asked ? channels.find((each) => each.slug === asked) : channels[0];
  const readable = channel?.can_read ? channel.slug : null;
  const live = useLive(readable, threadId, overview.dataUpdatedAt);
  const dms = Boolean(overview.data?.direct_messages);
  // The Messages button's mark: read once, lit by a message from the other, read again on a read.
  const unread = useQuery({ queryKey: keys.unread, queryFn: readUnread, enabled: signedIn && dms, staleTime: 60_000 });
  // The one member's card open, by its place: another channel or thread shuts it.
  const [card, setCard] = useState<{ where: string; place: string } | null>(null);
  const cardWhere = `${readable ?? ""}|${threadId ?? ""}`;
  // The list of pinned messages, open or not, and the message last shown from it, until it's opened
  // again. Another channel shuts it, and so does opening a thread; closing one leaves it as it is.
  const [pinned, setPinned] = useState<{ slug: string | null; thread: string | null; open: boolean; shown: string | null }>({
    slug: readable,
    thread: threadId,
    open: false,
    shown: null,
  });
  if (pinned.slug !== readable || pinned.thread !== threadId) {
    const same = pinned.slug === readable;
    setPinned({ slug: readable, thread: threadId, open: same && threadId === null && pinned.open, shown: same ? pinned.shown : null });
  }
  // Once it's drawn as the one shown, which is what lets it take the focus: the feed may not know
  // it's pinned yet (CodeRabbit on #261).
  useEffect(() => {
    if (pinned.shown !== null) document.getElementById(`message-${pinned.shown}`)?.focus();
  }, [pinned.shown]);
  const pinsId = useId();
  const pinsButton = useRef<HTMLButtonElement>(null);
  const channelTitle = useRef<HTMLHeadingElement>(null);
  const foot = useRef<HTMLDivElement>(null);

  const page = useQuery({
    queryKey: keys.page(readable ?? ""),
    queryFn: async (): Promise<PageRead> => {
      const slug = readable ?? "";
      const started = Date.now();
      const fresh = await readPage(slug);
      // Read again (a reconnect), the earlier pages the reader loaded are read again too, back to
      // the place the oldest of them started, however many came meanwhile: none is lost and none
      // is stale (CodeRabbit on #214).
      let had: Earlier | undefined;
      let now = client.getQueryData<Earlier>(keys.earlier(slug));
      let items: MessageView[] = [];
      let before = fresh.before;
      // Earlier messages loaded while this reads: it reads down to where they went too (CodeRabbit on #214).
      while (now !== undefined && now !== had) {
        had = now;
        const boundary = had.before;
        while (before && (boundary === null || newerPlace(before, boundary))) {
          const older = await readPage(slug, before);
          items = [...older.items, ...items];
          before = older.before;
        }
        now = client.getQueryData<Earlier>(keys.earlier(slug));
      }
      if (Date.now() - started > SAID_FOR) throw new Error("The messages took too long to come.");
      // What the socket said while this was on its way stays: what went, edits and new messages.
      const caught = caughtUp(client, slug, started, fresh.items, items);
      if (had) client.setQueryData<Earlier>(keys.earlier(slug), { items: caught.older, before });
      // Something here is new to them, whatever the channels, read before it, say.
      if (fresh.new_from) recount(client, slug, (now) => Math.max(now, 1));
      reads += 1;
      return { ...fresh, items: caught.newest, read: reads };
    },
    enabled: readable !== null,
    // The socket watches one channel at a time, so one opened again is read again.
    staleTime: 0,
  });
  // The earlier pages loaded, apart from the newest: set by Earlier messages and the socket.
  const earlier = useQuery<Earlier | null>({
    queryKey: keys.earlier(readable ?? ""),
    queryFn: () => null,
    enabled: false,
  });
  // What the socket said here, watched so the cache never collects it while a read is on its way,
  // and let go SAID_FOR after the reader leaves the channel (CodeRabbit on #214); `live.ts` writes it.
  useQuery<Said[]>({ queryKey: keys.said(readable ?? ""), queryFn: () => [], enabled: false, gcTime: SAID_FOR });
  const thread = useQuery({
    queryKey: keys.thread(threadId ?? ""),
    queryFn: async () => {
      const started = Date.now();
      const fresh = await readThread(threadId ?? "");
      // What its first message became while this was on its way stays, as in the feed: a pin taken
      // off, or one put on since (CodeRabbit on #261).
      const caught = caughtUp(client, readable ?? "", started, [fresh.root], []).newest;
      return { ...fresh, root: caught.find((each) => each.id === fresh.root.id) ?? fresh.root };
    },
    enabled: readable !== null && threadId !== null,
    retry: false,
  });
  // A thread read again that's gone (404) shows nothing it read before; another failure keeps it (CodeRabbit on #214).
  const threadGone = thread.isError && thread.error instanceof ApiProblem && thread.error.status === 404;
  // A thread shows only under its own channel: `?thread=` naming another's is not here (CodeRabbit on #214).
  const threadHere = !threadGone && thread.data && thread.data.channel === readable ? thread.data : null;
  // What's being replied to, with where: another channel or thread on screen replies to nothing.
  const [reply, setReply] = useState<{ where: string; message: MessageView } | null>(null);
  const [threadReply, setThreadReply] = useState<{ where: string; message: MessageView } | null>(null);
  const replyTo = reply && reply.where === readable ? reply.message : null;
  const threadReplyTo = threadReply && threadReply.where === threadId ? threadReply.message : null;
  const setReplyTo = (message: MessageView | null) => {
    setReply(message && readable ? { where: readable, message } : null);
  };
  const setThreadReplyTo = (message: MessageView | null) => {
    setThreadReply(message && threadId ? { where: threadId, message } : null);
  };
  const [older, setOlder] = useState(false);
  // Earlier messages that didn't load, with the channel they were for.
  const [olderFailed, setOlderFailed] = useState<{ where: string; error: unknown } | null>(null);
  const olderError = olderFailed && olderFailed.where === readable ? olderFailed : null;
  const newest = page.data?.items ?? [];
  const loaded = earlier.data?.items ?? [];
  const items = loaded.length ? [...loaded.filter((each) => !newest.some((one) => one.id === each.id)), ...newest] : newest;
  const before = earlier.data ? earlier.data.before : (page.data?.before ?? null);
  const last = items.at(-1)?.id ?? null;
  const { feed, onScroll, atNewest, following } = useStickToEnd(items.length, readable, last);
  // The reader's visit to the channel on screen: the read of it that was there already, and where
  // the first one since says the new messages start (undefined till it comes). It stays so till
  // they leave: the line doesn't move as they read, nor for what comes while they're there.
  const [visit, setVisit] = useState<{ slug: string | null; had: number; from: Messages["new_from"] }>({ slug: null, had: 0, from: undefined });
  if (visit.slug !== readable) setVisit({ slug: readable, had: page.data?.read ?? 0, from: undefined });
  else if (visit.from === undefined && page.data && page.data.read !== visit.had) setVisit({ ...visit, from: page.data.new_from ?? null });
  const newLine = visit.slug === readable ? newLineAt(items, visit.from) : null;
  // Reading it: its newest message shows, in the tab in front. Then nothing in it is unread to them.
  // On a phone the list of pinned messages covers the feed: nothing under it shows.
  const phone = usePhone();
  const covered = pinned.open && phone;
  const visible = useTabVisible() && !covered;
  const here = signedIn && readable !== null && visit.slug === readable && visit.from !== undefined && visible;
  useMarkRead(readable, last, channel?.unread ?? null, here && atNewest, here && following);
  // A time-out the server says runs: when it ends, the overview is read again and the composer
  // comes back (the timer's longest wait is the browser's, about 24 days). A read that still has
  // it, past its end by this browser's clock, or one that fails, is tried again every few seconds
  // till the server says it's over (CodeRabbit on #218).
  const until = overview.data?.timed_out_until ?? null;
  const { dataUpdatedAt: readAt, errorUpdatedAt: failedAt } = overview;
  useEffect(() => {
    if (until === null) return;
    const left = Date.parse(until) - Date.now();
    const wait = left > 0 ? Math.min(left + 500, 2_147_483_647) : TIME_OUT_AGAIN;
    const timer = window.setTimeout(() => void client.invalidateQueries({ queryKey: keys.overview }), wait);
    return () => {
      window.clearTimeout(timer);
    };
  }, [until, client, readAt, failedAt]);

  // The tab's title and line as the server copy gives them to crawlers (`server_copy.py`).
  const heading = asked && channel ? `#${channel.slug}` : "Community";
  // Till the overview is read its line isn't known. A first page keeps the head the server wrote, which has
  // it (CodeRabbit on #260); from another page the head is this one's at once, with no line yet (WD1).
  const head =
    overview.data || !served ? (
      <Seo
        title={site ? `${heading} · ${site.name}` : heading}
        description={asked && channel ? (channel.topic ?? `The #${channel.slug} channel.`) : (overview.data?.lead ?? "")}
        path={asked ? `/community/${asked}` : "/community"}
      />
    ) : null;

  // Only with nothing to show: a read again that fails keeps the page, and what's typed in it (CodeRabbit on #214).
  if (overview.isError && !overview.data) {
    return (
      <div className="mf-community-page">
        {head}
        <div className="mf-community-hero">
          <LoadError what="The community" error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      </div>
    );
  }
  if (overview.data && asked && !channel) return <NotFound />;

  const openThread = (message: MessageView) => {
    setSearch({ thread: message.id });
  };
  const closeThread = () => {
    setSearch({});
  };
  const loadOlder = async () => {
    if (!readable || !before) return;
    setOlder(true);
    setOlderFailed(null);
    const asked = Date.now();
    try {
      const found = await readPage(readable, before);
      if (Date.now() - asked > SAID_FOR) throw new Error("Earlier messages took too long to come.");
      // What the socket said while this was on its way stays: what went, and edits (CodeRabbit on #214).
      const kept = caughtUp(client, readable, asked, [], found.items).older;
      // Against the earlier pages as they are now, apart from the newest, which a read again replaces:
      // what they hold already stays, and the place never moves back toward newer ones (CodeRabbit on #214).
      client.setQueryData<Earlier>(keys.earlier(readable), (now) => {
        if (!now) return { items: kept, before: found.before };
        const held = new Set(now.items.map((each) => each.id));
        const further = now.before === null || (found.before !== null && newerPlace(found.before, now.before)) ? now.before : found.before;
        return { items: [...kept.filter((each) => !held.has(each.id)), ...now.items], before: further };
      });
    } catch (error) {
      setOlderFailed({ where: readable, error });
    } finally {
      setOlder(false);
    }
  };

  const closePins = () => {
    setPinned((now) => ({ ...now, open: false }));
    // Back to the button, or with nothing pinned any more, so no button, to the message box.
    const back = channel?.pins ? pinsButton.current : foot.current?.querySelector("textarea");
    (back ?? channelTitle.current)?.focus();
  };
  const showPinned = (id: string) => {
    setPinned((now) => ({ ...now, open: false, shown: id }));
  };

  const typingHere = live.typing.filter((each) => each.thread === null);
  const typingThread = live.typing.filter((each) => each.thread !== null && each.thread === threadId);
  const timedOut = until;
  // Whether the reader may write here now: Reply and the composer show only then.
  const canPost = Boolean(channel?.can_post);
  const canWrite = canPost && verified && timedOut === null;
  const artists = new Set((overview.data?.artists ?? []).flatMap((each) => (each.id ? [each.id] : [])));
  const open = overview.data?.sign_up === "open";
  const threadOpen = Boolean(threadId && channel?.can_read);
  const online = live.online ?? overview.data?.online ?? { people: [], count: 0 };
  const cards: Cards = {
    open: card && card.where === cardWhere ? card.place : null,
    setOpen: (place) => {
      setCard(place ? { where: cardWhere, place } : null);
    },
    canDm: dms && verified && timedOut === null,
    me: session.status === "signed-in" ? session.user.id : null,
    online: new Set(online.people.flatMap((each) => (each.id ? [each.id] : []))),
    artists,
  };

  /** The composer's place when the reader may post but can't yet, or can't here at all. */
  const cantWrite = (where: "channel" | "thread") => {
    // A time-out first: confirming the address wouldn't let them post until it ends.
    if (canPost && timedOut) return <p className="mf-community-cant">{timedOutWords(timedOut)}</p>;
    if (canPost && !verified) return <Unverified />;
    if (where === "thread") {
      if (signedIn || session.status === "loading") return null;
      // CW2; Sign in where nobody may join, as the channel's foot (CodeRabbit on #218).
      return overview.data?.sign_up === "open" ? (
        <p className="mf-community-cant">Join free to reply in the thread.</p>
      ) : (
        <p className="mf-community-cant">
          <Link className="mf-community-link" to={signIn}>
            Sign in
          </Link>{" "}
          to reply in the thread.
        </p>
      );
    }
    return overview.data && channel && session.status !== "loading" ? <Footer channel={channel} overview={overview.data} signedIn={signedIn} signIn={signIn} /> : null;
  };

  return (
    <div className="mf-community-page" aria-busy={ready ? undefined : true}>
      {head}
      <section className="mf-community-hero">
        <div className="mf-community-heading">
          <h1 className="mf-community-title">Community</h1>
          <p className="mf-community-lead">{ready ? ready.lead : "Loading…"}</p>
        </div>
        {ready && signedIn && dms ? (
          // DW11: Messages, read as "Messages, unread" with the mark.
          <div className="mf-community-row">
            <LinkButton to={MESSAGES_PATH} className="mf-community-button mf-community-messages-button">
              <Mark name="mail" size={18} />
              <span>Messages</span>
              {unread.data ? (
                <>
                  <span className="mf-community-unread" aria-hidden="true" />
                  <span className="mf-visually-hidden">, unread</span>
                </>
              ) : null}
            </LinkButton>
          </div>
        ) : null}
        {ready && session.status === "signed-out" ? (
          <div className="mf-community-row">
            {open ? (
              <LinkButton to="/sign-up?next=%2Fcommunity" variant="primary" className="mf-community-button">
                Join free
              </LinkButton>
            ) : null}
            <LinkButton to={signIn} className="mf-community-button">
              Sign in
            </LinkButton>
          </div>
        ) : null}
      </section>
      {ready ? (
      <CardsContext.Provider value={cards}>
      <section className="mf-community-chat" aria-label="Chat">
        {overview.isError ? <LoadError what="The community" error={overview.error} onRetry={() => void overview.refetch()} inline /> : null}
        <div className="mf-community-app" data-thread={threadOpen ? "true" : "false"}>
          <nav className="mf-community-channels" aria-label="Channels">
            <span className="mf-community-label">Channels</span>
            <ul>
              {channels.map((each) => {
                const fresh = here && following && each.slug === readable ? 0 : (each.unread ?? 0);
                return (
                  <li key={each.id}>
                    <Link
                      to={`/community/${each.slug}`}
                      className="mf-community-channel"
                      aria-current={each.slug === channel?.slug ? "page" : undefined}
                      data-unread={fresh > 0 ? "true" : undefined}
                    >
                      <Mark name={!each.can_read ? "lock" : each.announces.length ? "megaphone" : "hash"} size={18} />
                      <span>{each.slug}</span>
                      {fresh > 0 ? (
                        <>
                          <span className="mf-community-channel-count" aria-hidden="true">
                            {fresh < MOST_UNREAD ? fresh : "99+"}
                          </span>
                          <span className="mf-visually-hidden">{fresh < MOST_UNREAD ? `, ${String(fresh)} unread` : ", more than 99 unread"}</span>
                        </>
                      ) : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
          <div className="mf-community-msgs">
            {channel ? (
              <>
                <div className="mf-community-channel-head">
                  <div className="mf-community-channel-words">
                    <h2 className="mf-community-channel-title" ref={channelTitle} tabIndex={-1}>
                      #{channel.slug}
                    </h2>
                    {channel.topic ? <span className="mf-community-topic">{channel.topic}</span> : null}
                  </div>
                  {channel.can_read && (channel.pins > 0 || pinned.open) ? (
                    <PinsButton
                      pins={channel.pins}
                      open={pinned.open}
                      panel={pinsId}
                      buttonRef={pinsButton}
                      onClose={closePins}
                      onToggle={() => {
                        if (pinned.open) {
                          closePins();
                          return;
                        }
                        setCard(null);
                        setPinned((now) => ({ ...now, open: true, shown: null }));
                      }}
                    />
                  ) : null}
                </div>
                {!channel.can_read ? (
                  <Locked channel={channel} signedIn={signedIn} signIn={signIn} open={open} />
                ) : (
                  <>
                    <div className="mf-community-body">
                      {/* Covered, the keyboard and a screen reader go past it (CodeRabbit on #261). */}
                      <div className="mf-community-feed" ref={feed} onScroll={onScroll} inert={covered}>
                        {before ? (
                          <Button size="small" className="mf-community-older" disabled={older} onClick={() => void loadOlder()}>
                            {older ? "Loading…" : "Earlier messages"}
                          </Button>
                        ) : null}
                        {olderError ? <LoadError what="Earlier messages" error={olderError.error} onRetry={() => void loadOlder()} inline /> : null}
                        {page.isError ? <LoadError what="The messages" error={page.error} onRetry={() => void page.refetch()} inline /> : null}
                        {/* None to show but more before them (announcements of things gone): Earlier messages, not "no messages" (CodeRabbit on #214). */}
                        {page.data && !items.length && !before ? (
                          <p className="mf-community-empty">{canPost ? "No messages yet. Say hello." : "No messages yet."}</p>
                        ) : null}
                        <ul
                          className="mf-community-messages"
                          aria-label={`Messages in #${channel.slug}`}
                          data-announcements={channel.announces.length ? "true" : undefined}
                        >
                          {items.map((message) => (
                            <Fragment key={message.id}>
                              {message.id === newLine ? (
                                <li className="mf-community-new">
                                  New
                                  <span aria-hidden="true" />
                                </li>
                              ) : null}
                              <Message
                                message={message}
                                slug={channel.slug}
                                canPost={canWrite}
                                signedIn={signedIn}
                                canPin={channel.can_pin}
                                found={message.id === pinned.shown}
                                artists={artists}
                                onReply={setReplyTo}
                                onThread={openThread}
                              />
                            </Fragment>
                          ))}
                        </ul>
                      </div>
                      <TypingLine typing={typingHere} />
                      {pinned.open ? (
                        <PinsList
                          key={channel.slug}
                          id={pinsId}
                          slug={channel.slug}
                          canPin={channel.can_pin}
                          artists={artists}
                          inFeed={(id) => items.some((each) => each.id === id)}
                          onShow={showPinned}
                          onClose={closePins}
                        />
                      ) : null}
                    </div>
                    <div className="mf-community-foot" ref={foot}>
                      {live.status === "reconnecting" ? (
                        <p className="mf-community-status" role="status">
                          <span className="mf-community-status-dot" aria-hidden="true" />
                          Reconnecting…
                        </p>
                      ) : null}
                      {canWrite ? (
                        <Composer
                          key={channel.slug}
                          channel={channel}
                          thread={null}
                          replyTo={replyTo}
                          artists={artists}
                          onCancelReply={(sent) => {
                            setReply((now) => (sent === undefined || (now !== null && now.message.id === sent) ? null : now));
                          }}
                          onTyping={live.typed}
                        />
                      ) : (
                        cantWrite("channel")
                      )}
                    </div>
                  </>
                )}
              </>
            ) : (
              <p className="mf-community-none">No channels yet.</p>
            )}
          </div>
          {threadOpen && channel ? (
            <aside className="mf-community-thread" aria-label="Thread">
              <div className="mf-community-thread-head">
                <div className="mf-community-thread-title">
                  <h2>Thread</h2>
                  <span className="mf-community-topic">#{channel.slug}</span>
                </div>
                <button type="button" className="mf-community-close" onClick={closeThread} aria-label="Close the thread">
                  <Mark name="close" size={18} />
                </button>
              </div>
              <div className="mf-community-body">
                <div className="mf-community-thread-feed">
                  {threadGone || (thread.data && !threadHere) ? (
                    <p className="mf-community-none">This thread isn't here any more.</p>
                  ) : thread.isError ? (
                    // Anything else may pass: a way to try again (CodeRabbit on #214).
                    <LoadError what="The thread" error={thread.error} onRetry={() => void thread.refetch()} inline />
                  ) : null}
                  {threadHere ? (
                    <ul className="mf-community-messages" aria-label="Messages in the thread">
                      {/* The root has no onReply, and inThread hides Reply in thread: canPost here gives its writer Edit (Codex on #224). */}
                      <Message message={threadHere.root} slug={channel.slug} canPost={canWrite} signedIn={signedIn} artists={artists} inThread />
                      <li className="mf-community-rule" aria-hidden="true">
                        {(threadHere.root.thread?.count ?? threadHere.items.length) === 1 ? "1 reply" : `${String(threadHere.root.thread?.count ?? threadHere.items.length)} replies`}
                        <span />
                      </li>
                      {threadHere.items.map((message) => (
                        <Message
                          key={message.id}
                          message={message}
                          slug={channel.slug}
                          canPost={canWrite}
                          signedIn={signedIn}
                          artists={artists}
                          inThread
                          onReply={setThreadReplyTo}
                        />
                      ))}
                    </ul>
                  ) : null}
                </div>
                <TypingLine typing={typingThread} />
              </div>
              {/* The foot's there while the thread loads or can't be read too, for its Reconnecting… line;
                  empty, it isn't drawn (CodeRabbit's second look at #218). */}
              <div className="mf-community-thread-foot">
                {live.status === "reconnecting" ? (
                  // Shown only where the thread takes the messages' place, under 1100px (CodeRabbit on #218).
                  <p className="mf-community-status mf-community-status--thread" role="status">
                    <span className="mf-community-status-dot" aria-hidden="true" />
                    Reconnecting…
                  </p>
                ) : null}
                {!threadHere ? null : canWrite && threadHere.root.html !== null ? (
                  <Composer
                    key={threadId}
                    channel={channel}
                    thread={threadId}
                    replyTo={threadReplyTo}
                    artists={artists}
                    onCancelReply={(sent) => {
                      setThreadReply((now) => (sent === undefined || (now !== null && now.message.id === sent) ? null : now));
                    }}
                    onTyping={live.typed}
                  />
                ) : (
                  cantWrite("thread")
                )}
              </div>
            </aside>
          ) : (
            <aside className="mf-community-people" aria-label="People">
              <span className="mf-community-label">Artists</span>
              <ul className="mf-community-artists" aria-label="Artists">
                {overview.data.artists.map((artist, index) => (
                  <li key={artist.id ?? artist.name}>
                    <span className={index % 2 ? "mf-community-initials mf-community-initials--2" : "mf-community-initials"} aria-hidden="true">
                      {initials(artist.name)}
                    </span>
                    <span className="mf-community-person">
                      <PersonName person={artist} place={`artist-${artist.id ?? artist.name}`} linked className="" />
                    </span>
                    <PersonCard person={artist} place={`artist-${artist.id ?? artist.name}`} />
                  </li>
                ))}
              </ul>
              <span className="mf-community-label mf-community-label--later">Fans</span>
              <span className="mf-community-count">{overview.data.fans === 1 ? "1 member" : `${overview.data.fans.toLocaleString()} members`}</span>
              <OnlineList online={online} />
            </aside>
          )}
        </div>
      </section>
      </CardsContext.Provider>
      ) : null}
    </div>
  );
}

function OnlineList({ online }: { online: Overview["online"] }) {
  return (
    <>
      <span className="mf-community-label mf-community-label--later">Online</span>
      {online.people.length ? (
        <ul className="mf-community-online" aria-label="Online">
          {online.people.map((person) => (
            <li key={person.id ?? person.name}>
              <span className="mf-community-online-dot" aria-hidden="true" />
              <PersonName person={person} place={`online-${person.id ?? person.name}`} className="" />
              <PersonCard person={person} place={`online-${person.id ?? person.name}`} />
            </li>
          ))}
        </ul>
      ) : null}
      <span className="mf-community-count">{online.count === 1 ? "1 online now" : `${String(online.count)} online now`}</span>
    </>
  );
}
