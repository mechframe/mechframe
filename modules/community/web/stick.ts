// A feed that stays at its newest message (`pages/Community.tsx`'s channels, and from 0.4.1
// `Conversation.tsx`): it opens there, and follows as messages come, as they grow after they
// arrive, and as its foot does, until the reader scrolls back up it.
import { useEffect, useLayoutEffect, useRef, useState } from "react";

/**
 * Keeps the feed at its end while the reader is there. `count` is how many messages it shows,
 * `where` the channel or conversation they're in, and `newest` the last one's id.
 */
export function useStickToEnd(count: number, where: string | null, newest: string | null) {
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
