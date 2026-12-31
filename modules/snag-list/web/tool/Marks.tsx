// What the tool draws over the page: an outline around a thing, and a numbered pin at each
// open one's spot. They follow the page as it scrolls, moves and grows, without a render.
import { useEffect, useRef, useState } from "react";

import type { SnagView } from "../api";
import { find, isDrawn, spotIn } from "../place";

/** Runs `draw` on every frame while it's on the page. */
function useFrames(draw: () => void): void {
  const latest = useRef(draw);
  useEffect(() => {
    latest.current = draw;
  });
  useEffect(() => {
    let frame = 0;
    const next = () => {
      latest.current();
      frame = requestAnimationFrame(next);
    };
    next();
    return () => {
      cancelAnimationFrame(frame);
    };
  }, []);
}

export function Outline({ element }: { element: Element }) {
  const mark = useRef<HTMLSpanElement>(null);
  useFrames(() => {
    const box = element.getBoundingClientRect();
    const style = mark.current?.style;
    if (!style) return;
    style.visibility = element.isConnected && box.width > 0 ? "visible" : "hidden";
    style.transform = `translate(${String(box.left)}px, ${String(box.top)}px)`;
    style.width = `${String(box.width)}px`;
    style.height = `${String(box.height)}px`;
  });
  return <span ref={mark} className="mf-snag-outline" />;
}

function Pin({ snag, element, number, shown, onPress }: { snag: SnagView; element: Element; number: number; shown: boolean; onPress: () => void }) {
  const mark = useRef<HTMLButtonElement>(null);
  useFrames(() => {
    const [x, y] = spotIn(element, snag.at_x ?? 0, snag.at_y ?? 0);
    const style = mark.current?.style;
    if (!style) return;
    style.visibility = element.getBoundingClientRect().width > 0 && x >= 0 && y >= 0 && x <= window.innerWidth && y <= window.innerHeight ? "visible" : "hidden";
    style.transform = `translate(${String(x)}px, ${String(y)}px) translate(-50%, -50%)`;
  });
  return (
    // The panel has the same one as a button by name: this is the same thing for a pointer.
    <button ref={mark} type="button" tabIndex={-1} aria-hidden="true" className="mf-snag-pin" data-state={snag.state} data-shown={shown || undefined} onClick={onPress}>
      {number}
    </button>
  );
}

/** Each open one's thing on the page as it stands now, looked for again as the page changes. */
export function useSpots(items: readonly SnagView[]): ReadonlyMap<string, Element> {
  const [spots, setSpots] = useState<ReadonlyMap<string, Element>>(new Map());
  useEffect(() => {
    const look = () => {
      const now = new Map<string, Element>();
      for (const each of items) {
        const element = find(each);
        if (element && isDrawn(element)) now.set(each.id, element);
      }
      setSpots((was) => (was.size === now.size && [...now].every(([id, element]) => was.get(id) === element) ? was : now));
    };
    const first = requestAnimationFrame(look);
    const again = window.setInterval(look, 500);
    return () => {
      cancelAnimationFrame(first);
      window.clearInterval(again);
    };
  }, [items]);
  return spots;
}

export function Pins({ items, spots, shown, onPress }: { items: readonly SnagView[]; spots: ReadonlyMap<string, Element>; shown: string | null; onPress: (id: string) => void }) {
  return items.map((each, at) => {
    const element = spots.get(each.id);
    return element ? (
      <Pin
        key={each.id}
        snag={each}
        element={element}
        number={at + 1}
        shown={shown === each.id}
        onPress={() => {
          onPress(each.id);
        }}
      />
    ) : null;
  });
}
